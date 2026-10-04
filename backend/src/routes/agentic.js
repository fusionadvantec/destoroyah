// backend/src/routes/agentic.js
import { Router } from "express";
import { db, redis } from "../index.js";
import { randomUUID } from "crypto";
import { getSettings } from "./settings.js";
import { AGENT_MAX_POLLS, AGENT_POLL_INTERVAL_MS, pendingAgentOutputs } from "../agenticOutputs.js";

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

    // เขียน scan_outputs ทุกครั้งที่ agent รายงาน tool ใหม่ แม้ status ยังเป็น running
    // ถ้าเขียนตอน done อย่างเดียว แล้ว poll หมดเวลาระหว่าง summary ผลที่รันจบแล้วจะไม่ถึง DB
    let processed = 0;
    let savedRows = 0;
    let result = null;

    const ingest = async (status) => {
      const pending = pendingAgentOutputs(status?.result?.tool_calls, processed);
      for (const row of pending) {
        if (!row.skip) {
          await db.query(
            `INSERT INTO scan_outputs (id, scan_id, tool, target, raw_output, flags)
             VALUES ($1,$2,$3,$4,$5,$6)`,
            [randomUUID(), scanId, row.tool, row.target, row.rawText, row.flags]
          );
          savedRows += 1;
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
        processed = row.index + 1;
      }
    };

    const readStatus = async () => {
      const statusResp = await fetchWithTimeout(
        `${MCP_PYTHON_URL}/agent/status/${scanId}`,
        {},
        15000
      );
      return statusResp.json();
    };

    for (let i = 0; i < AGENT_MAX_POLLS; i++) {
      await new Promise(r => setTimeout(r, AGENT_POLL_INTERVAL_MS));

      let status;
      try {
        status = await readStatus();
      } catch (pollErr) {
        // poll timeout ไม่ถือเป็น fatal — ลอง poll ต่อไป
        console.warn(`[agentic] poll ${i} timeout, retrying...`);
        continue;
      }

      await ingest(status);

      if (status.status === "done") {
        result = status.result;
        break;
      }

      if (status.status === "error") {
        throw new Error(status.error || "Agent failed");
      }
    }

    if (!result) {
      // กันช่วงที่ agent ตอบ done พอดีตอนครบจำนวน poll
      let status = null;
      try {
        status = await readStatus();
      } catch (finalErr) {
        console.warn(`[agentic] final status read failed: ${finalErr.message}`);
      }
      if (status) {
        await ingest(status);
        if (status.status === "done") result = status.result;
        else if (status.status === "error") throw new Error(status.error || "Agent failed");
      }
    }

    if (!result) {
      const budgetMin = Math.round((AGENT_MAX_POLLS * AGENT_POLL_INTERVAL_MS) / 60000);
      const kept = savedRows > 0 ? " ผล tool ที่รันจบแล้วถูกบันทึกไว้" : "";
      throw new Error(`Agent timeout — ไม่เสร็จภายใน ${budgetMin} นาที${kept}`);
    }

    // token usage อาจไม่มีถ้า provider ไม่คืน (เช่นบาง LocalAI backend) — เก็บเท่าที่มี
    const usage = result.usage || {};
    // provider/model จริงที่ agent ใช้ (resolve default ฝั่ง mcp แล้ว) เผื่อ update ให้ตรง
    const finalProvider = result.provider || ai.provider || null;
    const finalModel = result.model || ai.model || null;

    await db.query(
      `UPDATE scans
         SET status='done', completed_at=NOW(), agent_summary=$2,
             ai_provider=COALESCE($3, ai_provider),
             ai_model=COALESCE($4, ai_model),
             prompt_tokens=$5, completion_tokens=$6, total_tokens=$7
       WHERE id=$1`,
      [
        scanId, result.final_message || "",
        finalProvider, finalModel,
        usage.prompt_tokens ?? null,
        usage.completion_tokens ?? null,
        usage.total_tokens ?? null,
      ]
    );
    console.log(`[db] scans UPDATE id=${scanId} status=done (agentic, ${result.tool_calls?.length || 0} tool calls, tokens=${usage.total_tokens ?? "n/a"})`);
    await publish("status", { status: "done", agentSummary: result.final_message });
    await publish("ai_usage", {
      provider: finalProvider,
      model: finalModel,
      usage,
    });

  } catch (err) {
    console.error("[agentic] error:", err.message);
    await db.query("UPDATE scans SET status='error' WHERE id=$1", [scanId]);
    console.log(`[db] scans UPDATE id=${scanId} status=error (agentic)`);
    await publish("status", { status: "error", message: err.message });
  }
}

export default router;