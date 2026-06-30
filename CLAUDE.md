# PentestAI — Project Context for Claude Code

## ภาพรวมโปรเจกต์

PentestAI เป็น web app ที่ใช้ Local AI (Ollama) สั่งงาน pentest tools จริงใน Kali Linux container
รองรับ 2 โหมดสแกน: **Classic** (user เลือก tools เอง) และ **Agentic** (AI เลือก tools เอง ผ่าน MCP)

```
Browser → Frontend (Next.js :3000)
              ↓
         Backend (Express :4000) ←→ WebSocket realtime
              ↓
         mcp-server-python (FastAPI :8088)
              ↓                    ↓
         Kali container      Ollama (:11434, host-mounted)
         (docker exec)       qwen2.5:3b
              ↓
         PostgreSQL (scan_outputs, scans, reports)
```

---

## สถานะปัจจุบัน (สำคัญมาก — อ่านก่อนแก้โค้ด)

1. **มี MCP server แค่ตัวเดียว** — `mcp-server-python` (ใช้ `mcp` library จริง, รองรับทั้ง stdio สำหรับ Claude Desktop และ HTTP สำหรับ Ollama) Node.js `mcp-server` เดิมถูกลบออกไปแล้ว ห้ามสร้างใหม่
2. **ไม่มี severity/CVSS logic แล้ว** — ตัดออกทั้งหมดตามคำขอ ระบบเก็บแค่ raw output จาก tool ลง `scan_outputs` table ไม่มี `findings` table อีกต่อไป
3. **Guardrail สำคัญมาก** — AI (ไม่ว่า Ollama หรือ Claude) เลือก tool ได้เอง แต่ **target ต้องมาจาก user เท่านั้น** ผ่าน `register_scan` ก่อนเสมอ ห้ามแก้ guardrail.py ให้ AI กำหนด target เองได้
4. **รันบน Docker Desktop + Windows** — ใช้ Ollama ที่ติดตั้งบน Windows host โดยตรง (ไม่ใช่ container) เพื่อเลี่ยงปัญหา TLS certificate ของ corporate network mount `.ollama` model folder เข้า container แทน pull ใหม่

---

## Known Issues ที่แก้ไปแล้ว (อย่าทำซ้ำ)

| ปัญหา | สาเหตุ | วิธีแก้ที่ใช้ |
|---|---|---|
| `docker exec` ได้ output ว่างเปล่า | `demux=False` อ่าน multiplexed stream ผิด | ใช้ `demux=True` แยก stdout/stderr อัตโนมัติ |
| `invalid target format` | shell regex (`grep -E`) ใน `run_tool.sh` parse ผิดบน Kali bash | validate ด้วย Python inline แทน regex shell |
| Ollama ไม่เรียก tool ต่อจาก `register_scan` | system prompt ไม่ชัดเจนพอ + บาง model (เช่น qwen3.6) function calling ไม่เสถียร | ใช้ `qwen2.5:3b` แทน + เขียน system prompt เป็นภาษาอังกฤษ บังคับ step-by-step |
| `UND_ERR_HEADERS_TIMEOUT` ตอน poll agent status | Node.js fetch default timeout สั้นเกินไปสำหรับ nikto/sqlmap ที่ใช้เวลานาน | wrap fetch ด้วย `AbortController` กำหนด timeout เอง + ถ้า poll timeout ให้ retry ไม่ throw |
| npm install fail ด้วย `UNABLE_TO_GET_ISSUER_CERT_LOCALLY` | Docker Desktop Windows มี corporate SSL inspection | เขียน `.npmrc` ที่มี `strict-ssl=false` ใน Dockerfile ก่อน `npm install` |
| Postgres `password authentication failed` | volume เก่าจำ password เดิมหลังเปลี่ยน `.env` | ต้อง `docker compose down -v` แล้ว `up` ใหม่ทุกครั้งที่เปลี่ยน DB_PASSWORD |
| `relation "scan_outputs" does not exist` | schema เปลี่ยนแต่ volume เก่ายังอยู่ | เหมือนข้างบน — `down -v` ก่อนเสมอเมื่อแก้ `postgres/init.sql` |

---

## Conventions

- ภาษาไทยใช้ใน comment และ UI text ที่ user-facing, ภาษาอังกฤษใช้ใน technical/system prompt (function calling ทำงานดีกว่าเมื่อ prompt เป็นอังกฤษ)
- ทุก endpoint ที่เรียก Kali ต้องผ่าน `guardrail.validate_target()` ก่อนเสมอ ไม่มีข้อยกเว้น
- ไม่ใช้ regex สำหรับ shell argument validation — ใช้ character whitelist (`set()` membership check) แทน เพราะ regex escaping มีปัญหาข้าม shell/Python/PowerShell บ่อย
- `docker exec` ต้องใช้ `demux=True` เสมอเวลาอ่าน stdout/stderr แยกกัน
- Fetch ระหว่าง services ที่อาจใช้เวลานาน (nmap, nikto, sqlmap) ต้อง wrap ด้วย timeout ที่ปรับได้ ห้ามใช้ default fetch timeout

---

## คำสั่งที่ใช้บ่อยตอน dev

```bash
# รันทั้ง stack
docker compose up --build

# รีเซ็ต DB หลังแก้ schema
docker compose down -v && docker compose up --build

# แก้ python ใน mcp-python แล้วทดสอบเร็วโดยไม่ build ใหม่
docker cp mcp-server-python/src/kali_executor.py pentestai-mcp-python:/app/src/kali_executor.py
docker compose restart mcp-python

# ดู AI ส่ง command อะไรไป Kali บ้าง (realtime)
docker exec -it pentestai-kali bash
watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"

# ดู log การตัดสินใจของ Ollama agent
docker logs -f pentestai-mcp-python

# ทดสอบ MCP endpoints ตรงๆ ไม่ผ่าน UI
curl -X POST http://localhost:8088/register_scan -H "Content-Type: application/json" \
  -d '{"scan_id":"test-1","targets":["scanme.nmap.org"]}'
curl -X POST http://localhost:8088/call_tool -H "Content-Type: application/json" \
  -d '{"tool":"nmap","scan_id":"test-1","target":"scanme.nmap.org"}'
```

---

## โครงสร้างโปรเจกต์

```
pentestai-ollama/
├── CLAUDE.md                    ← ไฟล์นี้
├── README.md                    ← setup guide สำหรับคนทั่วไป
├── docker-compose.yml
├── docker-compose.gpu.yml       ← optional override ถ้ามี nvidia-container-toolkit
├── .env.example
│
├── frontend/                    Next.js 14 — ดู .claude/skills/frontend/
├── backend/                     Express + Socket.IO — ดู .claude/skills/backend/
├── mcp-server-python/           MCP server (stdio + HTTP) — ดู .claude/skills/mcp-server/
├── kali-tools/                  Kali Dockerfile + run_tool.sh — ดู .claude/skills/kali/
├── postgres/                    init.sql — ดู .claude/skills/postgres/
│
└── .claude/skills/              SKILL.md แยกตาม component (อ่านก่อนแก้ไฟล์ใน folder นั้น)
    ├── frontend/SKILL.md
    ├── backend/SKILL.md
    ├── mcp-server/SKILL.md
    ├── kali/SKILL.md
    ├── ollama/SKILL.md
    └── postgres/SKILL.md
```
