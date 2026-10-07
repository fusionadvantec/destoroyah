import test from "node:test";
import assert from "node:assert/strict";
import { agentOutputRows, classifyOrphan } from "./orphanScan.js";

test("classic scans cannot be resumed after a backend restart", () => {
  for (const scanType of ["quick", "full", "webapp", null, undefined]) {
    assert.equal(classifyOrphan(scanType, { status: "running" }), "mark_error");
    assert.equal(classifyOrphan(scanType, { status: "done" }), "mark_error");
  }
});

test("agentic scan resumes only while the MCP job is still running or already done", () => {
  assert.equal(classifyOrphan("agentic", { status: "running" }), "resume");
  assert.equal(classifyOrphan("agentic", { status: "done" }), "resume");
  // MCP ต่อไม่ติดชั่วคราว — อย่าทิ้งผลที่อาจเขียนได้เมื่อโพลครั้งถัดไปสำเร็จ
  assert.equal(classifyOrphan("agentic", { status: "unreachable" }), "resume");
});

test("agentic scan is marked error when the in-memory MCP job is gone", () => {
  assert.equal(classifyOrphan("agentic", { status: "not_found" }), "mark_error");
  assert.equal(classifyOrphan("agentic", { status: "error" }), "mark_error");
  assert.equal(classifyOrphan("agentic", null), "mark_error");
  assert.equal(classifyOrphan("agentic", {}), "mark_error");
});

test("finished agent results keep every tool output except register_scan", () => {
  const rows = agentOutputRows({
    tool_calls: [
      { tool: "register_scan", args: { targets: ["scanme.nmap.org"] }, result: { status: "registered" } },
      {
        tool: "nmap",
        args: { target: "scanme.nmap.org" },
        applied_flags: "-sV",
        params: { "-sV": true },
        result: { raw_output: "PORT 80/tcp open", flags: "-sV" },
      },
      {
        tool: "nikto",
        args: {},
        result: { findings: ["x-powered-by"] },
      },
    ],
  });

  assert.equal(rows.length, 2);
  assert.deepEqual(rows[0], {
    tool: "nmap",
    target: "scanme.nmap.org",
    rawText: "PORT 80/tcp open",
    flags: "-sV",
    params: { "-sV": true },
  });
  assert.equal(rows[1].tool, "nikto");
  assert.equal(rows[1].target, "");
  assert.match(rows[1].rawText, /x-powered-by/);
  assert.equal(rows[1].flags, "");
});

test("empty agent result produces no output rows", () => {
  assert.deepEqual(agentOutputRows(null), []);
  assert.deepEqual(agentOutputRows({}), []);
  assert.deepEqual(agentOutputRows({ tool_calls: [{ tool: "register_scan" }] }), []);
});
