"use client"; // This page is client-side rendered because it needs to poll the scan status and outputs in real-time
import { Suspense, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "../../../lib/api";
import { useScanSocket } from "../../../lib/useScanSocket";
import Link from "next/link";
import { FileText, Cpu, Bot } from "lucide-react";

function ScanDetailContent() {
  const { id } = useParams();
  const [scan, setScan] = useState(null);
  const [outputs, setOutputs] = useState([]);
  const [generatingReport, setGeneratingReport] = useState(false);
  const [expandedTool, setExpandedTool] = useState(null);
  const terminalRef = useRef(null);
  const { events } = useScanSocket(id);

  useEffect(() => {
    const load = () => api.getScan(id).then(setScan).catch(console.error);
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [id]);

  // โหลด outputs ที่บันทึกลง DB แล้ว — poll ระหว่าง scan กำลังรันด้วย
  // เพื่อให้เห็นความคืบหน้าตลอด ไม่ใช่รอจนจบ (และ refresh หน้ากลางคันก็ยังเห็นผล)
  useEffect(() => {
    if (!scan) return;
    const load = () => api.getScanOutputs(id).then(setOutputs).catch(console.error);
    load();
    if (scan.status === "running" || scan.status === "analyzing") {
      const t = setInterval(load, 3000);
      return () => clearInterval(t);
    }
  }, [scan?.status, id]);

  useEffect(() => {
    if (terminalRef.current) terminalRef.current.scrollTop = terminalRef.current.scrollHeight;
  }, [events]);

  const generateReport = async () => {
    setGeneratingReport(true);
    try {
      await api.generateReport(id);
      window.location.href = `/reports/${id}`;
    } catch (e) {
      alert("Error: " + e.message);
      setGeneratingReport(false);
    }
  };

  if (!scan) return <div style={{ color: "var(--text2)", padding: 40 }}>Loading...</div>;

  const isDone = scan.status === "done";
  const isRunning = scan.status === "running" || scan.status === "analyzing";
  const activeTool = events.filter(e => e.event === "tool_start").slice(-1)[0]?.tool;
  const doneTools = events.filter(e => e.event === "tool_done").map(e => e.tool);
  const isAgentic = scan.scan_type === "agentic";

  // ข้อมูล AI — จาก DB (scan.*) เสริมด้วย event realtime ระหว่างรัน
  const liveInfo = events.filter(e => e.event === "ai_info").slice(-1)[0];
  const liveUsage = events.filter(e => e.event === "ai_usage").slice(-1)[0];
  const aiProvider = scan.ai_provider || liveInfo?.provider;
  const aiModel = scan.ai_model || liveInfo?.model;
  const usage = {
    prompt: scan.prompt_tokens ?? liveUsage?.usage?.prompt_tokens,
    completion: scan.completion_tokens ?? liveUsage?.usage?.completion_tokens,
    total: scan.total_tokens ?? liveUsage?.usage?.total_tokens,
  };
  const fmt = (n) => (n === null || n === undefined ? null : Number(n).toLocaleString());
  const hasUsage = usage.prompt != null || usage.completion != null || usage.total != null;

  return (
    <div style={{ maxWidth: 900, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.5rem" }}>
        <div>
          <div style={{ fontSize: 12, color: "var(--text2)", marginBottom: 4 }}>
            <Link href="/scans" style={{ color: "var(--text2)" }}>Scans</Link> / {scan.project_name}
          </div>
          <h1 style={{ fontSize: 22, fontWeight: 600 }}>{scan.project_name}</h1>
          <div style={{ fontFamily: "monospace", fontSize: 12, color: "var(--text2)", marginTop: 4 }}>
            {scan.targets?.join(" · ")}
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {isDone && (
            <button className="btn btn-primary" onClick={generateReport} disabled={generatingReport}>
              <FileText size={14} /> {generatingReport ? "Generating..." : "Generate Report"}
            </button>
          )}
          {isRunning && (
            <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderRadius: 6, background: "var(--brand-dim)", color: "#7db8f0", fontSize: 13 }}>
              ↻ Running scan...
            </div>
          )}
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: "1rem" }}>
        {/* Tool sidebar */}
        <div className="card" style={{ alignSelf: "flex-start" }}>
          <div style={{ fontSize: 12, fontWeight: 500, color: "var(--text2)", marginBottom: 12, textTransform: "uppercase", letterSpacing: "0.04em" }}>Tools</div>
          {scan.tools?.filter(t => t !== "agentic").map(tool => {
            const done = doneTools.includes(tool);
            const active = activeTool === tool;
            return (
              <div key={tool} style={{ display: "flex", alignItems: "center", gap: 10, padding: "7px 0", borderBottom: "1px solid var(--border)", fontSize: 13 }}>
                <div style={{
                  width: 20, height: 20, borderRadius: "50%",
                  background: done ? "#1a2e0a" : active ? "var(--brand-dim)" : "var(--bg3)",
                  border: `1px solid ${done ? "#2e5210" : active ? "var(--brand)" : "var(--border)"}`,
                  display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, flexShrink: 0,
                  color: done ? "#639922" : active ? "var(--brand)" : "var(--text2)",
                }}>
                  {done ? "✓" : active ? "●" : ""}
                </div>
                <span style={{ fontFamily: "monospace", color: done ? "var(--text)" : active ? "#7db8f0" : "var(--text2)" }}>{tool}</span>
              </div>
            );
          })}
          {scan.scan_type === "agentic" && (
            <div style={{ fontSize: 12, color: "var(--text2)", lineHeight: 1.6, paddingTop: 8 }}>
              AI เลือก tool เอง — ดู log ด้านขวา
            </div>
          )}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {/* AI info + token usage — เฉพาะ agentic scan */}
          {isAgentic && (
            <div className="card">
              <div style={{ fontSize: 11, fontWeight: 500, color: "var(--text2)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 12, display: "flex", alignItems: "center", gap: 6 }}>
                <Bot size={13} /> AI Scan Information
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px 24px", fontSize: 13 }}>
                <div>
                  <div style={{ fontSize: 11, color: "var(--text2)" }}>AI Provider</div>
                  <div style={{ fontWeight: 500, color: "#7db8f0", display: "flex", alignItems: "center", gap: 5 }}>
                    <Cpu size={12} /> {aiProvider || "—"}
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: "var(--text2)" }}>Model</div>
                  <div style={{ fontWeight: 500, fontFamily: "monospace" }}>{aiModel || "—"}</div>
                </div>
              </div>

              <div style={{ marginTop: 14, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
                <div style={{ fontSize: 11, color: "var(--text2)", marginBottom: 8 }}>Token Usage</div>
                {hasUsage ? (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <TokenStat label="Prompt" value={fmt(usage.prompt)} />
                    <TokenStat label="Completion" value={fmt(usage.completion)} />
                    <TokenStat label="Total" value={fmt(usage.total)} highlight />
                  </div>
                ) : (
                  <div style={{ fontSize: 12.5, color: "var(--text2)" }}>
                    Token Usage: Not available{isRunning ? " (กำลังรัน...)" : ""}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Terminal */}
          <div className="card" style={{ padding: 0, overflow: "hidden" }}>
            <div style={{ padding: "10px 14px", borderBottom: "1px solid var(--border)", display: "flex", alignItems: "center", gap: 8 }}>
              <div style={{ display: "flex", gap: 6 }}>
                {["#e24b4a","#ef9f27","#639922"].map(c => <div key={c} style={{ width: 10, height: 10, borderRadius: "50%", background: c }} />)}
              </div>
              <span style={{ fontSize: 12, color: "var(--text2)", fontFamily: "monospace" }}>scan output</span>
            </div>
            <div ref={terminalRef} className="terminal" style={{ borderRadius: 0, border: "none", maxHeight: 300 }}>
              {events.length === 0 && isRunning && <span>Initializing scan pipeline...</span>}
              {events.map((e, i) => (
                <div key={i} style={{ marginBottom: 4 }}>
                  <span style={{ color: "#484f58" }}>[{new Date(e.ts).toLocaleTimeString()}] </span>
                  {e.event === "tool_start" && (
                    <span>
                      <span style={{ color: "#378add" }}>▶ {e.tool}</span> → <span style={{ color: "#f5c842" }}>{e.target}</span>
                      {paramsToStr(e.params) && <span style={{ color: "#a5a5f5" }}> {paramsToStr(e.params)}</span>}
                    </span>
                  )}
                  {e.event === "tool_done" && (
                    <span style={{ color: "#639922" }}>
                      ✓ {e.tool} done
                      {e.aiSelected && e.flags ? <span style={{ color: "#7db8f0" }}> · AI: {e.flags}</span> : (e.flags ? <span style={{ color: "var(--text2)" }}> · {e.flags}</span> : null)}
                    </span>
                  )}
                  {e.event === "ai_info" && <span style={{ color: "#7db8f0" }}>◆ AI provider: {e.provider}{e.model ? " · " + e.model : ""}</span>}
                  {e.event === "status" && <span style={{ color: e.status === "done" ? "#639922" : e.status === "error" ? "#e24b4a" : "#f5c842" }}>◆ {e.status}</span>}
                </div>
              ))}
            </div>
          </div>

          {/* Agent summary (agentic mode only) */}
          {isDone && scan.agent_summary && (
            <div className="card" style={{ background: "var(--brand-dim)", borderColor: "var(--brand)" }}>
              <div style={{ fontSize: 11, fontWeight: 500, color: "#7db8f0", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 8 }}>
                Agent Summary
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.7, color: "#a8c8e8" }}>{scan.agent_summary}</p>
            </div>
          )}

          {/* Raw outputs — โชว์ผลจริงจาก Kali ตรงๆ (เห็นระหว่างรันด้วย ไม่ต้องรอจบ) */}
          {outputs.length > 0 && (
            <div className="card" style={{ padding: 0, overflow: "hidden" }}>
              <div style={{ padding: "10px 16px", borderBottom: "1px solid var(--border)", fontSize: 13, fontWeight: 500, background: "var(--bg3)" }}>
                Raw Output ({outputs.length}){isRunning ? " · กำลังสแกน..." : ""}
              </div>
              {outputs.map(o => {
                const isOpen = expandedTool === o.id;
                return (
                  <div key={o.id} style={{ borderBottom: "1px solid var(--border)" }}>
                    <div
                      onClick={() => setExpandedTool(isOpen ? null : o.id)}
                      style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 16px", cursor: "pointer" }}
                    >
                      <span style={{ background: "var(--brand-dim)", color: "#7db8f0", padding: "2px 8px", borderRadius: 999, fontSize: 11, fontFamily: "monospace" }}>
                        {o.tool}
                      </span>
                      <span style={{ fontSize: 12, fontFamily: "monospace", color: "#f5c842" }}>{o.target}</span>
                      {o.flags && (
                        <span style={{ fontSize: 11, fontFamily: "monospace", color: "#a5a5f5" }} title={isAgentic ? "parameters เลือกโดย AI" : "parameters ที่ใช้"}>
                          {isAgentic ? "AI: " : ""}{o.flags}
                        </span>
                      )}
                      <span style={{ marginLeft: "auto", color: "var(--text2)", fontSize: 14 }}>{isOpen ? "▲" : "▼"}</span>
                    </div>
                    {isOpen && (
                      <pre style={{
                        margin: 0, padding: "12px 16px",
                        fontSize: 11, color: "#7ee787",
                        background: "#010409",
                        overflowX: "auto", maxHeight: 400,
                        whiteSpace: "pre-wrap", wordBreak: "break-all",
                        fontFamily: "monospace", lineHeight: 1.6,
                      }}>
                        {o.raw_output}
                      </pre>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// แปลง params object -> string สั้นๆ ให้แสดงใน terminal
function paramsToStr(params) {
  if (!params || typeof params !== "object") return "";
  const parts = [];
  for (const [k, v] of Object.entries(params)) {
    if (v === true) parts.push(k);
    else if (v === false || v === undefined || v === null || v === "") continue;
    else parts.push(`${k}=${v}`);
  }
  return parts.join(" ");
}

function TokenStat({ label, value, highlight }) {
  return (
    <div style={{
      flex: 1, minWidth: 90, padding: "8px 12px", borderRadius: 6,
      background: highlight ? "var(--brand-dim)" : "var(--bg3)",
      border: `1px solid ${highlight ? "var(--brand)" : "var(--border)"}`,
    }}>
      <div style={{ fontSize: 11, color: "var(--text2)" }}>{label}</div>
      <div style={{ fontSize: 16, fontWeight: 600, fontFamily: "monospace", color: highlight ? "#7db8f0" : "var(--text)" }}>
        {value ?? "—"}
      </div>
    </div>
  );
}

export default function ScanDetailPage() {
  return (
    <Suspense fallback={<div style={{ color: "var(--text2)", padding: 40 }}>Loading...</div>}>
      <ScanDetailContent />
    </Suspense>
  );
}
