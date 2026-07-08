"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { io } from "socket.io-client";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000";
const SEV_COLOR = { started: "#378add", success: "#639922", error: "#e24b4a" };

function MonitorContent() {
  const [commands, setCommands] = useState([]);
  const [connected, setConnected] = useState(false);
  const [filter, setFilter] = useState("all");
  const [paused, setPaused] = useState(false);
  const [selected, setSelected] = useState(null);
  const bottomRef = useRef(null);
  const pausedRef = useRef(false);

  useEffect(() => { pausedRef.current = paused; }, [paused]);

  // load history + poll ทุก 2 วินาที (MCP bridge เก็บ log แบบ in-memory ไม่ได้ push ผ่าน socket)
  // การ poll ทำให้เห็น command ที่วิ่งระหว่าง scan แบบ near-realtime
  useEffect(() => {
    const load = () => {
      if (pausedRef.current) return;
      fetch(`${API}/api/monitor?limit=200`)
        .then(r => r.json())
        .then(d => setCommands(d.commands || []))
        .catch(() => {});
    };
    load();
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, []);

  // socket ใช้แค่บอกสถานะการเชื่อมต่อ (Live indicator)
  useEffect(() => {
    const socket = io(API);
    socket.on("connect",    () => setConnected(true));
    socket.on("disconnect", () => setConnected(false));
    return () => socket.disconnect();
  }, []);

  // auto-scroll เมื่อ newest-first ไม่ต้อง scroll
  const filtered = filter === "all" ? commands : commands.filter(c => c.status === filter);

  const clear = async () => {
    await fetch(`${API}/api/monitor`, { method: "DELETE" });
    setCommands([]);
    setSelected(null);
  };

  return (
    <div style={{ maxWidth: 1100, margin: "0 auto" }}>
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.25rem" }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 600, marginBottom: 4 }}>Command Monitor</h1>
          <p style={{ color: "var(--text2)", fontSize: 13 }}>
            ดูทุก command ที่ AI ส่งไปยัง Kali Linux แบบ realtime
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: connected ? "#639922" : "#e24b4a" }}>
            <div style={{ width: 8, height: 8, borderRadius: "50%", background: connected ? "#639922" : "#e24b4a" }} />
            {connected ? "Live" : "Disconnected"}
          </div>
          <button onClick={() => setPaused(p => !p)} style={{
            fontSize: 12, padding: "5px 12px", borderRadius: 6,
            background: paused ? "#3d2a0a" : "var(--bg3)",
            border: `1px solid ${paused ? "#6b4910" : "var(--border)"}`,
            color: paused ? "#ef9f27" : "var(--text2)", cursor: "pointer",
          }}>
            {paused ? "Resume" : "Pause"}
          </button>
          <button onClick={clear} style={{ fontSize: 12, padding: "5px 12px", borderRadius: 6, background: "var(--bg3)", border: "1px solid var(--border)", color: "var(--text2)", cursor: "pointer" }}>
            Clear
          </button>
        </div>
      </div>

      {/* Stats bar */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 8, marginBottom: "1rem" }}>
        {[
          { label: "Total", value: commands.length, color: "var(--text)" },
          { label: "Success", value: commands.filter(c=>c.status==="success").length, color: "#639922" },
          { label: "Error",   value: commands.filter(c=>c.status==="error").length,   color: "#e24b4a" },
          { label: "Running", value: commands.filter(c=>c.status==="started").length, color: "#378add" },
        ].map(({ label, value, color }) => (
          <div key={label} className="card" style={{ padding: "10px 14px" }}>
            <div style={{ fontSize: 11, color: "var(--text2)", marginBottom: 4 }}>{label}</div>
            <div style={{ fontSize: 24, fontWeight: 700, color }}>{value}</div>
          </div>
        ))}
      </div>

      {/* Filter */}
      <div style={{ display: "flex", gap: 6, marginBottom: "0.75rem" }}>
        {["all","started","success","error"].map(f => (
          <button key={f} onClick={() => setFilter(f)} style={{
            padding: "4px 12px", borderRadius: 6, fontSize: 12, cursor: "pointer",
            background: filter === f ? "var(--bg3)" : "transparent",
            border: `1px solid ${filter === f ? "var(--border)" : "transparent"}`,
            color: filter === f ? "var(--text)" : "var(--text2)",
            textTransform: "capitalize",
          }}>{f}</button>
        ))}
        <span style={{ marginLeft: "auto", fontSize: 12, color: "var(--text2)", alignSelf: "center" }}>
          {filtered.length} entries
        </span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: selected ? "1fr 380px" : "1fr", gap: "1rem" }}>
        {/* Command list */}
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          {/* Terminal header */}
          <div style={{ padding: "8px 14px", borderBottom: "1px solid var(--border)", display: "flex", alignItems: "center", gap: 8, background: "var(--bg3)" }}>
            <div style={{ display: "flex", gap: 5 }}>
              {["#e24b4a","#ef9f27","#639922"].map(c => <div key={c} style={{ width: 9, height: 9, borderRadius: "50%", background: c }} />)}
            </div>
            <span style={{ fontFamily: "monospace", fontSize: 12, color: "var(--text2)" }}>AI → Kali command log</span>
          </div>

          <div style={{ maxHeight: 500, overflowY: "auto", fontFamily: "monospace", fontSize: 12 }}>
            {filtered.length === 0 && (
              <div style={{ padding: "2rem", textAlign: "center", color: "var(--text2)" }}>
                ยังไม่มี commands — เริ่ม scan เพื่อดู AI สั่งงาน Kali
              </div>
            )}
            {filtered.map((cmd, i) => (
              <div key={cmd.id || i}
                onClick={() => setSelected(selected?.id === cmd.id ? null : cmd)}
                style={{
                  padding: "7px 14px",
                  borderBottom: "1px solid var(--border)",
                  cursor: "pointer",
                  background: selected?.id === cmd.id ? "var(--bg3)" : "transparent",
                  display: "flex", alignItems: "center", gap: 10,
                  transition: "background .1s",
                }}>
                {/* status dot */}
                <div style={{ width: 8, height: 8, borderRadius: "50%", background: SEV_COLOR[cmd.status] || "#8b949e", flexShrink: 0 }} />
                {/* timestamp */}
                <span style={{ color: "#484f58", flexShrink: 0, fontSize: 11 }}>
                  {new Date(cmd.ts).toLocaleTimeString("th-TH")}
                </span>
                {/* tool badge */}
                <span style={{ background: "var(--brand-dim)", color: "#7db8f0", padding: "1px 7px", borderRadius: 999, fontSize: 11, flexShrink: 0 }}>
                  {cmd.tool}
                </span>
                {/* target */}
                <span style={{ color: "#f5c842", flexShrink: 0 }}>{cmd.target}</span>
                {/* flags */}
                {cmd.flags && <span style={{ color: "#8b949e" }}>{cmd.flags}</span>}
                <span style={{ marginLeft: "auto", color: SEV_COLOR[cmd.status], flexShrink: 0, fontSize: 11 }}>
                  {cmd.status === "success" && `✓ ${cmd.durationMs}ms · ${cmd.outputLines} lines`}
                  {cmd.status === "error" && `✗ ${cmd.error?.slice(0,40)}`}
                  {cmd.status === "started" && "⟳ running..."}
                </span>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        </div>

        {/* Detail panel */}
        {selected && (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
                <div style={{ fontSize: 13, fontWeight: 500 }}>Command detail</div>
                <button onClick={() => setSelected(null)} style={{ background: "none", border: "none", cursor: "pointer", color: "var(--text2)", fontSize: 16 }}>✕</button>
              </div>
              {[
                ["Tool",     selected.tool],
                ["Target",   selected.target],
                ["Flags",    selected.flags || "(default)"],
                ["Status",   selected.status],
                ["Duration", `${selected.durationMs}ms`],
                ["Lines",    `${selected.outputLines} lines`],
                ["Scan ID",  selected.scanId?.slice(0,8)+"..."],
                ["Time",     new Date(selected.ts).toLocaleString("th-TH")],
              ].map(([k,v]) => (
                <div key={k} style={{ display: "flex", gap: 8, padding: "5px 0", borderBottom: "1px solid var(--border)", fontSize: 12 }}>
                  <span style={{ color: "var(--text2)", width: 70, flexShrink: 0 }}>{k}</span>
                  <span style={{ fontFamily: "monospace", color: k === "Status" ? SEV_COLOR[v] || "var(--text)" : "var(--text)", wordBreak: "break-all" }}>{v}</span>
                </div>
              ))}
              {selected.error && (
                <div style={{ marginTop: 10, background: "#3d1a1a", border: "1px solid #6b2020", borderRadius: 6, padding: "8px 10px", fontSize: 12, color: "#e24b4a", fontFamily: "monospace" }}>
                  {selected.error}
                </div>
              )}
            </div>

            {/* Output preview */}
            {selected.outputPreview && (
              <div className="card" style={{ padding: 0, overflow: "hidden" }}>
                <div style={{ padding: "7px 12px", borderBottom: "1px solid var(--border)", fontSize: 11, color: "var(--text2)", background: "var(--bg3)" }}>
                  Output preview (first 500 chars)
                </div>
                <pre style={{
                  margin: 0, padding: "10px 12px",
                  fontSize: 11, color: "#7ee787",
                  background: "#010409",
                  overflowX: "auto", maxHeight: 260,
                  whiteSpace: "pre-wrap", wordBreak: "break-all",
                  fontFamily: "monospace",
                }}>
                  {selected.outputPreview}
                </pre>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default function MonitorPage() {
  return (
    <Suspense fallback={<div style={{ color: "var(--text2)", padding: 40 }}>Loading...</div>}>
      <MonitorContent />
    </Suspense>
  );
}
