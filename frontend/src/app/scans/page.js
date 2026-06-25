"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import Link from "next/link";
import { Plus, Terminal } from "lucide-react";

export default function ScansPage() {
  const [scans, setScans] = useState([]);

  useEffect(() => {
    api.getScans().then(setScans).catch(console.error);
    const t = setInterval(() => api.getScans().then(setScans).catch(console.error), 5000);
    return () => clearInterval(t);
  }, []);

  return (
    <div style={{ maxWidth: 900, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem" }}>
        <h1 style={{ fontSize: 22, fontWeight: 600 }}>Scans</h1>
        <Link href="/new-scan" className="btn btn-primary"><Plus size={14} /> New scan</Link>
      </div>

      <div className="card" style={{ padding: 0 }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr style={{ color: "var(--text2)", fontSize: 12, background: "var(--bg3)" }}>
              {["Project","Targets","Type","Status","Outputs","Date",""].map((h, i) => (
                <th key={i} style={{ textAlign: i === 4 ? "right" : "left", padding: "10px 14px", borderBottom: "1px solid var(--border)", fontWeight: 500 }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {scans.map(s => (
              <tr key={s.id} style={{ borderBottom: "1px solid var(--border)", cursor: "pointer" }} onClick={() => window.location.href = `/scans/${s.id}`}>
                <td style={{ padding: "10px 14px", fontWeight: 500 }}>{s.project_name}</td>
                <td style={{ padding: "10px 14px", fontFamily: "monospace", color: "var(--text2)", fontSize: 12 }}>
                  {s.targets?.slice(0,2).join(", ")}{s.targets?.length > 2 ? ` +${s.targets.length-2}` : ""}
                </td>
                <td style={{ padding: "10px 14px", color: "var(--text2)" }}>{s.scan_type}</td>
                <td style={{ padding: "10px 14px" }}><StatusBadge status={s.status} /></td>
                <td style={{ padding: "10px 14px", textAlign: "right", color: "var(--text2)" }}>
                  <Terminal size={12} style={{ marginRight: 4, verticalAlign: "-1px" }} />{s.output_count || 0}
                </td>
                <td style={{ padding: "10px 14px", color: "var(--text2)", fontSize: 12 }}>{new Date(s.created_at).toLocaleDateString("th-TH")}</td>
                <td style={{ padding: "10px 14px" }}><Link href={`/scans/${s.id}`} style={{ color: "var(--brand)", fontSize: 12 }} onClick={e => e.stopPropagation()}>View →</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
        {scans.length === 0 && (
          <div style={{ textAlign: "center", padding: "3rem", color: "var(--text2)" }}>
            ยังไม่มี scan — <Link href="/new-scan" style={{ color: "var(--brand)" }}>เริ่มสแกนแรก</Link>
          </div>
        )}
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const map = { queued: ["#8b949e","Queued"], running: ["#378add","● Running"], analyzing: ["#f5c842","Analyzing"], done: ["#639922","Done"], error: ["#e24b4a","Error"] };
  const [color, label] = map[status] || map.queued;
  return <span style={{ fontSize: 11, padding: "2px 8px", borderRadius: 999, background: color+"22", color, border: `1px solid ${color}44` }}>{label}</span>;
}
