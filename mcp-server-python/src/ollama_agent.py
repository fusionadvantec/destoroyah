# src/ollama_agent.py
"""
AI Agent (Plan-then-Execute) — AI เลือกชุด tools + parameters ตั้งแต่แรก แล้วสรุปผลทีเดียว
รองรับหลาย provider (Ollama / LocalAI / Claude) ผ่าน providers.py — ไม่ hard-code ตัวเดียว
ใช้ HTTP Bridge (http_bridge.py) เป็นช่องทางเรียก tools — guardrail เดียวกับ Claude Desktop

Flow (3 เฟส ไม่มี feedback loop):
  1. user สร้าง scan → register_scan (target ถูกล็อกไว้)
  2. PLAN    — ถาม AI ครั้งเดียวว่าจะใช้ tool อะไรบ้าง + parameter อะไรบ้าง (เลือกล่วงหน้า)
  3. EXECUTE — รัน register_scan + ทุก tool ที่วางแผนไว้ ผ่าน HTTP Bridge → guardrail → Kali
  4. SUMMARY — ป้อนผลทั้งหมดกลับให้ AI สรุปทีเดียว

เหตุผลที่เลือกแบบ plan-then-execute แทน agentic loop:
  - AI เลือกแค่ "ชื่อ tool + parameter" ส่วน target/scan_id ถูกล็อกไว้เสมอ (ปลอดภัยต่อ guardrail)
  - ไม่ต้องพึ่ง function-calling หลายรอบซึ่งโมเดลเล็ก (qwen2.5:3b, gemma-3-1b) ทำได้ไม่เสถียร
  - จำนวน AI call คงที่ (plan 1 + summary 1) คาดเดาเวลา/นับ token ได้ง่ายกว่า loop

parameter ที่ AI เลือกได้จำกัดอยู่ใน tool_params.TOOL_PARAMS เท่านั้น และถูก validate
ที่ฝั่ง bridge (/call_tool) อีกชั้น — AI สร้าง flag มั่วๆ ไม่ได้
"""
import json
import logging

import httpx

import providers
from tool_params import get_tool_params

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ai-agent")

BRIDGE_URL = "http://localhost:8088"
MAX_TOOLS = 6  # จำกัดจำนวน tool ต่อ scan — กัน AI เลือกเยอะเกินจนรันนาน


def locked_targets(targets: list | None) -> list[str]:
    """คืนทุก target ที่ user ส่งมา ตามลำดับเดิม

    AI เลือก เพิ่ม หรือตัด target ไม่ได้ — ค่าที่ user ให้มาต้องถูกรันครบ
    ข้ามค่าที่ไม่ได้เป็น string, ค่าว่าง และตัวซ้ำ
    """
    seen: set[str] = set()
    locked: list[str] = []
    for raw in targets or []:
        if not isinstance(raw, str):
            continue
        target = raw.strip()
        if not target or target in seen:
            continue
        seen.add(target)
        locked.append(target)
    return locked


class AIAgent:
    def __init__(self, bridge_url: str = BRIDGE_URL):
        self.bridge_url = bridge_url
        # timeout เผื่อ tool ที่รันนาน (nikto/gobuster/sqlmap)
        self.http = httpx.Client(base_url=bridge_url, timeout=httpx.Timeout(600.0, connect=10.0))

    # ─── tool schema จาก bridge ──────────────────────────────
    def _get_tool_schemas(self) -> list[dict]:
        resp = self.http.get("/tools")
        return resp.json()["tools"]

    def _execute_tool_call(self, tool_name: str, arguments: dict) -> dict:
        """เรียก tool ผ่าน HTTP Bridge — guardrail + parameter validation ทำงานที่นี่"""
        logger.info(f"[agent] calling tool: {tool_name} | args: {arguments}")

        if tool_name == "register_scan":
            resp = self.http.post("/register_scan", json=arguments)
            return resp.json()

        try:
            resp = self.http.post("/call_tool", json={"tool": tool_name, **arguments})
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            try:
                detail = e.response.json()
            except Exception:
                detail = {"error": str(e)}
            logger.warning(f"[agent] tool call failed: {detail}")
            return {"error": True, **detail}
        except httpx.TimeoutException:
            logger.warning(f"[agent] tool call timed out: {tool_name}")
            return {"error": True, "timeout": True,
                    "message": f"'{tool_name}' timed out and was aborted."}
        except httpx.HTTPError as e:
            logger.warning(f"[agent] tool call error: {e}")
            return {"error": True, "message": str(e)}

    # ─── PLAN phase ──────────────────────────────────────────
    def _plan(self, client, model: str, tool_catalog: str, valid_names: set[str],
              targets: list[str], objective: str) -> tuple[list[dict], dict]:
        """
        ถาม AI ครั้งเดียวว่าจะใช้ tool อะไร + parameter อะไรบ้าง

        คืน (plan, usage):
          plan  = [{"name": "nmap", "params": {"-sV": true, "-p": "80,443"}}, ...]
          usage = token usage ของ call นี้ (อาจว่างถ้า provider ไม่คืน)
        AI เลือกได้แค่ tool name + parameter ที่ระบุใน catalog — target/scan_id ล็อกไว้
        """
        system_prompt = f"""You are a penetration testing planner. Given a locked target and an
objective, decide the COMPLETE set of tools to run AND which parameters to use for each.
You choose everything UP FRONT and will NOT see intermediate results.

AVAILABLE TOOLS AND THEIR SUPPORTED PARAMETERS:
{tool_catalog}

RULES:
1. Return ONLY valid JSON, exactly:
   {{"tools": [{{"name": "tool_name", "params": {{"<param>": <value>}}}}, ...]}}
2. "params" is optional per tool. Omit it, or use {{}}, to run the tool with defaults.
3. Only use parameter names listed for that tool above. Boolean params take true/false.
   Value/enum params take a string. Do NOT invent parameters or flags.
4. Order tools logically: reconnaissance first (e.g. nmap), then specialized tools.
5. Use each tool at most once. Do NOT include register_scan.
6. Pick the MINIMUM set needed for the objective.
7. Do NOT choose the target — it is already fixed by the user.

Objective: {objective}
Locked targets (fixed by the user — you cannot add, drop, or change them;
every tool you pick is executed against EACH of these targets): {', '.join(targets)}"""

        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": "Return the JSON tool plan now."},
            ],
            temperature=0.1,
        )
        content = (resp.choices[0].message.content or "").strip()
        usage = providers.usage_to_dict(getattr(resp, "usage", None))
        logger.info(f"[agent] plan raw response: {content[:500]}")

        plan = self._parse_plan(content, valid_names)

        # ตอบไม่เป็น JSON ที่ใช้ได้เลย — fallback recon ด้วย nmap อย่างเดียว
        if not plan:
            fallback = "nmap" if "nmap" in valid_names else next(iter(valid_names), None)
            logger.warning(f"[agent] plan empty/unparseable — fallback to: {fallback}")
            plan = [{"name": fallback, "params": {}}] if fallback else []

        # dedup รักษาลำดับ + cap จำนวน tool
        seen: set[str] = set()
        ordered = [t for t in plan if not (t["name"] in seen or seen.add(t["name"]))]
        return ordered[:MAX_TOOLS], usage

    @staticmethod
    def _parse_plan(content: str, valid_names: set[str]) -> list[dict]:
        """แกะ list ของ {name, params} จาก response — รองรับ JSON ที่ห่อด้วยข้อความ"""
        obj = None
        try:
            obj = json.loads(content)
        except json.JSONDecodeError:
            start, end = content.find("{"), content.rfind("}")
            if start != -1 and end > start:
                try:
                    obj = json.loads(content[start:end + 1])
                except json.JSONDecodeError:
                    obj = None

        items = []
        if isinstance(obj, dict):
            items = obj.get("tools", [])
        elif isinstance(obj, list):
            items = obj

        out: list[dict] = []
        for it in items:
            # รองรับทั้งรูปแบบใหม่ {"name","params"} และเก่า "tool_name"
            if isinstance(it, str):
                name, params = it.strip(), {}
            elif isinstance(it, dict):
                name = str(it.get("name", "")).strip()
                params = it.get("params") if isinstance(it.get("params"), dict) else {}
            else:
                continue
            if name in valid_names:
                out.append({"name": name, "params": params})
        return out

    # ─── SUMMARY phase ───────────────────────────────────────
    def _summarize(self, client, model: str, targets: list[str], objective: str,
                   tool_call_log: list[dict]) -> tuple[str, dict]:
        sections = []
        for tc in tool_call_log:
            res = tc.get("result") or {}
            raw = res.get("raw_output")
            body = raw if isinstance(raw, str) else json.dumps(res, ensure_ascii=False)
            sections.append(f"### {tc['tool']} (target: {tc['args'].get('target', '')})\n{body[:2000]}")
        results_text = "\n\n".join(sections) if sections else "(no tools were executed)"

        system_prompt = """You are a penetration testing analyst. Summarize the scan results below.
The summary MUST cover:
- Which tools were executed and against which target.
- The important findings from each tool (open ports, services, vulnerabilities, endpoints, etc.).
- Whether the scan objective was achieved.
- Recommended next steps, if any.
Be concise and factual. Base the summary ONLY on the provided tool output — do not invent findings."""

        user_prompt = (
            f"Objective: {objective}\n"
            f"Target: {', '.join(targets)}\n\n"
            f"Tool results:\n{results_text}"
        )

        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        usage = providers.usage_to_dict(getattr(resp, "usage", None))
        return (resp.choices[0].message.content or ""), usage

    # ─── main entry ──────────────────────────────────────────
    def run_scan(self, scan_id: str, targets: list[str], objective: str,
                 provider: str | None = None, model: str | None = None) -> dict:
        """
        เริ่ม scan แบบ plan-then-execute โดยใช้ provider/model ที่เลือกจาก Settings

        คืน dict รวม final_message, tool_calls, planned, usage (token), provider info
        """
        # ทุก target ที่ user ส่งมาต้องถูกรัน — AI เลือกไม่ได้ และห้ามเหลือแค่ตัวแรก
        targets = locked_targets(targets)
        if not targets:
            raise ValueError("no targets")

        client, cfg = providers.build_client(provider, model)
        model_name = cfg["model"]
        logger.info(f"[agent] provider={cfg['provider']} model={model_name} targets={targets}")

        schemas = self._get_tool_schemas()
        valid_names = {
            t["name"] for t in schemas if t["name"] != "register_scan"
        }

        # catalog รวม description + parameter ที่รองรับ ให้ AI เลือกได้ถูก
        tool_catalog = self._build_catalog(schemas, valid_names)

        # ── PLAN ──────────────────────────────────────────────
        plan, plan_usage = self._plan(client, model_name, tool_catalog, valid_names, targets, objective)
        logger.info(f"[agent] plan: {plan}")

        # ── EXECUTE ───────────────────────────────────────────
        tool_call_log: list[dict] = []
        reg_args = {"scan_id": scan_id, "targets": targets}
        reg_result = self._execute_tool_call("register_scan", reg_args)
        tool_call_log.append({"tool": "register_scan", "args": reg_args, "result": reg_result})

        for item in plan:
            fn_name = item["name"]
            params = item.get("params", {})
            # tool ชุดเดียวกันรันกับทุก target ที่ user ล็อกไว้ — ไม่ใช่แค่ targets[0]
            for target in targets:
                # บังคับ scan_id + target เสมอ — AI กำหนดไม่ได้ ; params มาจาก AI แต่ validate ที่ bridge
                fn_args = {"scan_id": scan_id, "target": target, "params": params}
                try:
                    result = self._execute_tool_call(fn_name, fn_args)
                except Exception as e:
                    # tool ตัวนี้พังต้องไม่ทิ้งผลของ tool ที่รันไปแล้ว
                    logger.exception(f"[agent] tool {fn_name} on {target} failed")
                    result = {"error": True, "message": str(e)}
                tool_call_log.append({
                    "tool": fn_name,
                    "args": fn_args,
                    "params": params,
                    # applied_flags มาจาก bridge หลัง validate (อาจตัด param ที่ผิดออก)
                    "applied_flags": result.get("flags", "") if isinstance(result, dict) else "",
                    "result": result,
                })

        # ── SUMMARY ───────────────────────────────────────────
        # summary พังได้ (timeout, context, provider error) แต่ผล tool ต้องไม่หาย
        # backend จะ persist ก็ต่อเมื่อ run_scan คืนค่าได้ — ถ้าโยน exception ที่นี่
        # job จะเป็น error และ raw output ที่รันไปแล้วไม่ถูกเขียนลง DB
        scan_results = [tc for tc in tool_call_log if tc["tool"] != "register_scan"]
        try:
            final_message, sum_usage = self._summarize(
                client, model_name, targets, objective, scan_results
            )
            logger.info("[agent] scan completed — summary generated")
        except Exception as e:
            logger.exception("[agent] summary failed; returning tool results anyway")
            final_message = (
                "เครื่องมือสแกนทำงานเสร็จแล้ว แต่สร้างสรุปจาก AI ไม่ได้ "
                f"({type(e).__name__}). ดู raw output ของแต่ละ tool ได้ตามปกติ"
            )
            sum_usage = {}

        usage = _merge_usage(plan_usage, sum_usage)

        return {
            "status": "completed",
            "final_message": final_message,
            "tool_calls": tool_call_log,
            "planned_tools": [t["name"] for t in plan],
            "provider": cfg["provider"],
            "provider_label": cfg["label"],
            "model": model_name,
            "usage": usage,
        }

    @staticmethod
    def _build_catalog(schemas: list[dict], valid_names: set[str]) -> str:
        """ประกอบ catalog: ชื่อ tool + คำอธิบาย + parameter ที่รองรับ"""
        lines = []
        for t in schemas:
            name = t["name"]
            if name not in valid_names:
                continue
            lines.append(f"- {name}: {t['description']}")
            for p in get_tool_params(name):
                bits = [f"    * {p['name']} ({p['type']}): {p.get('description', '')}"]
                if p.get("choices"):
                    bits.append(f" choices={p['choices']}")
                lines.append("".join(bits))
        return "\n".join(lines)


# backward-compat alias — ชื่อเดิมที่ import ใน main.py เดิม
OllamaAgent = AIAgent


def _merge_usage(*usages: dict) -> dict:
    """รวม token usage หลาย call เข้าด้วยกัน — key ที่เป็น None จะถูกข้าม"""
    keys = ("prompt_tokens", "completion_tokens", "total_tokens")
    merged: dict = {}
    for u in usages:
        if not u:
            continue
        for k in keys:
            v = u.get(k)
            if isinstance(v, int):
                merged[k] = merged.get(k, 0) + v
    return merged
