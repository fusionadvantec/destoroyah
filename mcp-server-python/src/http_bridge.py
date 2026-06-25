# src/http_bridge.py
"""
HTTP Bridge — expose tool เดียวกันกับ mcp_server.py แต่ผ่าน HTTP
เหตุผล: Ollama ไม่รองรับ stdio MCP transport โดยตรง (ต่างจาก Claude Desktop)
        จึงทำ HTTP endpoint ที่ logic เดียวกัน ใช้ guardrail เดียวกัน

นี่ไม่ใช่ MCP protocol จริง — เป็นแค่ HTTP เข้าถึง tool registry เดียวกัน
เพื่อให้ Ollama agent loop (ollama_agent.py) เรียกได้
ในอนาคตถ้าอยากเปลี่ยนเป็น Claude ก็แค่เปลี่ยนมาใช้ mcp_server.py ผ่าน stdio แทน
"""
import json
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from guardrail import guardrail
from kali_executor import KaliExecutor, KaliExecutionError, ALLOWED_TOOLS
from mcp_server import TOOL_DEFINITIONS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("http-bridge")

app = FastAPI(title="PentestAI MCP HTTP Bridge")
executor = KaliExecutor()


class RegisterScanRequest(BaseModel):
    scan_id: str
    targets: list[str]


class CallToolRequest(BaseModel):
    tool: str
    scan_id: str
    target: str
    flags: str = ""


@app.get("/tools")
async def list_tools():
    """เทียบเท่ากับ MCP list_tools() — Ollama agent ดึง schema นี้ไปสร้าง prompt"""
    return {
        "tools": [
            {"name": t.name, "description": t.description, "inputSchema": t.inputSchema}
            for t in TOOL_DEFINITIONS
        ]
    }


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

    # ★ GUARDRAIL CHECK — เหมือนกับฝั่ง MCP stdio เป๊ะ ★
    is_allowed, reason = guardrail.validate_target(req.scan_id, req.target)
    if not is_allowed:
        logger.warning(f"BLOCKED: tool={req.tool} target={req.target} reason={reason}")
        raise HTTPException(403, detail={"error": "TARGET_NOT_ALLOWED", "reason": reason})

    try:
        result = executor.run_tool(
            tool=req.tool, target=req.target, flags=req.flags, scan_id=req.scan_id
        )
        result["raw_output"] = result["raw_output"][:3000]
        return result
    except KaliExecutionError as e:
        raise HTTPException(500, detail=str(e))


@app.get("/health")
async def health():
    return {"ok": True}
