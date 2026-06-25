import express from "express";
import cors from "cors";
import { createServer } from "http";
import { Server } from "socket.io";
import { createClient } from "redis";
import pg from "pg";

// ── import routes ทั้งหมดที่ top-level ───────────────────
import scanRoutes    from "./routes/scans.js";
import reportRoutes  from "./routes/reports.js";
import authRoutes    from "./routes/auth.js";
import monitorRoutes  from "./routes/monitor.js";
import agenticRoutes  from "./routes/agentic.js";

const app        = express();
const httpServer = createServer(app);
export const io  = new Server(httpServer, { cors: { origin: "*" } });

app.use(cors());
app.use(express.json());

// ── DB + Redis + Ollama ───────────────────────────────────
export const db = new pg.Pool({ connectionString: process.env.DATABASE_URL });

export const redis = createClient({ url: process.env.REDIS_URL });
await redis.connect();

console.log("✅ Backend started");
console.log(`   MCP    : ${process.env.MCP_PYTHON_URL || "http://mcp-python:8088"}`);
console.log(`   DB     : ${process.env.DATABASE_URL?.replace(/:([^:@]+)@/, ":***@")}`);

// ── Routes ────────────────────────────────────────────────
app.use("/api/auth",     authRoutes);
app.use("/api/scans",    scanRoutes);
app.use("/api/reports",  reportRoutes);
app.use("/api/monitor",  monitorRoutes);
app.use("/api/agentic", agenticRoutes);
app.get("/health", (_, res) => res.json({ ok: true, model: OLLAMA_MODEL }));

// ── Realtime: Redis pub/sub → Socket.IO ──────────────────
const subscriber = redis.duplicate();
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
  console.log(`🚀 Backend on :${process.env.PORT || 4000}`);
});
