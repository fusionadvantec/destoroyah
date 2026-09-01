"use client";
import { Suspense, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "../../lib/api";
import { ChevronRight, ChevronLeft, Target, Cpu, FileCheck, Play, X, Sliders, Bot } from "lucide-react";

const TOOLS_LIST = ["nmap","nikto","gobuster","sqlmap","whatweb","dnsrecon"];

// คำแนะนำการใช้งานแต่ละ tool — บอกว่าใส่ input แบบไหน และควรใช้ตอนไหน
const TOOL_INFO = {
  nmap:     { desc: "สแกนพอร์ตและตรวจ service/version",              input: "IP หรือ hostname เช่น 192.168.1.10, scanme.nmap.org", when: "ใช้เริ่มต้นทุกงาน — ดูว่ามีพอร์ต/บริการอะไรเปิดบ้าง" },
  whatweb:  { desc: "ตรวจ fingerprint เทคโนโลยีเว็บ (CMS, framework, server)", input: "URL หรือ domain เช่น http://example.com, example.com", when: "ใช้ระบุว่าเว็บใช้เทคโนโลยีอะไร ก่อนเจาะลึก" },
  nikto:    { desc: "สแกนช่องโหว่และ misconfig ของ web server",       input: "URL เว็บ เช่น http://example.com",                     when: "ใช้เมื่อ target มีเว็บเปิด (พอร์ต 80/443)" },
  gobuster: { desc: "เดา path/directory ที่ซ่อนอยู่บนเว็บ",            input: "URL เว็บ เช่น http://example.com",                     when: "ใช้หาโฟลเดอร์/ไฟล์ที่ไม่ได้ลิงก์ไว้หน้าเว็บ" },
  sqlmap:   { desc: "ทดสอบช่องโหว่ SQL Injection",                    input: "URL ที่มี query string เช่น http://example.com/item?id=1", when: "ใช้เมื่อสงสัยว่ามีจุดรับ input ที่ต่อกับฐานข้อมูล" },
  dnsrecon: { desc: "เก็บข้อมูล DNS (subdomain, record ต่างๆ)",        input: "domain เช่น example.com",                             when: "ใช้ช่วง recon เพื่อหาชื่อโดเมน/subdomain" },
};
const SCAN_TYPES = [
  { id: "quick",  label: "Quick Scan",   desc: "Port scan + fingerprint · ~10 min", tools: ["nmap","whatweb"] },
  { id: "full",   label: "Full Pentest", desc: "ทุก tools + AI analysis · ~60 min", tools: TOOLS_LIST },
  { id: "webapp", label: "Web App Scan", desc: "SQLi, XSS, misconfig · ~30 min",    tools: ["nikto","gobuster","sqlmap","whatweb"] },
  { id: "agentic", label: "Agentic (AI เลือกเอง)", desc: "AI ตัดสินใจเรียก tool เอง · ~15-30 min", tools: [] },
];
const EST = { quick: "~10 min", full: "~60 min", webapp: "~30 min", agentic: "~15-30 min" };

// ประกอบ preview ของ flags จาก params (mirror ของ tool_params.build_flags ฝั่ง backend)
// optional ที่ไม่ได้เลือก → ไม่ใส่อะไร (ตรงกับ behavior จริง)
function buildFlagPreview(spec, params) {
  if (!spec) return "";
  const tokens = [];
  for (const p of spec) {
    const v = params?.[p.name];
    if (p.type === "bool") {
      if (v === true) tokens.push(p.flag);
      continue;
    }
    if (v === undefined || v === null || String(v).trim() === "") continue;
    const val = String(v).trim();
    if (p.type === "enum" && p.choices && !p.choices.includes(val)) continue;
    if (p.style === "attached") tokens.push(`${p.flag}${val}`);
    else if (p.style === "equals") tokens.push(`${p.flag}=${val}`);
    else tokens.push(`${p.flag} ${val}`);
  }
  return tokens.join(" ");
}

function NewScanContent() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [toolSpec, setToolSpec] = useState({});      // { tool: [paramSpec...] }
  const [aiProvider, setAiProvider] = useState(null); // { provider, model }
  const [form, setForm] = useState({
    projectName: "", targets: [], targetInput: "",
    scanType: "quick", tools: ["nmap","whatweb"],
    intensity: "normal", inScope: "", outScope: "", authorized: false,
    params: {}, // { tool: { paramName: value } }
  });

  // โหลด spec ของ parameter + provider ที่ตั้งค่าไว้
  useEffect(() => {
    api.getToolParams().then((r) => setToolSpec(r.tools || {})).catch(() => setToolSpec({}));
    api.getSettings().then(setAiProvider).catch(() => setAiProvider(null));
  }, []);

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }));

  const setParam = (tool, name, value) =>
    setForm(f => {
      const toolParams = { ...(f.params[tool] || {}) };
      if (value === false || value === undefined || value === "") delete toolParams[name];
      else toolParams[name] = value;
      const params = { ...f.params, [tool]: toolParams };
      if (Object.keys(toolParams).length === 0) delete params[tool];
      return { ...f, params };
    });

  const addTarget = () => {
    const v = form.targetInput.trim();
    if (v && !form.targets.includes(v)) set("targets", [...form.targets, v]);
    set("targetInput", "");
  };

  const selectScanType = (id) => {
    const t = SCAN_TYPES.find(s => s.id === id);
    set("scanType", id); set("tools", t.tools);
  };

  const toggleTool = (tool) => set("tools",
    form.tools.includes(tool) ? form.tools.filter(t => t !== tool) : [...form.tools, tool]
  );

  const submit = async () => {
    if (!form.authorized) { setError("ต้องยืนยันสิทธิ์ก่อน"); return; }
    setLoading(true);
    try {
      let scanId;
      if (form.scanType === "agentic") {
        // Agentic mode — AI เลือก tool + parameter เอง ผ่าน provider ที่ตั้งใน Settings
        const res = await api.createAgenticScan({
          projectName: form.projectName,
          targets: form.targets,
          objective: "หาช่องโหว่ความปลอดภัยทั้งหมดบน target ที่กำหนด เลือก tool ที่เหมาะสมเอง",
          provider: aiProvider?.provider,
          model: aiProvider?.model,
        });
        scanId = res.scanId;
      } else {
        const res = await api.createScan({
          projectName: form.projectName, targets: form.targets,
          scanType: form.scanType, tools: form.tools,
          intensity: form.intensity, inScope: form.inScope, outScope: form.outScope,
          params: form.params, // parameter ที่ user เลือก (optional)
        });
        scanId = res.scanId;
      }
      router.push(`/scans/${scanId}`);
    } catch (e) { setError(e.message); setLoading(false); }
  };

  const stepLabels = ["Target","Scan type","Authorization","Confirm"];
  const isAgentic = form.scanType === "agentic";

  return (
    <div style={{ maxWidth: 640, margin: "0 auto" }}>
      <div style={{ marginBottom: "1.5rem" }}>
        <h1 style={{ fontSize: 22, fontWeight: 600, marginBottom: 4 }}>New scan</h1>
        <p style={{ color: "var(--text2)", fontSize: 13 }}>กรอกข้อมูล target และเลือก tools ที่ต้องการ</p>
      </div>

      {/* Steps */}
      <div style={{ display: "flex", alignItems: "center", marginBottom: "1.5rem" }}>
        {stepLabels.map((label, i) => {
          const n = i + 1;
          return (
            <div key={n} style={{ display: "flex", alignItems: "center", flex: n < 4 ? 1 : 0 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <div style={{
                  width: 24, height: 24, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 600,
                  background: step > n ? "#639922" : step === n ? "#378add" : "var(--bg3)",
                  color: step >= n ? "white" : "var(--text2)",
                  border: step < n ? "1px solid var(--border)" : "none",
                }}>
                  {step > n ? "✓" : n}
                </div>
                <span style={{ fontSize: 12, color: step === n ? "var(--text)" : "var(--text2)", fontWeight: step === n ? 500 : 400 }}>{label}</span>
              </div>
              {n < 4 && <div style={{ flex: 1, height: 1, background: "var(--border)", margin: "0 10px" }} />}
            </div>
          );
        })}
      </div>

      {/* Step 1 */}
      {step === 1 && (
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16, color: "var(--text2)", fontSize: 12, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.04em" }}>
            <Target size={13} /> Project & Target
          </div>
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 6 }}>Project name</label>
            <input value={form.projectName} onChange={e => set("projectName", e.target.value)} placeholder="e.g. ACME Corp Q3 Assessment" />
          </div>
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 6 }}>Targets <span style={{ color: "var(--text2)", fontWeight: 400 }}>(กด Enter เพื่อเพิ่ม)</span></label>
            <div style={{ minHeight: 44, border: "1px solid var(--border)", borderRadius: 6, background: "var(--bg3)", padding: "6px 10px", display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}
              onClick={() => document.getElementById("t-input").focus()}>
              {form.targets.map(t => (
                <span key={t} style={{ display: "flex", alignItems: "center", gap: 4, background: "var(--brand-dim)", color: "#7db8f0", fontSize: 12, padding: "2px 8px", borderRadius: 999 }}>
                  {t}
                  <button onClick={() => set("targets", form.targets.filter(x => x !== t))} style={{ background: "none", border: "none", cursor: "pointer", color: "#7db8f0", padding: 0 }}><X size={12} /></button>
                </span>
              ))}
              <input id="t-input" value={form.targetInput}
                onChange={e => set("targetInput", e.target.value)}
                onKeyDown={e => e.key === "Enter" && (e.preventDefault(), addTarget())}
                placeholder={form.targets.length === 0 ? "192.168.1.1 หรือ https://example.com" : ""}
                style={{ border: "none", background: "transparent", padding: 0, minWidth: 180, flex: 1, outline: "none", color: "var(--text)" }} />
            </div>
            <div style={{ fontSize: 11, color: "var(--text2)", lineHeight: 1.6, marginTop: 8 }}>
              รองรับได้ทั้ง IP (192.168.1.10), hostname (example.com) และ URL (http://example.com/path?id=1).
              เครื่องมือกลุ่มเว็บ (nikto, gobuster, sqlmap, whatweb) ควรใส่เป็น URL ส่วน nmap และ dnsrecon ใช้ IP หรือ domain
            </div>
          </div>
          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 20 }}>
            <button className="btn btn-primary" onClick={() => setStep(2)} disabled={!form.projectName || form.targets.length === 0}>
              ถัดไป <ChevronRight size={14} />
            </button>
          </div>
        </div>
      )}

      {/* Step 2 */}
      {step === 2 && (
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16, color: "var(--text2)", fontSize: 12, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.04em" }}>
            <Cpu size={13} /> Scan type & Tools
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 8, marginBottom: 16 }}>
            {SCAN_TYPES.map(t => (
              <div key={t.id} onClick={() => selectScanType(t.id)} style={{
                border: `2px solid ${form.scanType === t.id ? "var(--brand)" : "var(--border)"}`,
                borderRadius: 8, padding: 12, cursor: "pointer",
                background: form.scanType === t.id ? "var(--brand-dim)" : "var(--bg3)",
              }}>
                <div style={{ fontSize: 13, fontWeight: 500, marginBottom: 4, color: form.scanType === t.id ? "#7db8f0" : "var(--text)" }}>{t.label}</div>
                <div style={{ fontSize: 11, color: "var(--text2)", lineHeight: 1.5 }}>{t.desc}</div>
              </div>
            ))}
          </div>
          {isAgentic ? (
            <div style={{ background: "var(--brand-dim)", border: "1px solid var(--brand)", borderRadius: 8, padding: "12px 14px" }}>
              <div style={{ fontSize: 13, fontWeight: 500, color: "#7db8f0", marginBottom: 6, display: "flex", alignItems: "center", gap: 6 }}>
                <Bot size={14} /> Agentic Mode
              </div>
              <p style={{ fontSize: 12, color: "#8b949e", lineHeight: 1.6 }}>
                AI จะตัดสินใจเองว่าจะเรียก tool ไหน ลำดับไหน <b style={{ color: "#7db8f0" }}>และเลือก parameter ของแต่ละ tool เอง</b>
                {" "}(nmap, nikto, gobuster, sqlmap, whatweb, dnsrecon)
                โดย <b style={{ color: "#7db8f0" }}>target ถูกล็อกตายตัว</b> — AI ไม่สามารถ scan เป้าหมายอื่นได้
              </p>
              <div style={{ marginTop: 10, fontSize: 12, color: "#8b949e", display: "flex", alignItems: "center", gap: 6 }}>
                <Cpu size={12} /> AI Provider:{" "}
                <b style={{ color: "#7db8f0" }}>{aiProvider?.provider || "ollama"}</b>
                {aiProvider?.model ? <span style={{ color: "var(--text2)" }}>· {aiProvider.model}</span> : null}
                <a href="/settings" style={{ color: "var(--brand)", marginLeft: 6, fontSize: 11 }}>เปลี่ยนใน Settings</a>
              </div>
            </div>
          ) : (
            <>
              <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 8 }}>Tools</label>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2,1fr)", gap: 6, marginBottom: 16 }}>
                {TOOLS_LIST.map(tool => {
                  const on = form.tools.includes(tool);
                  const info = TOOL_INFO[tool];
                  return (
                    <div key={tool} onClick={() => toggleTool(tool)} style={{
                      display: "flex", alignItems: "flex-start", gap: 8, padding: "10px 12px",
                      border: `1px solid ${on ? "var(--brand)" : "var(--border)"}`,
                      borderRadius: 6, cursor: "pointer",
                      background: on ? "var(--brand-dim)" : "var(--bg3)",
                    }}>
                      <div style={{ width: 16, height: 16, marginTop: 1, borderRadius: 3, background: on ? "var(--brand)" : "transparent", border: `1px solid ${on ? "var(--brand)" : "var(--border)"}`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, color: "white", flexShrink: 0 }}>
                        {on && "✓"}
                      </div>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: 13, fontWeight: 500, fontFamily: "monospace", color: on ? "#7db8f0" : "var(--text)" }}>{tool}</div>
                        <div style={{ fontSize: 11, color: "var(--text2)", lineHeight: 1.5, marginTop: 3 }}>{info.desc}</div>
                        <div style={{ fontSize: 10.5, color: "var(--text2)", lineHeight: 1.5, marginTop: 4 }}>
                          <span style={{ color: "#7db8f0" }}>Input:</span> {info.input}
                        </div>
                        <div style={{ fontSize: 10.5, color: "var(--text2)", lineHeight: 1.5, marginTop: 2 }}>
                          <span style={{ color: "#639922" }}>ใช้เมื่อ:</span> {info.when}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Parameter configuration ต่อ tool (optional) */}
              {form.tools.length > 0 && (
                <div style={{ marginBottom: 16 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8, fontSize: 13, fontWeight: 500 }}>
                    <Sliders size={13} /> Parameters <span style={{ color: "var(--text2)", fontWeight: 400, fontSize: 12 }}>(ตัวเลือกเสริม — ไม่กรอกก็ใช้ค่า default)</span>
                  </div>
                  {form.tools.map(tool => (
                    <ToolParamPanel
                      key={tool}
                      tool={tool}
                      spec={toolSpec[tool] || []}
                      values={form.params[tool] || {}}
                      onChange={(name, value) => setParam(tool, name, value)}
                    />
                  ))}
                </div>
              )}

              <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 8 }}>Intensity <span style={{ color: "var(--text2)", fontWeight: 400, fontSize: 12 }}>(ใช้เป็น default ของ nmap เมื่อไม่ตั้ง parameter เอง)</span></label>
              <div style={{ display: "flex", gap: 8 }}>
                {["stealth","normal","aggressive"].map(i => (
                  <div key={i} onClick={() => set("intensity", i)} style={{
                    flex: 1, padding: 8, borderRadius: 6, cursor: "pointer", textAlign: "center",
                    border: `1px solid ${form.intensity === i ? "var(--brand)" : "var(--border)"}`,
                    background: form.intensity === i ? "var(--brand-dim)" : "var(--bg3)",
                    color: form.intensity === i ? "#7db8f0" : "var(--text2)",
                  }}>
                    <div style={{ fontSize: 13, fontWeight: 500, marginBottom: 2, textTransform: "capitalize" }}>{i}</div>
                    <div style={{ fontSize: 11 }}>{i === "stealth" ? "ช้า เงียบ" : i === "normal" ? "สมดุล" : "เร็ว ดัง"}</div>
                  </div>
                ))}
              </div>
            </>
          )}
          <div style={{ display: "flex", justifyContent: "space-between", marginTop: 20 }}>
            <button className="btn btn-ghost" onClick={() => setStep(1)}><ChevronLeft size={14} /> ย้อนกลับ</button>
            <button className="btn btn-primary" onClick={() => setStep(3)}>ถัดไป <ChevronRight size={14} /></button>
          </div>
        </div>
      )}

      {/* Step 3 */}
      {step === 3 && (
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16, color: "var(--text2)", fontSize: 12, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.04em" }}>
            <FileCheck size={13} /> Authorization
          </div>
          <div style={{ background: "#3d2a0a", border: "1px solid #6b4910", borderRadius: 8, padding: "12px 14px", display: "flex", gap: 10, marginBottom: 16 }}>
            <span style={{ color: "#ef9f27", fontWeight: 700 }}>!</span>
            <p style={{ fontSize: 13, color: "#fbbf72", lineHeight: 1.6 }}>ต้องมีเอกสารยืนยันสิทธิ์ก่อน scan ทุกครั้ง การ scan โดยไม่ได้รับอนุญาตเป็นความผิดทางกฎหมาย</p>
          </div>
          <div style={{ marginBottom: 14 }}>
            <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 6 }}>In-scope</label>
            <textarea rows={3} value={form.inScope} onChange={e => set("inScope", e.target.value)} placeholder={"*.acme-corp.com\n10.0.0.0/24"} style={{ resize: "vertical" }} />
          </div>
          <div style={{ marginBottom: 16 }}>
            <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 6 }}>Out-of-scope</label>
            <textarea rows={2} value={form.outScope} onChange={e => set("outScope", e.target.value)} placeholder={"mail.acme-corp.com"} style={{ resize: "vertical" }} />
          </div>
          <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
            <input type="checkbox" id="auth" checked={form.authorized} onChange={e => set("authorized", e.target.checked)} style={{ width: 16, height: 16, marginTop: 2, cursor: "pointer" }} />
            <label htmlFor="auth" style={{ fontSize: 13, lineHeight: 1.6, cursor: "pointer" }}>ข้าพเจ้ายืนยันว่าได้รับอนุญาตจากเจ้าของระบบ และรับผิดชอบต่อการ scan นี้ทั้งหมด</label>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", marginTop: 20 }}>
            <button className="btn btn-ghost" onClick={() => setStep(2)}><ChevronLeft size={14} /> ย้อนกลับ</button>
            <button className="btn btn-primary" onClick={() => setStep(4)} disabled={!form.authorized}>ถัดไป <ChevronRight size={14} /></button>
          </div>
        </div>
      )}

      {/* Step 4 */}
      {step === 4 && (
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16, color: "var(--text2)", fontSize: 12, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.04em" }}>
            <Play size={13} /> สรุปก่อนเริ่ม scan
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13, marginBottom: 16 }}>
            <tbody>
              {[
                ["Project", form.projectName],
                ["Target", form.targets.join(", ")],
                ["Scan type", SCAN_TYPES.find(t => t.id === form.scanType)?.label],
                isAgentic ? ["AI Provider", `${aiProvider?.provider || "ollama"}${aiProvider?.model ? " · " + aiProvider.model : ""}`] : ["Tools", form.tools.join(", ")],
                !isAgentic ? ["Intensity", form.intensity] : null,
                ["Est. time", EST[form.scanType]],
              ].filter(Boolean).map(([k, v]) => (
                <tr key={k}>
                  <td style={{ padding: "8px 12px", background: "var(--bg3)", color: "var(--text2)", fontSize: 12, borderBottom: "1px solid var(--border)", width: 120 }}>{k}</td>
                  <td style={{ padding: "8px 12px", borderBottom: "1px solid var(--border)" }}>{v}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {/* Command preview — แสดง command/options ที่จะใช้จริงก่อนเริ่ม (manual only) */}
          {!isAgentic && (
            <div style={{ marginBottom: 16 }}>
              <div style={{ fontSize: 12, fontWeight: 500, color: "var(--text2)", marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.04em" }}>
                Command preview
              </div>
              <div style={{ background: "#010409", border: "1px solid var(--border)", borderRadius: 6, padding: "10px 14px", fontFamily: "monospace", fontSize: 12, color: "#7ee787", lineHeight: 1.8, overflowX: "auto" }}>
                {form.tools.length === 0 && <span style={{ color: "var(--text2)" }}>ยังไม่ได้เลือก tool</span>}
                {form.tools.map(tool => {
                  const preview = buildFlagPreview(toolSpec[tool], form.params[tool]);
                  const tgt = form.targets[0] || "<target>";
                  return (
                    <div key={tool}>
                      <span style={{ color: "#f5c842" }}>{tool}</span> {preview ? preview + " " : ""}{tgt}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
          {isAgentic && (
            <div style={{ marginBottom: 16, fontSize: 12, color: "var(--text2)", lineHeight: 1.6, display: "flex", gap: 8, alignItems: "flex-start" }}>
              <Bot size={14} color="#7db8f0" style={{ marginTop: 1, flexShrink: 0 }} />
              <span>tool และ parameter จะถูกเลือกโดย AI ({aiProvider?.provider || "ollama"}) ตอนเริ่ม scan — ดูรายละเอียดที่หน้า scan</span>
            </div>
          )}

          {error && <div style={{ background: "#3d1a1a", border: "1px solid #6b2020", borderRadius: 6, padding: "10px 14px", marginBottom: 12, fontSize: 13, color: "#e24b4a" }}>{error}</div>}
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <button className="btn btn-ghost" onClick={() => setStep(3)}><ChevronLeft size={14} /> ย้อนกลับ</button>
            <button className="btn btn-primary" onClick={submit} disabled={loading} style={{ minWidth: 120 }}>
              {loading ? "กำลังเริ่ม..." : <><Play size={14} /> เริ่ม scan</>}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// panel ตั้งค่า parameter ของ 1 tool
function ToolParamPanel({ tool, spec, values, onChange }) {
  const [open, setOpen] = useState(false);
  const count = Object.keys(values || {}).length;
  if (!spec || spec.length === 0) return null;

  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 6, marginBottom: 6, background: "var(--bg3)" }}>
      <div
        onClick={() => setOpen(o => !o)}
        style={{ display: "flex", alignItems: "center", gap: 8, padding: "9px 12px", cursor: "pointer" }}
      >
        <span style={{ fontFamily: "monospace", fontSize: 13, color: "#7db8f0" }}>{tool}</span>
        {count > 0 && (
          <span style={{ fontSize: 11, background: "var(--brand-dim)", color: "#7db8f0", padding: "1px 7px", borderRadius: 999 }}>{count} ตั้งค่า</span>
        )}
        <span style={{ marginLeft: "auto", color: "var(--text2)", fontSize: 13 }}>{open ? "▲" : "▼"}</span>
      </div>
      {open && (
        <div style={{ padding: "4px 12px 12px", display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid var(--border)" }}>
          {spec.map(p => (
            <ParamField key={p.name} p={p} value={values?.[p.name]} onChange={(v) => onChange(p.name, v)} />
          ))}
        </div>
      )}
    </div>
  );
}

// input ต่อ 1 parameter — bool=checkbox, enum=select, value=text
function ParamField({ p, value, onChange }) {
  const label = (
    <div style={{ fontSize: 12.5, fontWeight: 500, fontFamily: "monospace", color: "var(--text)" }}>
      {p.name}
      {p.required && <span style={{ color: "#e24b4a", marginLeft: 4 }}>*</span>}
    </div>
  );
  const desc = <div style={{ fontSize: 11, color: "var(--text2)", lineHeight: 1.5, marginTop: 2 }}>{p.description}</div>;

  if (p.type === "bool") {
    return (
      <label style={{ display: "flex", alignItems: "flex-start", gap: 8, cursor: "pointer" }}>
        <input type="checkbox" checked={value === true} onChange={e => onChange(e.target.checked)} style={{ width: 15, height: 15, marginTop: 2 }} />
        <div>{label}{desc}</div>
      </label>
    );
  }

  return (
    <div>
      {label}{desc}
      {p.type === "enum" ? (
        <select value={value ?? ""} onChange={e => onChange(e.target.value)} style={{ width: "100%", marginTop: 5 }}>
          <option value="">— ไม่ใช้ —</option>
          {p.choices?.map(c => <option key={c} value={c}>{c}</option>)}
        </select>
      ) : (
        <input value={value ?? ""} onChange={e => onChange(e.target.value)} placeholder={p.placeholder || ""} style={{ marginTop: 5 }} />
      )}
    </div>
  );
}

export default function NewScanPage() {
  return (
    <Suspense fallback={<div style={{ color: "var(--text2)", padding: 40 }}>Loading...</div>}>
      <NewScanContent />
    </Suspense>
  );
}
