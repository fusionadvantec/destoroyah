# PentestAI MCP Server (Python)

MCP server จริง ใช้ `mcp` library ของ Anthropic — ทำงานได้ 2 โหมด โดยใช้ **core เดียวกัน**:

```
┌──────────────────┐         ┌──────────────────┐
│  Claude Desktop   │         │  Ollama Agent     │
│  (stdio MCP)       │         │  (HTTP + loop)    │
└─────────┬──────────┘         └─────────┬─────────┘
          │                              │
          │      mcp_server.py           │   http_bridge.py
          │      (stdio transport)       │   (FastAPI, port 8088)
          │                              │
          └──────────────┬───────────────┘
                          ▼
              guardrail.py + kali_executor.py   ← core logic ใช้ร่วมกัน
                          │
                          ▼
                   Kali container (docker exec)
```

## ไฟล์สำคัญ

| ไฟล์ | หน้าที่ |
|---|---|
| `guardrail.py` | **Security core** — target ต้องมาจาก user allowlist เท่านั้น AI เปลี่ยนเองไม่ได้ |
| `kali_executor.py` | รัน tool จริงใน Kali ผ่าน docker exec + parse output |
| `mcp_server.py` | MCP server มาตรฐาน (stdio) — ใช้กับ **Claude Desktop** |
| `http_bridge.py` | HTTP endpoint เดียวกัน — ใช้กับ **Ollama** ที่ไม่รองรับ stdio MCP |
| `ollama_agent.py` | Agentic loop — ให้ Ollama ตัดสินใจเรียก tool เอง |
| `main.py` | FastAPI entrypoint รวม bridge + agent trigger |

## Guardrail ทำงานยังไง

```python
# 1. User สร้าง scan ใน frontend → ส่ง target มา
register_scan(scan_id="abc123", targets=["scanme.nmap.org"])

# 2. AI (ไม่ว่า Claude หรือ Ollama) เรียก tool
nmap(scan_id="abc123", target="scanme.nmap.org")  # ✅ ผ่าน — อยู่ใน allowlist

nmap(scan_id="abc123", target="google.com")        # ❌ บล็อก — ไม่อยู่ใน allowlist
```

AI **เลือก tool และลำดับได้เอง** (เช่น จะรัน nmap ก่อนแล้วค่อย nikto หรือจะข้าม sqlmap ไปเลย) แต่ **target ถูกล็อกตายตัว** ตั้งแต่ user สร้าง scan — ป้องกัน AI หลงไป scan เป้าหมายอื่นที่ไม่ได้รับอนุญาต

## ใช้กับ Claude Desktop

1. แก้ `claude_desktop_config.example.json` ใส่ path จริง
2. copy ไปรวมกับ `claude_desktop_config.json` ของคุณ
3. restart Claude Desktop
4. คุยกับ Claude ปกติ: *"register scan สำหรับ scanme.nmap.org แล้วช่วยหาช่องโหว่ให้หน่อย"*
5. Claude จะเรียก `register_scan` แล้วเลือก tools เอง

## ใช้กับ Ollama (ผ่าน docker compose)

รันรวมกับ stack หลักอยู่แล้ว — backend เรียก:

```bash
POST /api/agentic/scan
{
  "projectName": "My Scan",
  "targets": ["scanme.nmap.org"],
  "objective": "หา critical vulnerabilities ทั้งหมด"
}
```

Backend จะเรียก `mcp-python` service → Ollama ตัดสินใจเรียก tool เอง → ผลออกมาเป็น findings เหมือน scan แบบปกติ

## ทดสอบ standalone (ไม่ผ่าน Docker)

```bash
cd mcp-server-python
pip install -r requirements.txt
pip install fastapi uvicorn openai

# โหมด HTTP (สำหรับ Ollama)
cd src && uvicorn main:app --port 8088 --reload

# โหมด stdio (สำหรับ Claude Desktop) — รันตรงๆ ไม่ผ่าน uvicorn
cd src && python mcp_server.py
```

## ย้ายจาก Ollama → Claude ในอนาคต

ไม่ต้องแก้ `guardrail.py` หรือ `kali_executor.py` เลย — สองไฟล์นี้เป็น core ที่ใช้ร่วมกัน
แค่เปลี่ยนจากเรียก `ollama_agent.py` (HTTP loop) ไปใช้ `mcp_server.py` (stdio) ผ่าน Claude Desktop หรือ Claude Agent SDK โดยตรง
