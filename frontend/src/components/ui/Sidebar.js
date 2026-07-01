"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Shield, LayoutDashboard, Radar, FileText, Settings, Terminal } from "lucide-react";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/scans",     label: "Scans",     icon: Radar },
  { href: "/reports",   label: "Reports",   icon: FileText },
  { href: "/monitor",   label: "Monitor",   icon: Terminal },
  { href: "/settings",  label: "Settings",  icon: Settings },
];

export default function Sidebar() {
  const path = usePathname();
  return (
    <aside style={{
      width: 200, minHeight: "100vh",
      background: "var(--bg2)", borderRight: "1px solid var(--border)",
      display: "flex", flexDirection: "column",
      padding: "1rem 0.75rem", gap: 4,
      position: "sticky", top: 0,
    }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 8px 16px", borderBottom: "1px solid var(--border)", marginBottom: 8 }}>
        <Shield size={18} color="#378add" />
        <span style={{ fontWeight: 600, color: "var(--text)", fontSize: 14 }}>DESTOROYAH</span>
      </div>

      {NAV.map(({ href, label, icon: Icon }) => {
        const active = path.startsWith(href);
        return (
          <Link key={href} href={href} style={{
            display: "flex", alignItems: "center", gap: 8,
            padding: "8px 10px", borderRadius: 6, textDecoration: "none",
            fontSize: 13,
            background: active ? "var(--bg3)" : "transparent",
            color: active ? "var(--text)" : "var(--text2)",
            border: active ? "1px solid var(--border)" : "1px solid transparent",
            fontWeight: active ? 500 : 400,
            transition: "all .15s",
          }}>
            <Icon size={15} />
            {label}
            {label === "Monitor" && (
              <span style={{ marginLeft: "auto", width: 7, height: 7, borderRadius: "50%", background: "#639922" }} title="Live" />
            )}
          </Link>
        );
      })}

      <div style={{ marginTop: "auto", padding: "8px 10px", fontSize: 11, color: "var(--text2)" }}>v1.0.0</div>
    </aside>
  );
}
