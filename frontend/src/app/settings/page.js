"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { Cpu, Check, AlertTriangle, Save } from "lucide-react";

// คำอธิบายแต่ละ provider — ให้ user เข้าใจว่าเลือกอะไร
const PROVIDER_INFO = {
  ollama: { desc: "รันโมเดลบน Windows host โดยตรง (qwen2.5:3b เสถียรสุดสำหรับ function calling)" },
  localai: { desc: "LocalAI container — OpenAI-compatible รองรับ GGUF เช่น gemma-3-1b" },
  claude: { desc: "Claude API ของ Anthropic — ต้องตั้งค่า ANTHROPIC_API_KEY ใน .env ก่อนใช้" },
};

export default function SettingsPage() {
  const [providers, setProviders] = useState([]);
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState(null); // { type: 'ok'|'error', text }

  // โหลด provider ที่ใช้ได้ + ค่าที่บันทึกไว้
  useEffect(() => {
    (async () => {
      try {
        const [prov, current] = await Promise.all([
          api.getProviders().catch(() => ({ providers: [] })),
          api.getSettings().catch(() => ({ provider: "ollama", model: null })),
        ]);
        setProviders(prov.providers || []);
        setProvider(current.provider || "ollama");
        setModel(current.model || "");
      } catch (e) {
        setMsg({ type: "error", text: e.message });
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const current = providers.find((p) => p.id === provider);
  const models = current?.models || [];

  // เมื่อเปลี่ยน provider — reset model เป็น default ของ provider นั้น
  const selectProvider = (id) => {
    setProvider(id);
    const p = providers.find((x) => x.id === id);
    setModel(p?.default_model || "");
    setMsg(null);
  };

  const save = async () => {
    setSaving(true);
    setMsg(null);
    try {
      await api.saveSettings({ provider, model: model || null });
      setMsg({ type: "ok", text: "บันทึกแล้ว — scan ใหม่จะใช้ AI provider นี้" });
    } catch (e) {
      setMsg({ type: "error", text: e.message });
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div style={{ color: "var(--text2)", padding: 40 }}>Loading...</div>;

  return (
    <div style={{ maxWidth: 640, margin: "0 auto" }}>
      <div style={{ marginBottom: "1.5rem" }}>
        <h1 style={{ fontSize: 22, fontWeight: 600, marginBottom: 4 }}>Settings</h1>
        <p style={{ color: "var(--text2)", fontSize: 13 }}>เลือก AI provider และ model ที่จะใช้กับ Agentic Scan</p>
      </div>

      <div className="card">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16, color: "var(--text2)", fontSize: 12, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.04em" }}>
          <Cpu size={13} /> AI Provider
        </div>

        {/* provider cards */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 8, marginBottom: 18 }}>
          {providers.map((p) => {
            const on = provider === p.id;
            return (
              <div
                key={p.id}
                onClick={() => selectProvider(p.id)}
                style={{
                  border: `2px solid ${on ? "var(--brand)" : "var(--border)"}`,
                  borderRadius: 8, padding: 12, cursor: "pointer",
                  background: on ? "var(--brand-dim)" : "var(--bg3)",
                  position: "relative",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
                  <span style={{ fontSize: 13, fontWeight: 600, color: on ? "#7db8f0" : "var(--text)" }}>{p.label}</span>
                  {p.available
                    ? <Check size={14} color="#639922" />
                    : <AlertTriangle size={14} color="#ef9f27" />}
                </div>
                <div style={{ fontSize: 11, color: "var(--text2)", lineHeight: 1.5 }}>
                  {PROVIDER_INFO[p.id]?.desc || ""}
                </div>
                {!p.available && (
                  <div style={{ fontSize: 10.5, color: "#ef9f27", marginTop: 6 }}>
                    {p.requires_api_key ? "ยังไม่ได้ตั้ง API key" : "ยังไม่พบ model ที่ใช้ได้"}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* model select */}
        <label style={{ display: "block", fontSize: 13, fontWeight: 500, marginBottom: 6 }}>Model</label>
        {models.length > 0 ? (
          <select value={model} onChange={(e) => setModel(e.target.value)} style={{ width: "100%" }}>
            {models.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        ) : (
          <input
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder={current?.default_model || "ชื่อ model"}
          />
        )}
        <div style={{ fontSize: 11, color: "var(--text2)", marginTop: 8, lineHeight: 1.6 }}>
          {models.length > 0
            ? `พบ ${models.length} model บน ${current?.label}`
            : `ยังดึงรายชื่อ model ไม่ได้ — พิมพ์ชื่อ model เอง (ค่าเริ่มต้น: ${current?.default_model || "-"})`}
        </div>

        {msg && (
          <div style={{
            marginTop: 16, padding: "10px 14px", borderRadius: 6, fontSize: 13,
            background: msg.type === "ok" ? "#1a2e0a" : "#3d1a1a",
            border: `1px solid ${msg.type === "ok" ? "#2e5210" : "#6b2020"}`,
            color: msg.type === "ok" ? "#8fce4f" : "#e24b4a",
          }}>
            {msg.text}
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 20 }}>
          <button className="btn btn-primary" onClick={save} disabled={saving || !provider} style={{ minWidth: 120 }}>
            <Save size={14} /> {saving ? "กำลังบันทึก..." : "บันทึก"}
          </button>
        </div>
      </div>
    </div>
  );
}
