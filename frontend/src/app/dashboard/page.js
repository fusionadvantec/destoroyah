"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import Link from "next/link";
import { Plus, Terminal } from "lucide-react";

export default function DashboardPage() {
  const [scans, setScans] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getScans().then(setScans).catch(console.error).finally(() => setLoading(false));
    const t = setInterval(() => api.getScans().then(setScans).catch(console.error), 5000);
    return () => clearInterval(t);
  }, []);

  const activeScans = scans.filter(s => s.status === "running" || s.status === "analyzing");
  const doneScans   = scans.filter(s => s.status === "done");

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.5rem" }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 600, marginBottom: 4 }}>Dashboard</h1>
          <p style={{ color: "var(--text2)", fontSize: 13 }}>{scans.length} scans total</p>
        </div>
        <Link href="/new-scan" className="btn btn-primary">
          <Plus size={14} /> New scan
        </Link>
      </div>

      {/* Quick stats */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12, marginBottom: "1.5rem" }}>
        <div className="card">
          <div style={{ fontSize: 12, color: "var(--text2)", marginBottom: 6 }}>Total Scans</div>
          <div style={{ fontSize: 28, fontWeight: 700 }}>{loading ? "—" : scans.length}</div>
        </div>
        <div className="card" style={{ background: "var(--brand-dim)", borderColor: "var(--brand)" }}>
          <div style={{ fontSize: 12, color: "#7db8f0", marginBottom: 6 }}>Running</div>
          <div style={{ fontSize: 28, fontWeight: 700, color: "#7db8f0" }}>{loading ? "—" : activeScans.length}</div>
        </div>
        <div className="card" style={{ background: "#1a2e0a", borderColor: "#2e5210" }}>
          <div style={{ fontSize: 12, color: "#639922", marginBottom: 6 }}>Completed</div>
          <div style={{ fontSize: 28, fontWeight: 700, color: "#639922" }}>{loading ? "—" : doneScans.length}</div>
        </div>
      </div>

      {/* Active scans */}
      {activeScans.length > 0 && (
        <div className="card" style={{ marginBottom: "1rem" }}>
          <h2 style={{ fontSize: 14, fontWeight: 500, marginBottom: 12 }}>
            Active scans <span style={{ color: "#378add", fontSize: 12 }}>● {activeScans.length} running</span>
          </h2>
          {activeScans.map(s => (
            <Link key={s.id} href={`/scans/${s.id}`} style={{ display: "block", textDecoration: "none" }}>
              <div style={{ padding: "8px 0", borderBottom: "1px solid var(--border)", fontSize: 13 }}>
                <div style={{ fontWeight: 500, color: "var(--text)" }}>{s.project_name}</div>
                <div style={{ color: "var(--text2)", fontFamily: "monospace", fontSize: 12 }}>{s.targets?.join(", ")}</div>
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* Scans table */}
      <div className="card" style={{ padding: 0 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "12px 16px", borderBottom: "1px solid var(--border)" }}>
          <h2 style={{ fontSize: 14, fontWeight: 500 }}>Recent scans</h2>
          <Link href="/scans" style={{ fontSize: 12, color: "var(--brand)" }}>ดูทั้งหมด →</Link>
        </div>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr style={{ color: "var(--text2)", fontSize: 12 }}>
              <th style={{ textAlign: "left", padding: "8px 16px" }}>Project</th>
              <th style={{ textAlign: "left", padding: "8px 16px" }}>Target</th>
              <th style={{ textAlign: "left", padding: "8px 16px" }}>Type</th>
              <th style={{ textAlign: "left", padding: "8px 16px" }}>Status</th>
              <th style={{ textAlign: "right", padding: "8px 16px" }}>Outputs</th>
              <th style={{ textAlign: "left", padding: "8px 16px" }}>Date</th>
            </tr>
          </thead>
          <tbody>
            {scans.slice(0, 10).map(s => (
              <tr key={s.id} style={{ cursor: "pointer", borderTop: "1px solid var(--border)" }} onClick={() => window.location.href = `/scans/${s.id}`}>
                <td style={{ padding: "10px 16px", fontWeight: 500 }}>{s.project_name}</td>
                <td style={{ padding: "10px 16px", fontFamily: "monospace", color: "var(--text2)", fontSize: 12 }}>{s.targets?.[0]}</td>
                <td style={{ padding: "10px 16px", color: "var(--text2)" }}>{s.scan_type}</td>
                <td style={{ padding: "10px 16px" }}><StatusBadge status={s.status} /></td>
                <td style={{ padding: "10px 16px", textAlign: "right", color: "var(--text2)" }}>
                  <Terminal size={12} style={{ marginRight: 4, verticalAlign: "-1px" }} />
                  {s.output_count || 0}
                </td>
                <td style={{ padding: "10px 16px", color: "var(--text2)", fontSize: 12 }}>{new Date(s.created_at).toLocaleDateString("th-TH")}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {scans.length === 0 && !loading && (
          <div style={{ textAlign: "center", padding: "3rem", color: "var(--text2)" }}>
            ยังไม่มี scan — <Link href="/new-scan" style={{ color: "var(--brand)" }}>เริ่มสแกนแรก</Link>
          </div>
        )}
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const map = {
    queued:    ["#8b949e", "Queued"],
    running:   ["#378add", "● Running"],
    analyzing: ["#f5c842", "Analyzing"],
    done:      ["#639922", "Done"],
    error:     ["#e24b4a", "Error"],
  };
  const [color, label] = map[status] || map.queued;
  return <span style={{ fontSize: 11, padding: "2px 8px", borderRadius: 999, background: color+"22", color, border: `1px solid ${color}44` }}>{label}</span>;
}
