// frontend/src/lib/api.js
// แอปรันแบบ local เครื่องเดียวผ่าน Docker Desktop จึงไม่มีระบบ auth
// ไม่มี token / Authorization header อีกต่อไป
const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000";

async function req(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

export const api = {
  // Scans
  getScans: () => req("/api/scans"),
  getScan: (id) => req(`/api/scans/${id}`),
  getScanOutputs: (id) => req(`/api/scans/${id}/outputs`),
  createScan: (data) => req("/api/scans", { method: "POST", body: JSON.stringify(data) }),
  createAgenticScan: (data) => req("/api/agentic/scan", { method: "POST", body: JSON.stringify(data) }),

  // Reports
  generateReport: (scanId) => req("/api/reports/generate", { method: "POST", body: JSON.stringify({ scanId }) }),
  getReport: (scanId) => req(`/api/reports/${scanId}`),

  // Settings — AI provider/model
  getSettings: () => req("/api/settings"),
  saveSettings: (data) => req("/api/settings", { method: "PUT", body: JSON.stringify(data) }),
  getProviders: () => req("/api/settings/providers"),

  // Tool parameter spec (single source of truth จาก MCP)
  getToolParams: () => req("/api/settings/tool-params"),
};
