// backend/src/routes/monitor.js
// proxy monitor requests → MCP server + forward realtime events
import { Router } from "express";
import { io } from "../index.js";

const router = Router();
const MCP_URL    = process.env.MCP_SERVER_URL || "http://mcp-server:3001";
const MCP_SECRET = process.env.MCP_SECRET     || "internal-secret-change-me";

const mcpHeaders = {
  "Content-Type": "application/json",
  "x-mcp-secret": MCP_SECRET,
};

// GET /api/monitor — ดึง command history
router.get("/", async (req, res) => {
  try {
    const limit = req.query.limit || 100;
    const resp = await fetch(`${MCP_URL}/monitor?limit=${limit}`, { headers: mcpHeaders });
    const data = await resp.json();
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// DELETE /api/monitor — clear log
router.delete("/", async (req, res) => {
  try {
    await fetch(`${MCP_URL}/monitor`, { method: "DELETE", headers: mcpHeaders });
    res.json({ cleared: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

export default router;
