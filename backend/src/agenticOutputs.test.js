import test from "node:test";
import assert from "node:assert/strict";
import {
  AGENT_MAX_POLLS,
  AGENT_POLL_INTERVAL_MS,
  pendingAgentOutputs,
} from "./agenticOutputs.js";

test("poll budget outlasts finished tools plus a retried summary", () => {
  // plan 10 นาที + 6 tools * 3 นาที + summary ที่ timeout แล้ว retry อีก 2 ครั้ง (30 นาที)
  const minBudgetMs = (10 + 18 + 30) * 60 * 1000;
  assert.ok(AGENT_MAX_POLLS * AGENT_POLL_INTERVAL_MS >= minBudgetMs);
});

test("pending outputs skip register_scan and resume after the saved index", () => {
  const calls = [
    { tool: "register_scan", args: { scan_id: "s1" }, result: { status: "registered" } },
    {
      tool: "nmap",
      args: { target: "scanme.nmap.org" },
      params: { "-sV": true },
      applied_flags: "-sV",
      result: { raw_output: "80/tcp open", flags: "-sV" },
    },
    {
      tool: "nikto",
      args: { target: "http://scanme.nmap.org" },
      result: { error: true, message: "timed out" },
    },
  ];

  const first = pendingAgentOutputs(calls, 0);
  assert.deepEqual(first.map((item) => item.skip ? "skip" : item.tool), ["skip", "nmap", "nikto"]);
  assert.equal(first[1].target, "scanme.nmap.org");
  assert.equal(first[1].rawText, "80/tcp open");
  assert.equal(first[1].flags, "-sV");
  assert.deepEqual(first[1].params, { "-sV": true });
  assert.match(first[2].rawText, /timed out/);

  const rest = pendingAgentOutputs(calls, first[0].index + 1);
  assert.deepEqual(rest.map((item) => item.tool), ["nmap", "nikto"]);
});

test("pending outputs ignore a non-array log", () => {
  assert.deepEqual(pendingAgentOutputs(undefined, 3), []);
  assert.deepEqual(pendingAgentOutputs(null, 0), []);
});
