# PentestAI 🛡️

AI-powered pentest platform — Local AI (Ollama) สั่งงาน pentest tools จริงใน Kali Linux ผ่าน MCP

> 📋 กำลังพัฒนาต่อด้วย Claude Code? อ่าน `CLAUDE.md` และ `.claude/skills/*/SKILL.md` ก่อนแก้โค้ด — มี known issues และ debugging notes ที่สำคัญมาก

---

## Architecture

```
Browser → Frontend (Next.js :3000)
              ↓
         Backend (Express :4000) ←→ WebSocket realtime
              ↓
         mcp-server-python (FastAPI :8088)   ← MCP server ตัวเดียว
              ↓                    ↓
         Kali container      Ollama (Windows host, mounted)
         (docker exec)       qwen2.5:3b
              ↓
         PostgreSQL (scans, scan_outputs, reports)
```

2 โหมดสแกน:
- **Classic** — user เลือก tools เอง (Quick / Full / Web App)
- **Agentic** — Ollama AI เลือก tools เอง โดย target ถูกล็อกด้วย guardrail (AI เปลี่ยน target เองไม่ได้)

---

## Requirements

- Docker Desktop (Windows/Mac/Linux)
- **Ollama ติดตั้งบน host โดยตรง** (ไม่ใช่ใน container) — ดูเหตุผลด้านล่าง
- RAM 8GB+ (model `qwen2.5:3b` ใช้ ~3GB)

### ทำไม Ollama ต้องติดตั้งบน host แยกจาก Docker?

Docker Desktop บน Windows (โดยเฉพาะ corporate network ที่มี antivirus/proxy) มักมี TLS certificate inspection ทำให้ `ollama pull` จาก**ภายใน container** ล้มเหลวด้วย:
```
x509: certificate signed by unknown authority
```
วิธีแก้คือติดตั้ง Ollama บน Windows ตรงๆ (จัดการ cert เองได้ปกติ) แล้ว mount model folder เข้า container แทนการ pull ใหม่

---

## ติดตั้ง

### 1. ติดตั้ง Ollama บน host

ดาวน์โหลดจาก [ollama.com/download](https://ollama.com/download) แล้ว pull model:

```powershell
ollama pull qwen2.5:3b
```

> ⚠️ อย่าใช้ model ใหญ่กว่านี้ถ้า RAM ไม่ถึง 16GB — ทดสอบแล้วว่า `qwen3.6` (23GB) function calling ไม่เสถียรบน 8GB RAM (หยุดทำงานกลางคัน)

### 2. ตั้งค่า environment

```bash
cp .env.example .env
```

แก้ `docker-compose.yml` ส่วน `ollama.volumes` ให้ตรงกับ path บนเครื่องคุณ:
```yaml
ollama:
  volumes:
    - C:/Users/{your-username}/.ollama:/root/.ollama
```

### 3. รัน

```bash
docker compose up --build
```

ครั้งแรกใช้เวลา ~10-15 นาที (build Kali image)

เปิด **http://localhost:3000**
Login: `admin@pentestai.local` / `admin1234`

---

## คำสั่งที่ใช้บ่อย

```bash
# รัน
docker compose up -d

# รีเซ็ต DB (ต้องทำทุกครั้งที่แก้ postgres/init.sql หรือเปลี่ยน DB_PASSWORD)
docker compose down -v && docker compose up --build

# ดู log
docker compose logs -f backend
docker compose logs -f mcp-python

# ดูว่า AI สั่ง Kali อะไรบ้าง realtime
docker exec -it pentestai-kali bash
watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"

# ทดสอบ MCP server ตรงๆ ไม่ผ่าน UI
curl -X POST http://localhost:8088/register_scan -H "Content-Type: application/json" \
  -d '{"scan_id":"test-1","targets":["scanme.nmap.org"]}'
curl -X POST http://localhost:8088/call_tool -H "Content-Type: application/json" \
  -d '{"tool":"nmap","scan_id":"test-1","target":"scanme.nmap.org"}'
```

---

## Tools ที่มีใน Kali

| Tool | ใช้ทำอะไร | Target format |
|---|---|---|
| nmap | Port scan, service detection | hostname/IP (ไม่มี `http://`) |
| nikto | Web vulnerability scan | URL เต็ม |
| gobuster | Directory brute force | URL เต็ม |
| sqlmap | SQL injection test | URL เต็ม (มี parameter) |
| whatweb | Web fingerprinting | URL เต็ม |
| dnsrecon | DNS reconnaissance | domain ล้วน |

⏱️ nmap/nikto ใช้เวลาหลายนาที (3-15 นาทีต่อ tool) — ปกติ ไม่ใช่ bug

---

## Guardrail — ความปลอดภัย

AI (Ollama หรือ Claude) **เลือก tool ได้เอง** แต่ **target ต้องมาจาก user เท่านั้น**:

```
User สร้าง scan → register_scan(scan_id, targets) ล็อก allowlist
AI เรียก nmap(target="scanme.nmap.org")  → ✅ ผ่าน เพราะอยู่ใน allowlist
AI เรียก nmap(target="google.com")        → ❌ บล็อก ไม่อยู่ใน allowlist
```

ป้องกัน AI หลงไป scan เป้าหมายที่ไม่ได้รับอนุญาต

---

## MCP Server — ใช้กับ Claude Desktop ได้ด้วย

`mcp-server-python` รองรับทั้ง:
- **HTTP mode** (FastAPI :8088) — ที่ Ollama agent loop ใช้อยู่ตอนนี้
- **stdio mode** — สำหรับต่อกับ **Claude Desktop** โดยตรง

```bash
cd mcp-server-python
python mcp_server.py   # stdio mode
```

ดู `mcp-server-python/claude_desktop_config.example.json` สำหรับวิธีตั้งค่า

---

## ⚠️ Legal Warning

ใช้กับ target ที่ได้รับอนุญาตเท่านั้น การ scan โดยไม่ได้รับอนุญาตเป็นความผิดทางกฎหมาย

ทดสอบได้กับ: `scanme.nmap.org` (official nmap test target), เครื่องตัวเองใน lab, HackTheBox/TryHackMe machines

---

## Troubleshooting

| อาการ | สาเหตุที่เป็นไปได้ | วิธีแก้ |
|---|---|---|
| `password authentication failed` | volume เก่าจำ password เดิม | `docker compose down -v` แล้ว up ใหม่ |
| `relation "scan_outputs" does not exist` | schema เก่ายังอยู่ใน volume | เหมือนข้างบน |
| `invalid target format` ใน stderr | shell regex parse ผิด (แก้แล้วใน version ปัจจุบัน) | เช็คว่าไฟล์ `run_tool.sh` และ `kali_executor.py` เป็น version ล่าสุด |
| Ollama หยุดเรียก tool หลัง `register_scan` | model function calling ไม่เสถียร | เปลี่ยนเป็น `qwen2.5:3b`, อย่าใช้ model ใหญ่กว่าบน RAM น้อย |
| `UND_ERR_HEADERS_TIMEOUT` | fetch default timeout สั้นเกินสำหรับ tool ที่ใช้เวลานาน | เช็คว่า `agentic.js`/`scans.js` ใช้ `fetchWithTimeout` แล้ว |
| `tls: certificate signed by unknown authority` | Docker container พยายาม pull/fetch ผ่าน corporate proxy | อย่า pull จากใน container — pull บน host แล้ว mount เข้าแทน |
| Kali ไม่เห็น process ตอน scan | ดู Kali ขณะที่ nmap ยังไม่ทันเริ่ม หรือ scan จบไปแล้ว | nmap ใช้เวลานาน ลอง `watch` ทันทีหลังกด scan |

ดู `.claude/skills/*/SKILL.md` สำหรับรายละเอียดเชิงลึกของแต่ละ component
