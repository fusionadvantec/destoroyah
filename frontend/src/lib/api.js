// frontend/src/lib/api.js
const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000";

async function req(path, options = {}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("token") : null;
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token && { Authorization: `Bearer ${token}` }),
      ...options.headers,
    },
    ...options,
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

export const api = {
  // Auth
  login: (email, password) => req("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (data) => req("/api/auth/register", { method: "POST", body: JSON.stringify(data) }),

  // Scans
  getScans: () => req("/api/scans"),
  getScan: (id) => req(`/api/scans/${id}`),
  getScanOutputs: (id) => req(`/api/scans/${id}/outputs`),
  createScan: (data) => req("/api/scans", { method: "POST", body: JSON.stringify(data) }),
  createAgenticScan: (data) => req("/api/agentic/scan", { method: "POST", body: JSON.stringify(data) }),

  // Reports
  generateReport: (scanId) => req("/api/reports/generate", { method: "POST", body: JSON.stringify({ scanId }) }),
  getReport: (scanId) => req(`/api/reports/${scanId}`),
};
