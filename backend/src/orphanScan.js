// ตัดสินใจว่า scan ที่ค้างสถานะ running/queued หลัง backend รีสตาร์ทควรทำอะไร
// pipeline รันใน process เดียว ไม่มีคิว — process เก่าตายแล้ว classic scan รันต่อเองไม่ได้
// agentic เก็บผลไว้ในหน่วยความจำของ MCP จนกว่า backend จะเขียนลง scan_outputs

const RESUMABLE = new Set(["running", "done", "unreachable"]);

export function classifyOrphan(scanType, mcpStatus) {
  if (scanType !== "agentic") return "mark_error";
  const status = mcpStatus && mcpStatus.status;
  if (RESUMABLE.has(status)) return "resume";
  // not_found / error / ไม่มีสถานะ = job หายจาก MCP แล้ว โพลต่อก็ไม่ได้ผลกลับมา
  return "mark_error";
}

// แปลงผล agent ที่เสร็จแล้วเป็นแถว scan_outputs — ข้าม register_scan (เป็นแค่ setup)
export function agentOutputRows(result) {
  const rows = [];
  for (const tc of result?.tool_calls || []) {
    if (!tc || tc.tool === "register_scan") continue;
    const raw = tc.result?.raw_output;
    const rawText = raw || JSON.stringify(tc.result || {}, null, 2);
    const flags = tc.applied_flags || tc.result?.flags || "";
    rows.push({
      tool: tc.tool,
      target: tc.args?.target || "",
      rawText,
      flags,
      params: tc.params || {},
    });
  }
  return rows;
}
