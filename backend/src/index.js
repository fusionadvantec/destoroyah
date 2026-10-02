import express from "express";
import cors from "cors";
import { createServer } from "http";
import { Server } from "socket.io";
import { createClient } from "redis";
import pg from "pg";

// ── import routes ทั้งหมดที่ top-level ───────────────────
import scanRoutes    from "./routes/scans.js";
import reportRoutes  from "./routes/reports.js";
import monitorRoutes  from "./routes/monitor.js";
import agenticRoutes  from "./routes/agentic.js";
import settingsRoutes from "./routes/settings.js";
import { attachRedisErrorHandler, markAbandonedScans } from "./runtimeGuards.js";

const app        = express();
const httpServer = createServer(app);
export const io  = new Server(httpServer, { cors: { origin: "*" } });

app.use(cors());
app.use(express.json());

// ── DB + Redis + Ollama ───────────────────────────────────
export const db = new pg.Pool({ connectionString: process.env.DATABASE_URL });

export const redis = createClient({ url: process.env.REDIS_URL });
// ต้องติด listener ก่อน connect — ไม่งั้นซ็อกเก็ตหลุดจะเป็น Unhandled 'error' event แล้ว process ตาย
attachRedisErrorHandler(redis, "main");
await redis.connect();

// ── Idempotent migration ──────────────────────────────────
// เพิ่ม column/table ใหม่ให้ volume เดิมที่ init.sql ไม่ได้รันซ้ำ (ไม่ต้อง down -v)
// ปลอดภัยกับทั้ง fresh install (มีอยู่แล้วจาก init.sql) และ volume เก่า
async function migrate() {
  const stmts = [
    `ALTER TABLE scans ADD COLUMN IF NOT EXISTS ai_provider TEXT`,
    `ALTER TABLE scans ADD COLUMN IF NOT EXISTS ai_model TEXT`,
    `ALTER TABLE scans ADD COLUMN IF NOT EXISTS prompt_tokens INTEGER`,
    `ALTER TABLE scans ADD COLUMN IF NOT EXISTS completion_tokens INTEGER`,
    `ALTER TABLE scans ADD COLUMN IF NOT EXISTS total_tokens INTEGER`,
    `ALTER TABLE scan_outputs ADD COLUMN IF NOT EXISTS flags TEXT`,
    `CREATE TABLE IF NOT EXISTS app_settings (
       id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),
       ai_provider TEXT NOT NULL DEFAULT 'ollama',
       ai_model TEXT,
       updated_at TIMESTAMPTZ DEFAULT NOW()
     )`,
    `INSERT INTO app_settings (id, ai_provider, ai_model)
       VALUES (TRUE, 'ollama', 'qwen2.5:3b') ON CONFLICT (id) DO NOTHING`,
  ];
  for (const sql of stmts) await db.query(sql);
  console.log("[db] migration OK (ai provider/token columns + app_settings)");
}
try {
  await migrate();
} catch (err) {
  console.error("[db] migration failed:", err.message);
}

// สแกนที่ค้างจาก process รอบก่อนไม่มี pipeline มาเก็บต่อ — ตั้งเป็น error แทนที่จะโชว์ Running ตลอดไป
try {
  await markAbandonedScans(db);
} catch (err) {
  console.error("[db] abandoned scan cleanup failed:", err.message);
}

console.log("Backend started");
console.log(`   MCP    : ${process.env.MCP_PYTHON_URL || "http://mcp-python:8088"}`);
console.log(`   DB     : ${process.env.DATABASE_URL?.replace(/:([^:@]+)@/, ":***@")}`);

// ── Routes ────────────────────────────────────────────────
app.use("/api/scans",    scanRoutes);
app.use("/api/reports",  reportRoutes);
app.use("/api/monitor",  monitorRoutes);
app.use("/api/agentic", agenticRoutes);
app.use("/api/settings", settingsRoutes);
app.get("/health", (_, res) => res.json({ ok: true, model: process.env.OLLAMA_MODEL || "qwen2.5:3b" }));

// ── Realtime: Redis pub/sub → Socket.IO ──────────────────
const subscriber = redis.duplicate();
attachRedisErrorHandler(subscriber, "subscriber");
await subscriber.connect();

// scan updates
await subscriber.pSubscribe("scan:*", (message, channel) => {
  const scanId = channel.replace("scan:", "");
  io.to(`scan:${scanId}`).emit("update", JSON.parse(message));
});

// monitor realtime
await subscriber.subscribe("monitor:live", (message) => {
  io.emit("monitor", JSON.parse(message));
});

io.on("connection", (socket) => {
  socket.on("subscribe", (scanId) => socket.join(`scan:${scanId}`));
});

// ── Start ─────────────────────────────────────────────────
httpServer.listen(process.env.PORT || 4000, () => {
  console.log(`Backend on :${process.env.PORT || 4000}`);
});
