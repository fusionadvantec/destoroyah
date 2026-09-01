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

## Tech Stack

| Layer | Tech | หน้าที่ |
|---|---|---|
| Frontend | Next.js 14 (App Router), Tailwind, Socket.IO client | UI สร้าง scan, ดูผล, หน้า Monitor |
| Backend | Express + Socket.IO + `pg` + Redis client | เจ้าของ DB ทั้งหมด, orchestrate scan pipeline, ส่ง realtime |
| MCP Server | Python / FastAPI + official `mcp` lib + Docker SDK | รัน tool ใน Kali, guardrail, Ollama agent loop |
| AI | Ollama `qwen2.5:3b` (OpenAI-compatible API) | เลือก tool เองในโหมด agentic |
| Kali | Kali Linux container + `run_tool.sh` | รัน pentest tools จริง |
| Data | PostgreSQL (scans / scan_outputs / reports) | เก็บ raw output ดิบ (ไม่มี severity/CVSS) |
| Bus | Redis pub/sub | ส่ง event realtime จาก pipeline → Socket.IO |

> ไม่มีระบบ auth — แอปรันแบบ local เครื่องเดียวผ่าน Docker Desktop (ดู `CLAUDE.md` ข้อ 5)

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
### 1.2 ติดตั้ง localAI
1. สร้างโฟลเดอร์เก็บโมเดล

mkdir C:\localai\models
cd C:\localai
2. ดาวน์โหลด Gemma 3 1B (GGUF, Q4_K_M)
curl.exe -L -o C:\localai\models\gemma-3-1b-it-Q4_K_M.gguf "https://huggingface.co/<repo>/resolve/main/gemma-3-1b-it-Q4_K_M.gguf"

3.สร้างไฟล์ config คู่กับโมเดล
สร้างไฟล์ C:\localai\models\gemma-3-1b.yaml

name: gemma-3-1b
backend: llama-cpp
parameters:
  model: gemma-3-1b-it-Q4_K_M.gguf
context_size: 4096
f16: true

### 1.3 เลือก AI Provider (Ollama / LocalAI / Claude)

แอปรองรับ AI provider 3 ตัว เลือกได้ที่หน้า **Settings** (ค่าที่เลือกถูกใช้กับ Agentic Scan):

- **Ollama** — รันบน Windows host (qwen2.5:3b เสถียรสุดสำหรับ function calling)
- **LocalAI** — container `pentestai-localai` (OpenAI-compatible, เช่น gemma-3-1b)
- **Claude** — Anthropic API ผ่าน OpenAI-compatible endpoint (ต้องตั้ง `ANTHROPIC_API_KEY` ใน `.env`)

ทั้ง 3 provider คุยแบบ OpenAI-compatible จึงใช้ client ตัวเดียวกัน — ดู `mcp-server-python/src/providers.py`
ขณะรัน Agentic Scan หน้า scan จะแสดง **provider / model / token usage** (prompt, completion, total)
ถ้า provider ไม่คืน token usage จะแสดง `Token Usage: Not available` โดยไม่ทำให้ scan พัง

### 2. ตั้งค่า environment

```bash
cp .env.example .env
```

ตั้งค่า AI provider ใน `.env` (มีค่า default ให้แล้ว):

```bash
AI_PROVIDER=ollama            # provider เริ่มต้น (ollama | localai | claude)
OLLAMA_MODEL=qwen2.5:3b
LOCALAI_MODEL=gemma-3-1b
ANTHROPIC_API_KEY=            # ใส่ key เพื่อเปิดใช้ Claude
CLAUDE_MODEL=claude-sonnet-5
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

เปิด **http://localhost:3000** ได้เลย — ไม่มีหน้า login (รันแบบ local เครื่องเดียว จึงไม่มีระบบ auth)

> schema มีการเพิ่ม column (ai provider/token) + table `app_settings` — backend รัน migration
> แบบ idempotent (`ADD COLUMN IF NOT EXISTS`) ให้อัตโนมัติตอน start จึง**ไม่ต้อง** `down -v`
> สำหรับ volume เดิม (ยกเว้นกรณีเปลี่ยน `DB_PASSWORD`)

### Command Parameters (Manual + AI Scan)

ทั้ง 6 tools (nmap, nikto, gobuster, sqlmap, whatweb, dnsrecon) รองรับ parameter แบบ structured:

- **Manual Scan** — เลือก/กรอก parameter ในหน้า New Scan (step 2) และเห็น **command preview** ก่อนเริ่ม
- **AI Scan** — AI เลือก parameter เองจากรายการที่รองรับ และหน้า scan แสดงว่าเป็น parameter ที่ AI เลือก

parameter ทั้งหมดนิยามไว้ที่เดียวใน `mcp-server-python/src/tool_params.py` (single source of truth)
โดย **optional ที่ไม่ได้กรอกจะถูกตัดทิ้ง** — command จะรันแบบ default ปกติ ไม่มี flag เปล่าที่ทำให้ error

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

## MCP กับ Ollama — ทำไมต้องเป็น REST API (จุดออกแบบสำคัญที่สุด)

### ปัญหา: Ollama พูด MCP protocol ไม่ได้

**MCP (Model Context Protocol)** ของ Anthropic ออกแบบมาให้ client อย่าง **Claude Desktop** คุยกับ tool server ผ่าน **stdio** (JSON-RPC บน stdin/stdout) หรือ SSE โดยมี handshake `initialize` / `list_tools` / `call_tool` ตาม spec

แต่ **Ollama ไม่รู้จัก MCP เลย** — Ollama พูดได้แค่ **HTTP REST แบบ OpenAI-compatible** (`POST /v1/chat/completions`) ซึ่งรองรับ **function calling**: เราส่ง `tools` schema เข้าไป มันจะตอบ `tool_calls` กลับมาว่า "อยากเรียก tool ไหน args อะไร" — แต่ **มันไม่ได้รัน tool ให้** เราต้องเป็นคนรันเองแล้วป้อนผลกลับเข้าไปให้มันอ่านต่อ

### วิธีแก้: core เดียว หุ้มด้วย 2 transport

`mcp-server-python` มี **โค้ด core ชุดเดียว** (`guardrail.py` + `kali_executor.py` + `TOOL_DEFINITIONS`) แล้วเปิดออก 2 ทาง:

```
                            ┌─ mcp_server.py  (stdio / JSON-RPC) ──→ Claude Desktop
core เดียวกัน ──────────────┤
guardrail + kali_executor   └─ http_bridge.py (FastAPI REST :8088) ─→ Ollama + Backend
```

> ตัว HTTP bridge **ไม่ได้ implement MCP protocol จริง** — มันแค่ expose tool registry เดียวกันผ่าน HTTP ธรรมดา เพื่อให้ Ollama agent loop และ backend เรียกได้ (ดู comment หัวไฟล์ `http_bridge.py`)

### REST API ที่ต้องสร้าง — 5 endpoint (`http_bridge.py` + `main.py`)

| Method + Path | เทียบเท่า MCP | ใครเรียก | ทำอะไร |
|---|---|---|---|
| `GET /tools` | `list_tools()` | Ollama agent | คืน tool schema → เอาไปแปลงเป็น OpenAI function format |
| `POST /register_scan` | — | Backend | ล็อก target allowlist เข้า guardrail (ก่อนเริ่ม scan) |
| `POST /call_tool` | `call_tool()` | Backend + agent | **guardrail check → `docker exec` เข้า Kali → คืน raw output** |
| `POST /agent/run` | — | Backend | สั่ง Ollama เริ่ม agentic loop (async, คืน `scan_id` ทันที) |
| `GET /agent/status/{scan_id}` | — | Backend | poll สถานะ job (`running` / `done` / `error`) |
| `GET`/`DELETE /monitor` | — | Backend (proxy) | command history in-memory ให้หน้า Monitor |

request body ของ 2 ตัวหลัก:

```jsonc
// POST /register_scan
{ "scan_id": "uuid", "targets": ["scanme.nmap.org"] }

// POST /call_tool
{ "tool": "nmap", "scan_id": "uuid", "target": "scanme.nmap.org", "flags": "-sV --open -T3" }
```

### Ollama "คุยกับ Kali และ backend" ได้ยังไง — agent loop (`ollama_agent.py`)

เพราะ Ollama รันไม่ได้ ตัว `OllamaAgent.run_scan()` จึงเป็น **ตัวกลาง** วนลูป (สูงสุด 8 รอบ):

1. `GET /tools` → แปลง schema เป็น OpenAI function format
2. ยิง `POST {OLLAMA_URL}/v1/chat/completions` พร้อม `tools=[...]` (ใช้ `openai` client ชี้ไปที่ Ollama, `api_key="ollama"`)
3. Ollama ตอบ `tool_calls` เช่น `nmap(target="scanme.nmap.org")`
4. agent เอา tool call นั้นไป **ยิง HTTP `POST /call_tool` กลับเข้า bridge ตัวเอง** → ผ่าน `guardrail.validate_target()` → `kali_executor` ใช้ Docker SDK `exec_run(..., demux=True)` รัน `run_tool.sh` ใน container `pentestai-kali`
5. เอา raw output ป้อนกลับเข้า `messages` เป็น `role: "tool"` → วนข้อ 2 ใหม่ จน Ollama ไม่เรียก tool อีก = จบ แล้วเก็บผลไว้ที่ `_agent_jobs[scan_id]`

ฝั่ง **backend** (`agentic.js`) เป็นคนเริ่มด้วย `POST /agent/run` แล้ว **poll** `GET /agent/status/{scan_id}` ทุก 3 วินาที (ผ่าน `fetchWithTimeout` กัน `UND_ERR_HEADERS_TIMEOUT`) เมื่อ `done` จึงดึง `tool_calls` ไปเขียนลง PostgreSQL — **การเขียน DB เป็นหน้าที่ของ backend เท่านั้น** MCP server stateless ต่อ DB

### ทำไม flow นี้ปลอดภัย (guardrail)

ไม่ว่าจะมาทาง stdio (Claude) หรือ REST (Ollama) ทุก path เรียก `guardrail.validate_target()` **ตัวเดียวกัน**:

- **AI เลือก tool ได้** แต่ **เปลี่ยน target ไม่ได้** — target ต้องอยู่ใน allowlist ที่ user register ผ่าน `register_scan()` เท่านั้น
- agent loop ยัง **force `scan_id` ทับทุก tool call** กัน AI ใส่ scan_id มั่ว
- `kali_executor` + `run_tool.sh` validate อักขระ target ด้วย **whitelist (ไม่ใช่ regex)** กัน shell injection

### ใช้กับ Claude Desktop (stdio mode)

core เดียวกันนี้ต่อกับ Claude Desktop ได้เลยผ่าน stdio:

```bash
cd mcp-server-python/src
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
