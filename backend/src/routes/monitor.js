// backend/src/routes/monitor.js
// proxy monitor requests → MCP Python bridge (แหล่งเดียวที่เห็นทุก command ที่วิ่งเข้า Kali)
// ชี้ไปที่ mcp-python เท่านั้น — mcp-server (Node.js) ตัวเก่าถูกถอดออกไปแล้ว
import { Router } from "express";

const router = Router();
const MCP_URL = process.env.MCP_PYTHON_URL || "http://mcp-python:8088";

// GET /api/monitor — ดึง command history จาก MCP bridge
router.get("/", async (req, res) => {
  try {
    const limit = req.query.limit || 100;
    const resp = await fetch(`${MCP_URL}/monitor?limit=${limit}`);
    if (!resp.ok) throw new Error(`MCP responded ${resp.status}`);
    const data = await resp.json();
    res.json(data);
  } catch (err) {
    console.error("[monitor] fetch failed:", err.message);
    res.status(500).json({ error: err.message, commands: [] });
  }
});

// DELETE /api/monitor — ล้าง command log
router.delete("/", async (req, res) => {
  try {
    await fetch(`${MCP_URL}/monitor`, { method: "DELETE" });
    res.json({ cleared: true });
  } catch (err) {
    console.error("[monitor] clear failed:", err.message);
    res.status(500).json({ error: err.message });
  }
});

export default router;
