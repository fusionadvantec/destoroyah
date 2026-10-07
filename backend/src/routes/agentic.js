// backend/src/routes/agentic.js
import { Router } from "express";
import { db, redis } from "../index.js";
import { randomUUID } from "crypto";
import { getSettings } from "./settings.js";
import { agentOutputRows, classifyOrphan } from "../orphanScan.js";

const router = Router();
const MCP_PYTHON_URL = process.env.MCP_PYTHON_URL || "http://mcp-python:8088";

// fetch พร้อม timeout ที่กำหนดเองได้
function fetchWithTimeout(url, options = {}, timeoutMs = 600000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(url, { ...options, signal: controller.signal })
    .finally(() => clearTimeout(timer));
}

router.post("/scan", async (req, res) => {
  const { projectName, targets, objective } = req.body;
  if (!targets?.length) return res.status(400).json({ error: "targets required" });

  // provider/model: ใช้ค่าที่ frontend ส่งมา (จาก Settings) ถ้าไม่ส่งมาก็อ่านจาก DB
  // ไม่ hard-code provider ตัวเดียว — ทุก scan บันทึกว่าใช้ AI ตัวไหน
  let provider = req.body.provider;
  let model = req.body.model;
  if (!provider) {
    try {
      const s = await getSettings();
      provider = s.provider;
      model = model || s.model;
    } catch (e) {
      console.warn("[agentic] cannot read settings, using default provider:", e.message);
      provider = "ollama";
    }
  }

  const scanId = randomUUID();
  try {
    await db.query(
      `INSERT INTO scans (id, project_name, targets, scan_type, tools, intensity, status, ai_provider, ai_model)
       VALUES ($1,$2,$3,'agentic',$4,'normal','queued',$5,$6)`,
      [scanId, projectName || "Agentic Scan", targets, ["agentic"], provider, model || null]
    );
    console.log(`[db] scans INSERT id=${scanId} mode=agentic provider=${provider} model=${model || "(default)"} targets=[${targets}]`);
  } catch (err) {
    console.error(`[db] scans INSERT (agentic) failed:`, err.message);
    return res.status(500).json({ error: err.message });
  }

  res.json({ scanId, status: "queued", mode: "agentic", provider, model: model || null });
  runAgenticPipeline(scanId, targets, objective, { provider, model }).catch(console.error);
});

router.get("/status/:scanId", async (req, res) => {
  try {
    // timeout 10 วินาทีพอ เพราะแค่ query status
    const resp = await fetchWithTimeout(
      `${MCP_PYTHON_URL}/agent/status/${req.params.scanId}`,
      {},
      10000
    );
    res.json(await resp.json());
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

async function runAgenticPipeline(scanId, targets, objective, ai = {}) {
  const publish = (event, data) =>
    redis.publish(`scan:${scanId}`, JSON.stringify({ event, ...data }));

  try {
    await db.query("UPDATE scans SET status='running', started_at=NOW() WHERE id=$1", [scanId]);
    console.log(`[db] scans UPDATE id=${scanId} status=running (agentic)`);
    // แจ้ง provider/model ที่กำลังจะใช้ตั้งแต่เริ่ม เพื่อให้ UI แสดงระหว่างรัน
    await publish("status", { status: "running", mode: "agentic" });
    await publish("ai_info", { provider: ai.provider, model: ai.model || null });

    // start agent — timeout 30 วินาทีพอสำหรับ start
    const startResp = await fetchWithTimeout(
      `${MCP_PYTHON_URL}/agent/run`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scan_id: scanId,
          targets,
          objective: objective || "สแกน target ที่กำหนดด้วย tools ที่เหมาะสม",
          provider: ai.provider,
          model: ai.model || null,
        }),
      },
      30000
    );

    if (!startResp.ok) throw new Error(`Agent start failed: ${startResp.status}`);
  } catch (err) {
    await recordAgentError(scanId, publish, err);
    return;
  }

  await watchAgentJob(scanId, ai);
}

// โพล job ที่ MCP ถืออยู่แล้ว แล้วเขียนผลลง DB เมื่อจบ
// ใช้ทั้งตอนสตาร์ทใหม่และตอน backend กลับมาหลังรีสตาร์ท (ห้ามเรียก /agent/run ซ้ำ)
async function watchAgentJob(scanId, ai = {}) {
  const publish = (event, data) =>
    redis.publish(`scan:${scanId}`, JSON.stringify({ event, ...data }));

  try {
    // poll จนกว่าจะเสร็จ — แต่ละ poll timeout 15 วินาที
    // รวม max 200 polls × 3 วินาที = 10 นาที
    // เพิ่มเป็น 30 นาทีถ้าอยากให้ agent ทำงานนานขึ้น (แต่ไม่ควรเกิน 30 นาที)
    const maxPolls = 600; // 600 polls × 3 seconds = 1800 seconds = 30 minutes
    let result = null;

    for (let i = 0; i < maxPolls; i++) {
      await new Promise(r => setTimeout(r, 3000));

      let status;
      try {
        const statusResp = await fetchWithTimeout(
          `${MCP_PYTHON_URL}/agent/status/${scanId}`,
          {},
          15000  // timeout 15 วินาทีต่อ poll
        );
        status = await statusResp.json();
      } catch (pollErr) {
        // poll timeout ไม่ถือเป็น fatal — ลอง poll ต่อไป
        console.warn(`[agentic] poll ${i} timeout, retrying...`);
        continue;
      }

      if (status.status === "done") {
        if (!status.result) throw new Error("Agent จบแต่ไม่มีผลลัพธ์ให้บันทึก");
        result = status.result;
        break;
      }

      if (status.status === "error") {
        throw new Error(status.error || "Agent failed");
      }

      // job อยู่ในหน่วยความจำของ MCP — รีสตาร์ทแล้วจะไม่กลับมา โพลต่ออีก 30 นาทีก็ไม่ได้ผล
      if (status.status === "not_found") {
        throw new Error("ไม่พบ agent job — MCP รีสตาร์ทระหว่างสแกน ผลที่ยังไม่บันทึกจึงหายไป");
      }
    }

    if (!result) throw new Error("Agent timeout — ไม่เสร็จภายใน 10 นาที");

    const saved = await saveAgentResult(scanId, result, ai);
    if (!saved) return;

    for (const row of saved.rows) {
      console.log(`[db] scan_outputs INSERT scan=${scanId} tool=${row.tool} target=${row.target} flags="${row.flags}" bytes=${row.rawText.length} (agentic)`);
      await publish("tool_done", {
        tool: row.tool,
        target: row.target,
        output: row.rawText.slice(0, 1000),
        flags: row.flags,
        params: row.params,
        agentic: true,
        aiSelected: true, // ระบุชัดว่า parameter เลือกโดย AI
      });
    }
    console.log(`[db] scans UPDATE id=${scanId} status=done (agentic, ${saved.rows.length} tool calls, tokens=${saved.usage.total_tokens ?? "n/a"})`);
    await publish("status", { status: "done", agentSummary: saved.finalMessage });
    await publish("ai_usage", {
      provider: saved.finalProvider,
      model: saved.finalModel,
      usage: saved.usage,
    });
  } catch (err) {
    await recordAgentError(scanId, publish, err);
  }
}

// เขียนผลแบบ idempotent: ลบแถวค้างจาก writer ที่ตายกลางคัน แล้วใส่ชุดเต็มใน transaction เดียว
// อัปเดตเป็น done เฉพาะตอนที่แถวยังเป็น running/queued — จะได้ไม่ทับ scan ที่จบไปแล้ว
async function saveAgentResult(scanId, result, ai) {
  const rows = agentOutputRows(result);
  const usage = result.usage || {};
  const finalProvider = result.provider || ai.provider || null;
  const finalModel = result.model || ai.model || null;
  const finalMessage = result.final_message || "";

  const client = await db.connect();
  try {
    await client.query("BEGIN");
    await client.query("DELETE FROM scan_outputs WHERE scan_id=$1", [scanId]);
    for (const row of rows) {
      await client.query(
        `INSERT INTO scan_outputs (id, scan_id, tool, target, raw_output, flags)
         VALUES ($1,$2,$3,$4,$5,$6)`,
        [randomUUID(), scanId, row.tool, row.target, row.rawText, row.flags]
      );
    }
    const updated = await client.query(
      `UPDATE scans
         SET status='done', completed_at=NOW(), agent_summary=$2,
             ai_provider=COALESCE($3, ai_provider),
             ai_model=COALESCE($4, ai_model),
             prompt_tokens=$5, completion_tokens=$6, total_tokens=$7
       WHERE id=$1 AND status IN ('running', 'queued')`,
      [
        scanId, finalMessage,
        finalProvider, finalModel,
        usage.prompt_tokens ?? null,
        usage.completion_tokens ?? null,
        usage.total_tokens ?? null,
      ]
    );
    if (updated.rowCount === 0) {
      await client.query("ROLLBACK");
      console.log(`[db] scans UPDATE skipped id=${scanId} (status no longer running/queued)`);
      return null;
    }
    await client.query("COMMIT");
    return { rows, usage, finalProvider, finalModel, finalMessage };
  } catch (err) {
    await client.query("ROLLBACK").catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

async function recordAgentError(scanId, publish, err) {
  console.error("[agentic] error:", err.message);
  try {
    // อย่าทับสถานะ done ที่ commit ไปแล้ว ถ้าพังตอน publish หลังบันทึกผล
    const updated = await db.query(
      `UPDATE scans SET status='error' WHERE id=$1 AND status IN ('running', 'queued')`,
      [scanId]
    );
    if (!updated.rowCount) return;
    console.log(`[db] scans UPDATE id=${scanId} status=error (agentic)`);
    await publish("status", { status: "error", message: err.message });
  } catch (inner) {
    console.error("[agentic] failed to record error status:", inner.message);
  }
}

// เรียกตอน backend สตาร์ท — process เก่าตายแล้ว ไม่มีใครโพลต่อ
// classic: mark error (รัน tool ซ้ำเองไม่ได้ และผลที่เขียนไปแล้วยังอยู่ใน scan_outputs)
// agentic: ถ้า MCP ยังถือ job อยู่ ให้โพลต่อแล้วเขียนผลลง DB
export async function recoverOrphanedScans() {
  const { rows } = await db.query(
    `SELECT id, scan_type FROM scans WHERE status IN ('running', 'queued') ORDER BY created_at ASC`
  );
  if (!rows.length) return;

  for (const scan of rows) {
    let mcpStatus = null;
    if (scan.scan_type === "agentic") {
      try {
        const resp = await fetchWithTimeout(
          `${MCP_PYTHON_URL}/agent/status/${scan.id}`,
          {},
          10000
        );
        mcpStatus = await resp.json();
      } catch (err) {
        mcpStatus = { status: "unreachable", error: err.message };
      }
    }

    if (classifyOrphan(scan.scan_type, mcpStatus) === "resume") {
      await db.query(
        `UPDATE scans SET status='running', started_at=COALESCE(started_at, NOW())
         WHERE id=$1 AND status IN ('running', 'queued')`,
        [scan.id]
      );
      console.log(`[db] resume agentic scan ${scan.id} after backend restart (mcp=${mcpStatus?.status})`);
      watchAgentJob(scan.id, {}).catch((err) => {
        console.error(`[agentic] resume failed id=${scan.id}:`, err.message);
      });
      continue;
    }

    const updated = await db.query(
      `UPDATE scans SET status='error' WHERE id=$1 AND status IN ('running', 'queued')`,
      [scan.id]
    );
    if (updated.rowCount) {
      console.log(`[db] scans UPDATE id=${scan.id} status=error (orphaned after restart)`);
    }
  }
}

export default router;