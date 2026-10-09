# src/http_bridge.py
"""
HTTP Bridge — expose tool เดียวกันกับ mcp_server.py แต่ผ่าน HTTP
เหตุผล: Ollama ไม่รองรับ stdio MCP transport โดยตรง (ต่างจาก Claude Desktop)
        จึงทำ HTTP endpoint ที่ logic เดียวกัน ใช้ guardrail เดียวกัน

นี่ไม่ใช่ MCP protocol จริง — เป็นแค่ HTTP เข้าถึง tool registry เดียวกัน
เพื่อให้ Ollama agent loop (ollama_agent.py) เรียกได้
ในอนาคตถ้าอยากเปลี่ยนเป็น Claude ก็แค่เปลี่ยนมาใช้ mcp_server.py ผ่าน stdio แทน

หมายเหตุ: การบันทึกผลลัพธ์ลง PostgreSQL เป็นหน้าที่ของ backend (Node.js) ไม่ใช่ที่นี่
          MCP server เก็บแค่ command history แบบ in-memory ไว้ให้หน้า Monitor ดึงไปแสดง
"""
import time
import uuid
import logging
from collections import deque

from fastapi import FastAPI, HTTPException
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel

from guardrail import guardrail
from kali_executor import KaliExecutor, KaliExecutionError, ALLOWED_TOOLS
from mcp_server import TOOL_DEFINITIONS
from tool_params import all_tool_params, build_flags

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("http-bridge")

app = FastAPI(title="PentestAI MCP HTTP Bridge")
executor = KaliExecutor()

# ─── Command Monitor ─────────────────────────────────────────
# เก็บทุก command ที่ถูกสั่งไปยัง Kali (ทั้ง classic pipeline และ agentic)
# แบบ in-memory ให้หน้า Monitor ดึงไปแสดง — ไม่ persist ข้าม restart
# ครอบคลุมทั้ง 2 โหมดเพราะ tool ทุกตัววิ่งผ่าน /call_tool ที่เดียว
_MONITOR_MAX = 200
_monitor_log: deque = deque(maxlen=_MONITOR_MAX)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _record_command(entry: dict) -> None:
    """เพิ่ม 1 entry ลง monitor log (newest จะถูกดึงก่อนตอน GET)"""
    _monitor_log.append(entry)


class RegisterScanRequest(BaseModel):
    scan_id: str
    targets: list[str]


class CallToolRequest(BaseModel):
    tool: str
    scan_id: str
    target: str
    flags: str = ""
    # structured parameters (ทั้ง Manual และ AI ส่งมาทางนี้) — validate + ประกอบเป็น flags ที่นี่
    params: dict | None = None


@app.get("/tools")
async def list_tools():
    """เทียบเท่ากับ MCP list_tools() — AI agent ดึง schema นี้ไปสร้าง prompt"""
    return {
        "tools": [
            {"name": t.name, "description": t.description, "inputSchema": t.inputSchema}
            for t in TOOL_DEFINITIONS
        ]
    }


@app.get("/tool_params")
async def tool_params():
    """คืน structured parameter spec ของทุก tool — ให้ frontend สร้าง UI และ AI เลือก param
    (single source of truth เดียวกับที่ /call_tool ใช้ validate)"""
    return {"tools": all_tool_params()}


@app.post("/register_scan")
async def register_scan(req: RegisterScanRequest):
    """ลงทะเบียน allowlist — เรียกจาก backend ตอน user สร้าง scan"""
    guardrail.register_scan(req.scan_id, req.targets)
    return {
        "status": "registered",
        "scan_id": req.scan_id,
        "allowed_targets": req.targets,
    }


@app.post("/call_tool")
async def call_tool(req: CallToolRequest):
    """เทียบเท่ากับ MCP call_tool() — ใช้ guardrail เดียวกับฝั่ง Claude Desktop"""
    if req.tool not in ALLOWED_TOOLS:
        raise HTTPException(400, f"Unknown tool: {req.tool}")

    # ── ประกอบ flags จาก structured params (ทั้ง Manual และ AI) ──
    # ถ้ามี params → validate + build ที่นี่ (single source of truth)
    # optional ที่ไม่ได้ส่ง → ถูกตัดทิ้ง ไม่มี flag เปล่า (กัน command พัง)
    # ถ้าไม่มี params → ใช้ req.flags แบบเดิม (backward compat)
    if req.params is not None:
        built_flags, applied, errors = build_flags(req.tool, req.params)
        if errors:
            logger.warning(f"param validation failed: tool={req.tool} errors={errors}")
            raise HTTPException(400, detail={"error": "INVALID_PARAMS", "errors": errors})
        effective_flags = built_flags
    else:
        effective_flags = req.flags

    # ★ GUARDRAIL CHECK — เหมือนกับฝั่ง MCP stdio เป๊ะ ★
    is_allowed, reason = guardrail.validate_target(req.scan_id, req.target)
    if not is_allowed:
        logger.warning(f"BLOCKED: tool={req.tool} target={req.target} reason={reason}")
        _record_command({
            "id": str(uuid.uuid4()),
            "ts": _now_ms(),
            "scanId": req.scan_id,
            "tool": req.tool,
            "target": req.target,
            "flags": effective_flags,
            "status": "error",
            "durationMs": 0,
            "outputLines": 0,
            "outputPreview": "",
            "error": reason,
        })
        raise HTTPException(403, detail={"error": "TARGET_NOT_ALLOWED", "reason": reason})

    started = _now_ms()
    try:
        # executor.run_tool เป็น blocking (docker exec) — ต้อง offload ไป threadpool
        # ไม่งั้นจะ block event loop ทั้งเส้น ทำให้ /agent/status และ /health ค้าง
        # (เป็นสาเหตุที่ scan ค้างสถานะ running และ container ขึ้น unhealthy)
        result = await run_in_threadpool(
            executor.run_tool,
            tool=req.tool, target=req.target, flags=effective_flags, scan_id=req.scan_id,
        )
        result["raw_output"] = result["raw_output"][:3000]

        raw = result.get("raw_output", "") or ""
        # exit ไม่เป็น 0 = tool ตาย/หมดเวลา — ยังคืน raw_output ให้ backend เก็บไว้
        # แต่ห้ามบันทึก monitor เป็น success ไม่งั้นสแกนที่ถูกตัดจะดูเหมือนจบสมบูรณ์
        exit_code = result.get("exit_code")
        failed = isinstance(exit_code, int) and exit_code != 0
        _record_command({
            "id": str(uuid.uuid4()),
            "ts": _now_ms(),
            "scanId": req.scan_id,
            "tool": req.tool,
            "target": req.target,
            "flags": result.get("flags", req.flags),
            "status": "error" if failed else "success",
            "durationMs": _now_ms() - started,
            "outputLines": raw.count("\n") + 1 if raw else 0,
            "outputPreview": raw[:500],
            "error": f"tool exit {exit_code}" if failed else None,
        })
        return result
    except KaliExecutionError as e:
        _record_command({
            "id": str(uuid.uuid4()),
            "ts": _now_ms(),
            "scanId": req.scan_id,
            "tool": req.tool,
            "target": req.target,
            "flags": effective_flags,
            "status": "error",
            "durationMs": _now_ms() - started,
            "outputLines": 0,
            "outputPreview": "",
            "error": str(e),
        })
        raise HTTPException(500, detail=str(e))


@app.get("/monitor")
async def get_monitor(limit: int = 100):
    """คืน command history แบบ newest-first ให้หน้า Monitor ดึงไปแสดง"""
    limit = max(1, min(limit, _MONITOR_MAX))
    commands = list(_monitor_log)[-limit:][::-1]
    return {"commands": commands}


@app.delete("/monitor")
async def clear_monitor():
    """ล้าง command history"""
    _monitor_log.clear()
    return {"cleared": True}


@app.get("/health")
async def health():
    return {"ok": True}
