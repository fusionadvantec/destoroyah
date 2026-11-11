# SKILL: MCP Server (Python)

**Trigger:** Modifying files under `mcp-server-python/src/` or working on tool execution, the agent loop, guardrails, or the MCP server.

---

# Read This First

This component contains the core execution and security logic for the entire project.

Most production issues have originated here.

Before modifying any code, understand the existing architecture and preserve the established behavior.

---

# Architecture

```
                 guardrail.py
                       │
                 kali_executor.py
                       │
          ┌────────────┴────────────┐
          │                         │
     mcp_server.py            http_bridge.py
 (stdio / Claude Desktop)      (FastAPI :8088)
                                     │
                              ollama_agent.py
                               (Agentic Loop)
```

The project contains **only one MCP server**.

It is implemented in **Python**.

If you encounter an old `mcp-server/` (Node.js) directory, treat it as legacy code that has already been removed.

Do **not** recreate or reintroduce the Node.js implementation.

---

# Shared Core

The following modules are shared by both transports:

- `guardrail.py`
- `kali_executor.py`

These files are the single source of truth.

Do not duplicate their functionality between stdio and HTTP implementations.

---

# guardrail.py (Critical Security Component)

The security model is intentionally strict.

## Principle

The AI is allowed to decide:

- which tools to execute

The AI is **never** allowed to decide:

- which target to scan

Targets must always originate from the user.

---

## Required Workflow

Every scan must follow this sequence:

```
User
    │
    ▼
register_scan(scan_id, targets)
    │
    ▼
Target stored in allowlist
    │
    ▼
call_tool(...)
    │
    ▼
guardrail.validate_target(...)
    │
    ▼
Execute inside Kali
```

If the requested target is **not** present in the registered allowlist:

- Reject immediately.
- Do not execute anything inside the Kali container.

---

## TargetGuardrail

`TargetGuardrail` maintains an in-memory allowlist.

Characteristics:

- Session TTL: **1 hour**
- Supports CIDR ranges
- Supports wildcard domains

Examples:

```
10.0.0.0/24
*.example.com
```

Whenever modifying the guardrail, preserve this security model.

Never allow the AI to generate, modify, or substitute scan targets.

---

# kali_executor.py

This file has historically been the source of most execution bugs.

Review the previous issues before making changes.

---

## Known Issue 1

### Empty Output from Docker Exec

Incorrect:

```python
exit_code, output = container.exec_run(
    cmd=[...],
    demux=False,
)
```

Using `demux=False` may incorrectly read multiplexed Docker streams.

Correct:

```python
exit_code, (stdout, stderr) = container.exec_run(
    cmd=[...],
    demux=True,
)

stdout_str = (
    stdout.decode("utf-8", errors="replace")
    if stdout
    else ""
)

stderr_str = (
    stderr.decode("utf-8", errors="replace")
    if stderr
    else ""
)
```

Always use `demux=True`.

---

## Known Issue 2

### "invalid target format"

Do not use complicated regular expressions.

Cross-platform escaping between:

- Bash
- Python
- PowerShell

has repeatedly caused validation failures.

Use explicit character validation instead.

Example:

```python
def _validate_target_format(target: str) -> bool:
    if not isinstance(target, str):
        return False

    if len(target) > 500:
        return False

    forbidden = [
        ";", "|", "`", "$",
        "(", ")", "<", ">", "!",
        "\n", "\r", "'", '"', "\\"
    ]

    for ch in forbidden:
        if ch in target:
            return False

    allowed = set(
        "abcdefghijklmnopqrstuvwxyz"
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "0123456789.-_:/[]@?=&%+"
    )

    clean = (
        target
        .replace("https://", "")
        .replace("http://", "")
    )

    return (
        len(clean) > 0
        and all(c in allowed for c in clean)
    )
```

---

## Known Issue 3

### Testing Validation Without Docker

Validation logic can be tested independently.

```bash
docker exec pentestai-mcp-python python3 -c "
from kali_executor import _validate_target_format
print(_validate_target_format('scanme.nmap.org'))
"
```

Expected result:

```
True
```

This should be the first debugging step before testing the full execution pipeline.

---

# Interaction with run_tool.sh

Although `run_tool.sh` belongs to the `kali-tools` directory, it is tightly coupled with the MCP server.

Do not use shell regular expressions (`grep -E`) for validation.

Always use inline Python.

Example:

```bash
VALID=$(echo "$TARGET" | python3 -c "
import sys
t = sys.stdin.read().strip()

bad = set(';|`\$()<>!\n\r' + chr(39) + chr(34) + chr(92))

allowed = set(
'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@?=&%+'
)

clean = (
    t.replace('https://','')
     .replace('http://','')
)

print(
    'ok'
    if t
    and not any(c in bad for c in t)
    and all(c in allowed for c in clean)
    else 'invalid'
)
")
```

---

# Tool Target Formats

Different tools require different target formats.

| Tool | Expected Format |
|------|-----------------|
| nmap | Hostname or IP |
| dnsrecon | Domain |
| nikto | Full URL |
| gobuster | Full URL |
| sqlmap | Full URL |
| whatweb | Full URL |

`run_tool.sh` automatically prepares:

- `CLEAN_TARGET`
- `URL_TARGET`

Use the correct one for each tool.

---

# ollama_agent.py

This file implements the Agentic execution loop.

---

## System Prompt

The prompt should remain in **English**.

Testing has shown significantly more reliable function calling than localized prompts.

Recommended structure:

```python
system_prompt = f"""
You are a penetration testing agent.

You MUST execute tools sequentially.

MANDATORY WORKFLOW:

1. Call register_scan using:
   scan_id="{scan_id}"
   targets={targets}

2. Immediately execute nmap.

3. Continue selecting appropriate tools based on previous results.

4. Produce the final summary only after every tool has completed.

CRITICAL:

Do NOT stop after register_scan.

You MUST execute nmap next.
"""
```

---

## Recommended Model

Testing results:

| Model | Result |
|--------|--------|
| `qwen3.6` | Unstable function calling; frequently stopped after `register_scan` |
| `qwen2.5:3b` | Stable function calling; recommended default |

Use **`qwen2.5:3b`** unless explicitly instructed otherwise.

---

## Iteration Limit

```
MAX_ITERATIONS = 8
```

This prevents infinite tool-calling loops.

Typical scans finish within **3–5 iterations**.

---

# Common Debug Commands

## Follow Agent Logs

```bash
docker logs -f pentestai-mcp-python
```

---

## Test Tool Calls Without the Agent

```bash
curl -X POST http://localhost:8088/register_scan \
-H "Content-Type: application/json" \
-d '{
  "scan_id":"test-1",
  "targets":["scanme.nmap.org"]
}'
```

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

## Replace a Python File Without Rebuilding

```bash
docker cp \
mcp-server-python/src/kali_executor.py \
pentestai-mcp-python:/app/src/kali_executor.py

docker compose restart mcp-python
```

---

## Verify Tool Execution Inside Kali

```bash
docker exec -it pentestai-kali bash
```

```bash
watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"
```

If the processes appear, the execution pipeline is functioning correctly.

---

# stdio Mode (Claude Desktop)

The stdio transport has not yet been fully validated in this project.

Run it directly:

```bash
cd mcp-server-python

python mcp_server.py
```

A sample Claude Desktop configuration is provided in:

```
claude_desktop_config.example.json
```

Update all absolute paths before using it.

---

# Do Not

- Do not recreate the old Node.js MCP server.
- Do not duplicate core logic between stdio and HTTP implementations.
- Do not bypass `guardrail.validate_target()`.
- Do not allow the AI to modify or generate scan targets.
- Do not replace character whitelist validation with shell regular expressions.
- Do not remove `demux=True` from Docker SDK calls.
- Do not change the default model from `qwen2.5:3b` unless explicitly requested.
- Do not remove the iteration limit that prevents infinite agent loops.
```