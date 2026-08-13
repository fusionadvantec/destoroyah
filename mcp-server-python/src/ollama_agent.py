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
        # timeout เผื่อ tool ที่รันนาน (nikto/gobuster/sqlmap) — ให้มากกว่า hard-cap
        # ใน run_tool.sh (NET_TIMEOUT) เพื่อให้ tool ตัดจบเองก่อน httpx จะ timeout
        self.http = httpx.Client(base_url=bridge_url, timeout=httpx.Timeout(600.0, connect=10.0))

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
        except httpx.TimeoutException:
            # tool ใช้เวลานานเกิน timeout — อย่าให้ crash ทั้ง loop
            # ส่งกลับเป็น error dict ให้ AI ข้ามไป tool อื่นหรือสรุปแทน
            logger.warning(f"[agent] tool call timed out: {tool_name}")
            return {
                "error": True,
                "timeout": True,
                "message": f"'{tool_name}' timed out and was aborted. "
                           "Pick a DIFFERENT tool or write the final summary.",
            }
        except httpx.HTTPError as e:
            # network/connection error อื่นๆ — กันไม่ให้ loop ตายเช่นกัน
            logger.warning(f"[agent] tool call error: {e}")
            return {"error": True, "message": str(e)}

    def run_scan(self, scan_id: str, targets: list[str], objective: str) -> dict:
        """
        เริ่ม agentic loop ให้ AI ตัดสินใจเอง

        scan_id: ID ของ scan session
        targets: target ที่ user อนุญาต (ล็อกด้วย guardrail)
        objective: คำสั่งภาษาธรรมชาติ เช่น "หา vulnerabilities ทั้งหมดบน target นี้"
        """
        tools = self._get_tool_schemas()

        # สร้างรายการ tool แบบ dynamic จาก registry — เพิ่ม/ลบ tool แล้วไม่ต้องแก้ prompt
        # register_scan ถูกแยกออกเพราะเป็นขั้นตอนบังคับ ไม่ใช่ tool ให้ AI เลือก
        tool_catalog = "\n        ".join(
            f"- {t['function']['name']}: {t['function']['description']}"
            for t in tools
            if t["function"]["name"] != "register_scan"
        )

        system_prompt = f"""You are a penetration testing agent. Decide which tools to run to
        achieve the objective, based on the target and the results of previous tools.

        AVAILABLE TOOLS (choose the most appropriate for each step):
        {tool_catalog}

        MANDATORY RULES:
        1. Call register_scan FIRST with scan_id="{scan_id}" and targets={targets}.
        2. After register_scan, you MUST run at least one reconnaissance tool (e.g. nmap) —
           do NOT stop after register_scan.
        3. Use the results of earlier tools to choose the next tool
           (for example, only run web tools if web ports such as 80/443 are open).
        4. scan_id MUST be "{scan_id}" in every tool call.
        5. target MUST be from this list only: {', '.join(targets)}.
        6. NEVER call a tool you have already run on the same target — the result
           is already in the conversation. Pick a DIFFERENT tool, or if every useful
           tool has run, STOP calling tools and write the final summary.
        7. Keep calling tools until the objective is met, then write a final summary.

        Objective: {objective}
        Current targets: {', '.join(targets)}
        Start NOW by calling register_scan."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"เริ่ม scan target: {', '.join(targets)}"},
        ]

        tool_call_log = []
        executed: set[tuple[str, str]] = set()  # (tool, target) ที่รันไปแล้ว — กันรันซ้ำ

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

                # กัน AI สั่ง tool ซ้ำ target เดิม — ไม่ต้องรันจริง (เปลืองเวลา nmap/nikto)
                # ป้อนผลกลับไปบอกว่ารันแล้ว ให้ AI เลือก tool อื่นหรือสรุป
                dedup_key = (fn_name, fn_args.get("target", ""))
                if fn_name != "register_scan" and dedup_key in executed:
                    logger.info(f"[agent] skip duplicate tool call: {dedup_key}")
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({
                            "skipped": True,
                            "reason": f"'{fn_name}' already ran on '{dedup_key[1]}'. "
                                      "Its result is already above. Pick a DIFFERENT tool "
                                      "or write the final summary now.",
                        }, ensure_ascii=False),
                    })
                    continue

                result = self._execute_tool_call(fn_name, fn_args)
                executed.add(dedup_key)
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
