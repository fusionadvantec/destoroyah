# DESTOROYAH — Project Context for Claude Code

## OVERVIEW

DESTOROYAH is a web application that uses Local AI (Ollama) to execute real penetration testing tools inside a Kali Linux container.

The application supports two scanning modes:

- **Classic Mode** — Users manually select the security tools to run.
- **Agentic Mode** — The AI autonomously selects the appropriate tools through the MCP server.

```
Browser → Frontend (Next.js :3000)
              ↓
         Backend (Express :4000) ←→ WebSocket (Realtime)
              ↓
     MCP Server (Python/FastAPI :8088)
              ↓                    ↓
     Kali Container          Ollama (:11434, Host-mounted)
      (docker exec)             qwen2.5:3b
              ↓
     PostgreSQL (scans, scan_outputs, reports)
```

---

## Current Architecture (Read Before Modifying Any Code)

### 1. Only One MCP Server Exists

The project uses **only one MCP server**, located in `mcp-server-python`.

It uses the official `mcp` Python library and supports:

- stdio transport (Claude Desktop)
- HTTP transport (Ollama)

The previous Node.js MCP server has been permanently removed.

**Do not recreate or reintroduce the Node.js MCP server.**

#### One core, two transports

There is a **single tool core** — `guardrail.py` + `kali_executor.py` + `TOOL_DEFINITIONS` (defined in `mcp_server.py`) — wrapped by two transports. Never fork this core; both transports must share it so the guardrail is identical on every path.

```
                            +- mcp_server.py  (stdio / JSON-RPC) --> Claude Desktop
core (guardrail + executor) |
+ TOOL_DEFINITIONS          +- http_bridge.py (FastAPI REST :8088) -> Ollama + Backend
```

#### Why Ollama needs REST, not MCP (key design fact)

MCP is a JSON-RPC protocol (stdio/SSE) that only MCP-aware clients like Claude Desktop speak. **Ollama does not speak MCP.** It only speaks HTTP REST (OpenAI-compatible `POST /v1/chat/completions`) with function calling — and function calling only *names* a tool call; it never *runs* it.

Therefore `http_bridge.py` is **not a real MCP server** — it is a thin FastAPI wrapper that exposes the same tool registry over plain HTTP so Ollama and the backend can reach it. Do not try to make Ollama talk MCP, and do not claim the bridge implements the MCP protocol.

REST endpoints (`http_bridge.py` + `main.py`), all sharing the same guardrail + executor:

| Endpoint | MCP equivalent | Caller |
|---|---|---|
| `GET /tools` | `list_tools()` | Ollama agent |
| `POST /register_scan` | (setup) | Backend |
| `POST /call_tool` | `call_tool()` | Backend + agent |
| `POST /agent/run` | (agent trigger) | Backend |
| `GET /agent/status/{scan_id}` | (poll) | Backend |
| `GET`/`DELETE /monitor` | (observability) | Backend proxy |

#### The Ollama agent loop (`ollama_agent.py`)

Because Ollama cannot execute tools, `OllamaAgent.run_scan()` is the mediator loop (max 8 iterations): pull `/tools` -> call Ollama chat with the tool schemas -> Ollama returns `tool_calls` -> agent POSTs each call back to its own `/call_tool` (guardrail runs here, then `docker exec` into Kali) -> feed raw output back as a `role: "tool"` message -> repeat until Ollama stops calling tools.

- The loop **force-overwrites `scan_id` on every tool call** (`fn_args["scan_id"] = scan_id`) so the AI cannot spoof a different session. Keep this.
- The backend starts it via `POST /agent/run` and polls `GET /agent/status/{scan_id}`; only the backend writes results to PostgreSQL (see section 6).

---

### 2. No Severity or CVSS Logic

All severity scoring has been intentionally removed.

The system now stores only the **raw tool output** inside the `scan_outputs` table.

There is **no `findings` table** and no severity calculation.

Do not add severity, CVSS, or vulnerability scoring logic back into the project unless explicitly requested.

---

### 3. Critical Guardrail

The AI (whether Ollama or Claude) is allowed to decide **which tools** to execute.

However, the AI must **never decide the target**.

Targets must always come from the user and must first be registered through:

```
register_scan()
```

Every endpoint that interacts with Kali **must** validate the target using:

```
guardrail.validate_target()
```

Do **not** modify `guardrail.py` in any way that allows the AI to generate or alter scan targets.

---

### 4. Docker Desktop + Windows Environment

The project is designed to run on Docker Desktop under Windows.

Ollama runs directly on the Windows host instead of inside Docker to avoid TLS certificate issues caused by corporate SSL inspection.

The Docker containers mount the existing Windows `.ollama` model directory rather than downloading models again.

---

### 5. No Authentication (Local Single-PC Deployment)

The application is intended to run **locally on a single PC via Docker Desktop**, so there is **no authentication**.

- There is no `users` table, no login page, and no JWT/token logic.
- The previous vestigial token code (`localStorage.getItem("token")`, `Authorization` header, `/api/auth` routes, `auth.js`) has been **removed**. The backend never validated it.
- `frontend/src/lib/api.js` sends no auth header.

Do **not** reintroduce authentication unless the app is explicitly moved to a multi-user or network-exposed deployment. If auth is ever needed, prefer HTTP Basic Auth configured through `.env` over rebuilding JWT.

---

### 6. Database Persistence Is the Backend's Responsibility

All PostgreSQL writes happen in the **backend (Express)**, never in the MCP server.

- The MCP Python server is intentionally **stateless with respect to the database**. It only runs tools and returns raw output.
- The **backend** generates the `scan_id`, inserts into `scans`, calls the MCP `/register_scan` and `/call_tool` endpoints, and persists results into `scan_outputs`. See `backend/src/routes/scans.js` (classic) and `agentic.js` (agentic).
- Every successful DB write logs a `[db] ...` line to the backend console for observability. If tables are empty, check these logs first — and confirm `init.sql` actually ran (see the `docker compose down -v` note below).

Do **not** add database logic to the MCP server.

---

### 7. Command Monitor

The Monitor page shows every tool command sent to Kali (both Classic and Agentic modes).

- Command history is recorded **in-memory inside the MCP Python bridge** (`http_bridge.py`), because every tool call — including AI-issued ones — flows through `/call_tool`. This is the single source of truth.
- The bridge exposes `GET /monitor?limit=` and `DELETE /monitor`.
- The backend `/api/monitor` route **proxies to `mcp-python`** (`MCP_PYTHON_URL`). It must **not** point to the removed Node.js MCP server (`mcp-server:3001`).
- The frontend Monitor page **polls** `/api/monitor` every 2 seconds (the bridge does not push over WebSocket). History is in-memory only and does not persist across MCP restarts.

---

## Known Issues (Already Fixed — Do Not Reintroduce)

| Problem | Root Cause | Implemented Fix |
|----------|------------|-----------------|
| `docker exec` returned empty output | `demux=False` incorrectly handled multiplexed streams | Always use `demux=True` and read stdout/stderr separately |
| `invalid target format` | Shell regex (`grep -E`) behaved inconsistently in Kali Bash | Perform validation using inline Python instead of shell regex |
| Ollama stopped after `register_scan` | System prompt was unclear and some models (e.g. qwen3.6) had unstable function calling | Use `qwen2.5:3b` with an English step-by-step system prompt |
| `UND_ERR_HEADERS_TIMEOUT` while polling agent status | Default Node.js fetch timeout was too short for long-running tools | Wrap fetch with `AbortController`, configure custom timeout, and retry polling instead of throwing |
| `UNABLE_TO_GET_ISSUER_CERT_LOCALLY` during `npm install` | Corporate SSL inspection inside Docker Desktop | Create `.npmrc` with `strict-ssl=false` before running `npm install` |
| PostgreSQL password authentication failed | Existing Docker volume still contained the previous password | Run `docker compose down -v` before rebuilding whenever `DB_PASSWORD` changes |
| `relation "scan_outputs" does not exist` | PostgreSQL schema changed while the old volume remained | Run `docker compose down -v` whenever `postgres/init.sql` changes |

---

## Project Conventions

### Language

- Use **Thai** for:
  - UI text
  - User-facing messages
  - Code comments

- Use **English** for:
  - System prompts
  - Technical documentation
  - AI function-calling prompts

English prompts produce significantly more reliable function-calling behavior.

---

### Guardrail

Every endpoint that executes commands inside the Kali container must call:

```
guardrail.validate_target()
```

There are **no exceptions**.

---

### Input Validation

Do **not** use regex for shell argument validation.

Instead, validate characters using a whitelist (character set membership).

Regex escaping behaves inconsistently across:

- Bash
- Python
- PowerShell

Character whitelisting is more predictable and maintainable.

---

### Docker Exec

Whenever using Docker SDK:

```
docker exec
```

Always use:

```
demux=True
```

Never use `demux=False`.

---

### Service-to-Service Requests

Requests that may take a long time (for example `nmap`, `nikto`, `sqlmap`, or `gobuster`) must:

- wrap `fetch()` using `AbortController`
- use a configurable timeout
- retry polling instead of failing immediately

Never rely on the default fetch timeout.

---

## Common Development Commands

### Start the Entire Stack

```bash
docker compose up --build
```

### Reset PostgreSQL After Schema Changes

```bash
docker compose down -v
docker compose up --build
```

### Watch Commands Running Inside Kali

```bash
docker exec -it pentestai-kali bash

watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"
```

### Monitor MCP Decision Logs

```bash
docker logs -f pentestai-mcp-python
```

### Test MCP Endpoints Directly

Register a scan:

```bash
curl -X POST http://localhost:8088/register_scan \
-H "Content-Type: application/json" \
-d '{
  "scan_id":"test-1",
  "targets":["scanme.nmap.org"]
}'
```

Execute a tool:

```bash
curl -X POST http://localhost:8088/call_tool \
-H "Content-Type: application/json" \
-d '{
  "tool":"nmap",
  "scan_id":"test-1",
  "target":"scanme.nmap.org"
}'
```

---

## Project Structure

```
DESTOROYAH/
├── CLAUDE.md                    ← This file
├── README.md                    ← Setup guide
├── docker-compose.yml
├── docker-compose.gpu.yml       ← Optional NVIDIA override
├── .env.example
│
├── frontend/                    Next.js 14
│   └── Read .claude/skills/frontend/
│
├── backend/                     Express + Socket.IO
│   └── Read .claude/skills/backend/
│
├── mcp-server-python/           MCP Server (stdio + HTTP)
│   └── Read .claude/skills/mcp-server/
│
├── kali-tools/                  Kali image + run_tool.sh
│   └── Read .claude/skills/kali/
│
├── postgres/                    init.sql
│   └── Read .claude/skills/postgres/
│
└── .claude/
    └── skills/
        ├── frontend/SKILL.md
        ├── backend/SKILL.md
        ├── mcp-server/SKILL.md
        ├── kali/SKILL.md
        ├── ollama/SKILL.md
        └── postgres/SKILL.md
```

---

## Things to Avoid

- Do not recreate the old Node.js MCP server.
- Do not reintroduce severity, CVSS, or findings logic.
- Do not reintroduce authentication (JWT, tokens, `users` table, login page) for the local single-PC deployment.
- Do not add database logic to the MCP server — the backend owns all persistence.
- Do not point the `/api/monitor` proxy at the removed `mcp-server:3001`; it must use `MCP_PYTHON_URL`.
- Never allow the AI to determine scan targets.
- Never bypass `guardrail.validate_target()`.
- Do not use shell regex for input validation.
- Do not use `docker exec` with `demux=False`.
- Do not rely on the default `fetch()` timeout for long-running operations.
- Do not use emojis in code, documentation, UI, or comments.