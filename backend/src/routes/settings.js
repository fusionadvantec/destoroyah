// backend/src/routes/settings.js
// จัดการค่าตั้งค่า AI provider/model ที่ user เลือกในหน้า Settings
// เก็บใน table app_settings (single row) — แอปรันเครื่องเดียวจึงไม่ผูกกับ user
import { Router } from "express";
import { db } from "../index.js";

const router = Router();
const MCP_URL = process.env.MCP_PYTHON_URL || "http://mcp-python:8088";

// fetch พร้อม timeout — proxy ไป mcp อาจช้าตอน list model
function fetchWithTimeout(url, options = {}, timeoutMs = 15000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(url, { ...options, signal: controller.signal }).finally(() => clearTimeout(timer));
}

// อ่านค่า settings ปัจจุบัน — ใช้ทั้งใน route นี้และตอนสร้าง agentic scan
export async function getSettings() {
  const { rows } = await db.query("SELECT ai_provider, ai_model FROM app_settings WHERE id = TRUE");
  if (rows[0]) return { provider: rows[0].ai_provider, model: rows[0].ai_model };
  // fallback ถ้ายังไม่มีแถว (เผื่อ init.sql เวอร์ชันเก่า)
  return { provider: process.env.AI_PROVIDER || "ollama", model: process.env.OLLAMA_MODEL || null };
}

// ─── GET /api/settings — ค่าที่เลือกไว้ปัจจุบัน ───────────
router.get("/", async (_req, res) => {
  try {
    res.json(await getSettings());
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ─── PUT /api/settings — บันทึก provider/model ที่เลือก ───
router.put("/", async (req, res) => {
  const { provider, model } = req.body || {};
  if (!provider) return res.status(400).json({ error: "provider required" });

  // จำกัดให้เลือกได้เฉพาะ provider ที่รองรับ — ไม่ให้ค่ามั่ว
  const SUPPORTED = ["ollama", "localai", "claude"];
  if (!SUPPORTED.includes(provider)) {
    return res.status(400).json({ error: `provider must be one of ${SUPPORTED.join(", ")}` });
  }

  try {
    await db.query(
      `INSERT INTO app_settings (id, ai_provider, ai_model, updated_at)
       VALUES (TRUE, $1, $2, NOW())
       ON CONFLICT (id) DO UPDATE SET ai_provider=$1, ai_model=$2, updated_at=NOW()`,
      [provider, model || null]
    );
    console.log(`[db] app_settings UPDATE provider=${provider} model=${model || "(default)"}`);
    res.json({ provider, model: model || null });
  } catch (err) {
    console.error("[settings] save failed:", err.message);
    res.status(500).json({ error: err.message });
  }
});

// ─── GET /api/settings/providers — รายชื่อ provider + model (live) ──
// proxy ไป mcp /providers (mcp เป็นตัวรู้จัก base_url/api key ของแต่ละ provider)
router.get("/providers", async (_req, res) => {
  try {
    const resp = await fetchWithTimeout(`${MCP_URL}/providers`, {}, 15000);
    res.json(await resp.json());
  } catch (err) {
    res.status(502).json({ error: `cannot reach MCP: ${err.message}` });
  }
});

// ─── GET /api/settings/tool-params — spec ของ parameter ทุก tool ──
// proxy ไป mcp /tool_params (single source of truth) ให้ frontend สร้าง UI
router.get("/tool-params", async (_req, res) => {
  try {
    const resp = await fetchWithTimeout(`${MCP_URL}/tool_params`, {}, 10000);
    res.json(await resp.json());
  } catch (err) {
    res.status(502).json({ error: `cannot reach MCP: ${err.message}` });
  }
});

export default router;
