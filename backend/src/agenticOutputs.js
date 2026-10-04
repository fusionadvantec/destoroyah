// ช่วยแปลงผล agent ที่ยังรันไม่จบ ให้ backend เขียน scan_outputs ได้ทีละ tool
// agent เก็บ tool_calls ไว้ใน memory จนกว่า summary จะเสร็จ — ถ้า poll เลิกก่อน ผลจะหาย

// เพดานเวลาที่ backend รอ agent
// - summary/plan: OpenAI client timeout 600s และ retry เมื่อ timeout อีก 2 ครั้ง (~30 นาทีต่อ 1 call)
// - tool: run_tool.sh ตัดที่ 180s และ agent รันได้สูงสุด 6 ตัว = 18 นาที
// - plan ที่ช้าอีกหนึ่งรอบ ~10 นาที
// 58 นาทีคือกรณีที่ tools รันจบแล้วแต่ summary ยัง retry อยู่ จึงตั้ง poll ที่ 60 นาที
export const AGENT_POLL_INTERVAL_MS = 3000;
export const AGENT_MAX_POLLS = 1200;

export function pendingAgentOutputs(toolCalls, fromIndex = 0) {
  if (!Array.isArray(toolCalls)) return [];
  const start = Number.isInteger(fromIndex) && fromIndex > 0 ? fromIndex : 0;
  const items = [];
  for (let i = start; i < toolCalls.length; i++) {
    const tc = toolCalls[i];
    if (!tc || typeof tc !== "object" || tc.tool === "register_scan") {
      items.push({ index: i, skip: true });
      continue;
    }
    const raw = tc.result?.raw_output;
    const rawText = typeof raw === "string" && raw.length > 0
      ? raw
      : JSON.stringify(tc.result ?? {}, null, 2);
    items.push({
      index: i,
      skip: false,
      tool: tc.tool,
      target: tc.args?.target || "",
      rawText,
      flags: tc.applied_flags || tc.result?.flags || "",
      params: tc.params && typeof tc.params === "object" ? tc.params : {},
    });
  }
  return items;
}
