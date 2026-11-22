import { Router } from "express";
import { db, redis } from "../index.js";
import { randomUUID } from "crypto";
import { publishScanEvent } from "../scanEvents.js";

const router = Router();

// ชี้ไปที่ mcp-python เดียว — ไม่มี mcp-server (Node.js) แล้ว
const MCP_URL = process.env.MCP_PYTHON_URL || "http://mcp-python:8088";

// ─── GET /api/scans ───────────────────────────────────────
router.get("/", async (req, res) => {
  try {
    const { rows } = await db.query(
      `SELECT s.*, COUNT(o.id) AS output_count
       FROM scans s LEFT JOIN scan_outputs o ON o.scan_id = s.id
       GROUP BY s.id ORDER BY s.created_at DESC`
    );
    res.json(rows);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ─── POST /api/scans ──────────────────────────────────────
router.post("/", async (req, res) => {
  const { projectName, targets, scanType, tools, intensity, inScope, outScope, params } = req.body;
  const scanId = randomUUID();
  try {
    await db.query(
      `INSERT INTO scans (id, project_name, targets, scan_type, tools, intensity, in_scope, out_scope, status)
       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'queued')`,
      [scanId, projectName, targets, scanType, tools, intensity, inScope, outScope]
    );
    console.log(`[db] scans INSERT id=${scanId} project="${projectName}" tools=[${tools}] targets=[${targets}]`);
  } catch (err) {
    console.error(`[db] scans INSERT failed:`, err.message);
    return res.status(500).json({ error: err.message });
  }
  res.json({ scanId, status: "queued" });
  // params = { toolName: { paramName: value } } — user เลือกจาก UI (optional)
  runScanPipeline(scanId, { targets, tools, intensity, params: params || {} }).catch(console.error);
});

// ─── GET /api/scans/:id ───────────────────────────────────
router.get("/:id", async (req, res) => {
  try {
    const { rows } = await db.query("SELECT * FROM scans WHERE id=$1", [req.params.id]);
    rows[0] ? res.json(rows[0]) : res.status(404).json({ error: "not found" });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ─── GET /api/scans/:id/outputs ──────────────────────────
router.get("/:id/outputs", async (req, res) => {
  try {
    const { rows } = await db.query(
      "SELECT * FROM scan_outputs WHERE scan_id=$1 ORDER BY created_at ASC",
      [req.params.id]
    );
    res.json(rows);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ─── Scan Pipeline ────────────────────────────────────────
async function runScanPipeline(scanId, { targets, tools, intensity, params = {} }) {
  const publish = (event, data) => publishScanEvent(redis, scanId, event, data);

  try {
    await db.query("UPDATE scans SET status='running', started_at=NOW() WHERE id=$1", [scanId]);
    console.log(`[db] scans UPDATE id=${scanId} status=running`);
    await publish("status", { status: "running" });

    // register scan targets กับ mcp-python guardrail ก่อนเริ่ม
    await fetch(`${MCP_URL}/register_scan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scan_id: scanId, targets }),
    });

    for (const tool of tools) {
      for (const target of targets) {
        // param ที่ user เลือกสำหรับ tool นี้ (อาจไม่มี = ใช้ default)
        const toolParams = params[tool];
        await publish("tool_start", { tool, target, params: toolParams || {} });

        try {
          // ถ้า user กำหนด params มา → ส่ง structured params ให้ bridge validate + build
          // ถ้าไม่ → fallback flags ตาม intensity แบบเดิม (backward compat กับ nmap)
          const body = { tool, scan_id: scanId, target };
          if (toolParams && Object.keys(toolParams).length > 0) {
            body.params = toolParams;
          } else {
            body.flags = buildToolArgs(tool, intensity).flags;
          }

          // เรียก mcp-python /call_tool — guardrail validate target + params ที่นี่
          const resp = await fetch(`${MCP_URL}/call_tool`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          });

          if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            // แปลง error param ให้อ่านง่าย (validate ล้มเหลว)
            const detail = err.detail?.errors ? err.detail.errors.join("; ") : (err.detail || `HTTP ${resp.status}`);
            throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
          }

          const result = await resp.json();
          const rawText = result.raw_output || JSON.stringify(result.parsed || {}, null, 2);
          const flags = result.flags || "";

          await db.query(
            `INSERT INTO scan_outputs (id, scan_id, tool, target, raw_output, flags)
             VALUES ($1,$2,$3,$4,$5,$6)`,
            [randomUUID(), scanId, tool, target, rawText, flags]
          );
          console.log(`[db] scan_outputs INSERT scan=${scanId} tool=${tool} target=${target} flags="${flags}" bytes=${rawText.length}`);

          await publish("tool_done", { tool, target, output: rawText.slice(0, 1000), flags });

        } catch (toolErr) {
          console.error(`[pipeline] ${tool} failed:`, toolErr.message);
          await db.query(
            `INSERT INTO scan_outputs (id, scan_id, tool, target, raw_output)
             VALUES ($1,$2,$3,$4,$5)`,
            [randomUUID(), scanId, tool, target, `ERROR: ${toolErr.message}`]
          );
          console.log(`[db] scan_outputs INSERT scan=${scanId} tool=${tool} target=${target} (error output)`);
          await publish("tool_done", { tool, target, output: `ERROR: ${toolErr.message}` });
        }
      }
    }

    await db.query("UPDATE scans SET status='done', completed_at=NOW() WHERE id=$1", [scanId]);
    console.log(`[db] scans UPDATE id=${scanId} status=done`);
    await publish("status", { status: "done" });

  } catch (err) {
    console.error("[pipeline] error:", err);
    await db.query("UPDATE scans SET status='error' WHERE id=$1", [scanId]);
    console.log(`[db] scans UPDATE id=${scanId} status=error`);
    await publish("status", { status: "error", message: err.message });
  }
}

function buildToolArgs(tool, intensity) {
  const flagMap = {
    stealth:    { nmap: "-sV --open -T1" },
    normal:     { nmap: "-sV --open -T3" },
    aggressive: { nmap: "-sV -sC -A --open -T4" },
  };
  const flags = (flagMap[intensity] || flagMap.normal)[tool] || "";
  return { flags };
}

export default router;
