// backend/src/routes/agentic.js
import { Router } from "express";
import { db, redis } from "../index.js";
import { randomUUID } from "crypto";
import { getSettings } from "./settings.js";
import { publishScanEvent } from "../scanEvents.js";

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
  const publish = (event, data) => publishScanEvent(redis, scanId, event, data);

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
        result = status.result;

        for (const tc of result.tool_calls || []) {
          if (tc.tool === "register_scan") continue; // setup ไม่ใช่ผลลัพธ์ tool
          const rawText = tc.result?.raw_output || JSON.stringify(tc.result || {}, null, 2);
          // flags/parameters ที่ AI เลือก (ผ่าน validate ที่ bridge แล้ว)
          const flags = tc.applied_flags || tc.result?.flags || "";
          await db.query(
            `INSERT INTO scan_outputs (id, scan_id, tool, target, raw_output, flags)
             VALUES ($1,$2,$3,$4,$5,$6)`,
            [randomUUID(), scanId, tc.tool, tc.args?.target || "", rawText, flags]
          );
          console.log(`[db] scan_outputs INSERT scan=${scanId} tool=${tc.tool} target=${tc.args?.target || ""} flags="${flags}" bytes=${rawText.length} (agentic)`);
          await publish("tool_done", {
            tool: tc.tool,
            target: tc.args?.target || "",
            output: rawText.slice(0, 1000),
            flags,
            params: tc.params || {},
            agentic: true,
            aiSelected: true, // ระบุชัดว่า parameter เลือกโดย AI
          });
        }
        break;
      }

      if (status.status === "error") {
        throw new Error(status.error || "Agent failed");
      }
    }

    if (!result) throw new Error("Agent timeout — ไม่เสร็จภายใน 10 นาที");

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