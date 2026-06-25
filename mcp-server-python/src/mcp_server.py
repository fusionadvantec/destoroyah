# src/mcp_server.py
"""
MCP Server จริง — ใช้ official `mcp` library จาก Anthropic
รันผ่าน stdio transport → ใช้กับ Claude Desktop ได้โดยตรง

วิธีต่อกับ Claude Desktop:
  เพิ่มใน claude_desktop_config.json:
  {
    "mcpServers": {
      "pentestai": {
        "command": "python",
        "args": ["/path/to/mcp_server.py"]
      }
    }
  }

Guardrail: AI เลือก tool เองได้ แต่ target ต้องมาจาก allowlist ที่ user register ไว้ก่อน
"""
import asyncio
import json
import logging
import sys

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from guardrail import guardrail
from kali_executor import KaliExecutor, KaliExecutionError, ALLOWED_TOOLS

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger("pentestai-mcp")

app = Server("pentestai")
executor = KaliExecutor()

# ─── Tool definitions — สิ่งที่ AI เห็นและเลือกเรียกได้ ──────

TOOL_DEFINITIONS = [
    Tool(
        name="register_scan",
        description=(
            "ลงทะเบียน scan session ใหม่พร้อม target ที่ user อนุญาตให้ scan "
            "ต้องเรียกตัวนี้ก่อนเสมอ ก่อนจะเรียก tool อื่นๆ ทั้งหมด"
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string", "description": "ID เฉพาะของ scan session นี้"},
                "targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "รายการ target ที่ user อนุญาต (IP, domain, URL, CIDR)",
                },
            },
            "required": ["scan_id", "targets"],
        },
    ),
    Tool(
        name="nmap",
        description="Port scanner — หา open ports, services, versions, OS detection",
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string", "description": "scan_id ที่ register ไว้แล้ว"},
                "target": {"type": "string", "description": "ต้องตรงกับ target ที่ register ไว้เท่านั้น"},
                "flags": {"type": "string", "description": "nmap flags เช่น '-sV --open -T3' (optional)"},
            },
            "required": ["scan_id", "target"],
        },
    ),
    Tool(
        name="nikto",
        description="Web server vulnerability scanner — หา misconfig, outdated software",
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string"},
                "target": {"type": "string", "description": "URL เช่น http://example.com"},
            },
            "required": ["scan_id", "target"],
        },
    ),
    Tool(
        name="gobuster",
        description="Directory/file brute force — หา hidden paths บน web server",
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string"},
                "target": {"type": "string", "description": "URL ของ web server"},
            },
            "required": ["scan_id", "target"],
        },
    ),
    Tool(
        name="sqlmap",
        description="SQL injection scanner — ทดสอบช่องโหว่ SQLi บน web parameter",
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string"},
                "target": {"type": "string", "description": "URL ที่มี parameter ต้องการทดสอบ"},
            },
            "required": ["scan_id", "target"],
        },
    ),
    Tool(
        name="whatweb",
        description="Web fingerprinting — ระบุ CMS, framework, web server software",
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["scan_id", "target"],
        },
    ),
    Tool(
        name="dnsrecon",
        description="DNS reconnaissance — enumerate subdomains, DNS records, zone transfer test",
        inputSchema={
            "type": "object",
            "properties": {
                "scan_id": {"type": "string"},
                "target": {"type": "string", "description": "domain name เช่น example.com"},
            },
            "required": ["scan_id", "target"],
        },
    ),
]


@app.list_tools()
async def list_tools() -> list[Tool]:
    return TOOL_DEFINITIONS


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    logger.info(f"call_tool: {name} | args: {arguments}")

    # ── register_scan: ไม่ต้องผ่าน guardrail เพราะเป็นตัวสร้าง allowlist เอง ──
    if name == "register_scan":
        scan_id = arguments.get("scan_id")
        targets = arguments.get("targets", [])
        if not scan_id or not targets:
            return [TextContent(type="text", text=json.dumps({"error": "scan_id และ targets ต้องระบุ"}))]

        guardrail.register_scan(scan_id, targets)
        result = {
            "status": "registered",
            "scan_id": scan_id,
            "allowed_targets": targets,
            "message": f"Scan session พร้อมแล้ว ตอนนี้สามารถเรียก tools ได้เฉพาะ target: {', '.join(targets)}",
        }
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]

    # ── ทุก tool อื่นต้องผ่าน guardrail ──────────────────────
    if name not in ALLOWED_TOOLS:
        return [TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}))]

    scan_id = arguments.get("scan_id", "")
    target = arguments.get("target", "")
    flags = arguments.get("flags", "")

    # ★ GUARDRAIL CHECK — จุดสำคัญที่สุด ★
    is_allowed, reason = guardrail.validate_target(scan_id, target)
    if not is_allowed:
        logger.warning(f"BLOCKED: tool={name} target={target} reason={reason}")
        return [TextContent(
            type="text",
            text=json.dumps({
                "error": "TARGET_NOT_ALLOWED",
                "reason": reason,
                "message": "AI ไม่สามารถ scan target นี้ได้ เพราะไม่อยู่ใน allowlist ที่ user อนุญาตไว้",
            }, ensure_ascii=False),
        )]

    # ── ผ่าน guardrail แล้ว → รันจริงใน Kali ────────────────
    try:
        result = executor.run_tool(tool=name, target=target, flags=flags, scan_id=scan_id)
        # ตัด raw_output ให้สั้นลงก่อนส่งกลับ AI (ประหยัด token)
        result["raw_output"] = result["raw_output"][:3000]
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]
    except KaliExecutionError as e:
        logger.error(f"Execution failed: {e}")
        return [TextContent(type="text", text=json.dumps({"error": str(e)}, ensure_ascii=False))]


async def main():
    logger.info("PentestAI MCP Server starting (stdio transport)...")
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
