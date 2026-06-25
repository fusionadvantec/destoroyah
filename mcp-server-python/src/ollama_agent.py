# src/ollama_agent.py
"""
Ollama Agentic Loop — AI ตัดสินใจเองว่าจะเรียก tool ไหน ลำดับไหน
ใช้ HTTP Bridge (http_bridge.py) เป็นช่องทางเรียก tools — guardrail เดียวกับ Claude Desktop

Flow:
  1. user สร้าง scan → register_scan (target ถูกล็อกไว้)
  2. ส่ง system prompt + tool schema ให้ Ollama
  3. Ollama ตอบกลับมาว่าจะเรียก tool ไหน (function calling)
  4. เรียก HTTP Bridge → ผ่าน guardrail → รันจริงใน Kali
  5. ส่งผลกลับให้ Ollama อ่านต่อ → วนซ้ำจนกว่า Ollama จะบอกว่า "เสร็จแล้ว"

หมายเหตุ: qwen2.5:3b รองรับ function calling ระดับพื้นฐาน
ถ้าในอนาคตเปลี่ยนเป็น Claude — ใช้ mcp_server.py ผ่าน stdio แทนไฟล์นี้ได้เลย
เพราะ guardrail.py และ kali_executor.py เป็น core เดียวกัน
"""
import json
import logging
import httpx
from openai import OpenAI

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ollama-agent")

BRIDGE_URL = "http://localhost:8088"  # http_bridge.py ตอน standalone, หรือ http://mcp-bridge:8088 ใน docker
MAX_ITERATIONS = 8  # กัน infinite loop


class OllamaAgent:
    def __init__(self, ollama_url: str, model: str, bridge_url: str = BRIDGE_URL):
        self.client = OpenAI(base_url=f"{ollama_url}/v1", api_key="ollama")
        self.model = model
        self.bridge_url = bridge_url
        self.http = httpx.Client(base_url=bridge_url, timeout=300.0)

    def _get_tool_schemas(self) -> list[dict]:
        """ดึง tool definitions จาก HTTP Bridge แปลงเป็น OpenAI function format"""
        resp = self.http.get("/tools")
        tools = resp.json()["tools"]
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["inputSchema"],
                },
            }
            for t in tools
        ]

    def _execute_tool_call(self, tool_name: str, arguments: dict) -> dict:
        """เรียก tool ผ่าน HTTP Bridge — guardrail ทำงานที่นี่"""
        logger.info(f"[agent] calling tool: {tool_name} | args: {arguments}")

        if tool_name == "register_scan":
            resp = self.http.post("/register_scan", json=arguments)
            return resp.json()

        try:
            resp = self.http.post("/call_tool", json={"tool": tool_name, **arguments})
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            # guardrail บล็อก หรือ error อื่นๆ — ส่งกลับให้ AI รู้ จะได้ไม่ลองซ้ำ
            try:
                detail = e.response.json()
            except Exception:
                detail = {"error": str(e)}
            logger.warning(f"[agent] tool call failed: {detail}")
            return {"error": True, **detail}

    def run_scan(self, scan_id: str, targets: list[str], objective: str) -> dict:
        """
        เริ่ม agentic loop ให้ AI ตัดสินใจเอง

        scan_id: ID ของ scan session
        targets: target ที่ user อนุญาต (ล็อกด้วย guardrail)
        objective: คำสั่งภาษาธรรมชาติ เช่น "หา vulnerabilities ทั้งหมดบน target นี้"
        """
        tools = self._get_tool_schemas()

        system_prompt = f"""You are a penetration testing agent. You MUST call tools sequentially to complete the scan.

        MANDATORY WORKFLOW - follow exactly:
        1. Call register_scan first with scan_id="{scan_id}" and targets={targets}
        2. After register_scan succeeds, IMMEDIATELY call nmap with the target
        3. After nmap, call whatweb if target has web ports (80/443)
        4. After whatweb, call nikto on web targets
        5. After all tools finish, write a summary

        CRITICAL RULES:
        - You MUST call at least nmap after register_scan — do NOT stop after register_scan
        - scan_id MUST be "{scan_id}" in every tool call
        - target MUST be from this list only: {', '.join(targets)}
        - Keep calling tools until all steps are done, then write final summary

        Current targets: {', '.join(targets)}
        Start NOW by calling register_scan, then nmap immediately."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"เริ่ม scan target: {', '.join(targets)}"},
        ]

        tool_call_log = []

        for iteration in range(MAX_ITERATIONS):
            logger.info(f"[agent] iteration {iteration + 1}/{MAX_ITERATIONS}")

            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tools,
                temperature=0.1,
            )

            msg = response.choices[0].message
            messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": msg.tool_calls})

            # ── AI ไม่เรียก tool แล้ว = จบ loop ──────────────
            if not msg.tool_calls:
                logger.info("[agent] AI finished — no more tool calls")
                return {
                    "status": "completed",
                    "final_message": msg.content,
                    "tool_calls": tool_call_log,
                    "iterations": iteration + 1,
                }

            # ── AI เรียก tool — execute แล้วป้อนผลกลับ ───────
            for tc in msg.tool_calls:
                fn_name = tc.function.name
                try:
                    fn_args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    fn_args = {}

                # บังคับ scan_id ให้ตรงเสมอ — กัน AI ใส่ scan_id ผิด
                fn_args["scan_id"] = scan_id

                result = self._execute_tool_call(fn_name, fn_args)
                tool_call_log.append({"tool": fn_name, "args": fn_args, "result": result})

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, ensure_ascii=False)[:3000],
                })

        logger.warning(f"[agent] reached MAX_ITERATIONS ({MAX_ITERATIONS}) without completion")
        return {
            "status": "max_iterations_reached",
            "tool_calls": tool_call_log,
            "iterations": MAX_ITERATIONS,
        }
