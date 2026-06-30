# SKILL: MCP Server (Python)

Trigger: แก้ไฟล์ใน `mcp-server-python/src/` หรืองาน tool execution / agent loop / guardrail

## ⚠️ นี่คือจุดที่ debug มากที่สุดในโปรเจกต์ — อ่านให้ครบก่อนแก้

## Architecture — core เดียว ใช้ 2 ทาง

```
guardrail.py + kali_executor.py     ← core logic ใช้ร่วมกันทั้ง 2 ทาง ห้ามแยก
        ↑                    ↑
  mcp_server.py         http_bridge.py
  (stdio, Claude         (FastAPI :8088,
   Desktop)               Ollama agent)
                               ↑
                         ollama_agent.py
                         (agentic loop)
```

**มี MCP server ตัวเดียวในโปรเจกต์นี้** — ถ้าเห็นโฟลเดอร์ `mcp-server/` (Node.js) แยกต่างหาก ให้รู้ว่าเป็นของเก่าที่ถูกลบไปแล้ว อย่าสร้างใหม่

## guardrail.py — Security core ห้ามแก้ behaviour นี้

หลักการ: **AI เลือก tool ได้เอง แต่ target ต้องมาจาก user (allowlist) เท่านั้น**

```python
# Flow บังคับ:
# 1. ต้องเรียก register_scan(scan_id, targets) ก่อนเสมอ — ล็อก allowlist
# 2. ทุก call_tool ต้องผ่าน guardrail.validate_target(scan_id, target)
# 3. ถ้า target ไม่อยู่ใน allowlist → reject ทันที ไม่ exec เข้า Kali
```

`TargetGuardrail` เป็น in-memory dict — session หมดอายุใน 1 ชม. (`ttl_seconds`)
รองรับ CIDR matching (`10.0.0.0/24`) และ wildcard domain (`*.example.com`)

**ถ้าจะแก้ guardrail ต้องคงหลักการนี้ไว้เสมอ** — ห้ามให้ AI เปลี่ยน target เองได้โดยไม่ผ่าน user

## kali_executor.py — จุดที่ bug เยอะที่สุด

### Bug ที่เคยเจอและวิธีแก้ (อย่าทำซ้ำ)

**1. docker exec ได้ output ว่างเปล่า**
```python
# ❌ ผิด — demux=False อ่าน multiplexed stream เพี้ยน
exit_code, output = container.exec_run(cmd=[...], demux=False)

# ✅ ถูก — demux=True ให้ SDK แยก stdout/stderr ให้เอง
exit_code, (stdout, stderr) = container.exec_run(cmd=[...], demux=True)
stdout_str = stdout.decode("utf-8", errors="replace") if stdout else ""
stderr_str = stderr.decode("utf-8", errors="replace") if stderr else ""
```

**2. "invalid target format" ทั้งที่ target ถูกต้อง**
อย่าใช้ regex ที่มี `\$`, `\-` escape ผิดจาก PowerShell/shell ใช้ character-set check แทน:
```python
def _validate_target_format(target: str) -> bool:
    if not isinstance(target, str) or len(target) > 500:
        return False
    for ch in [';', '|', '&', '`', '$', '(', ')', '<', '>', '!', '\n', '\r', "'", '"', '\\']:
        if ch in target:
            return False
    allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@')
    clean = target.replace('https://', '').replace('http://', '')
    return len(clean) > 0 and all(c in allowed for c in clean)
```

**3. ทดสอบ validate logic แยกได้ทันทีไม่ต้องเข้า container:**
```bash
docker exec pentestai-mcp-python python3 -c "
from kali_executor import _validate_target_format
print(_validate_target_format('scanme.nmap.org'))  # ต้องได้ True
"
```

## run_tool.sh (อยู่ใน kali-tools/ ไม่ใช่ mcp-server-python/ แต่เกี่ยวข้องกันโดยตรง)

**ห้ามใช้ shell regex (`grep -E`) validate target ใน bash** — parse ผิดบน Kali bash บ่อย
ใช้ Python inline แทนเสมอ:
```bash
VALID=$(echo "$TARGET" | python3 -c "
import sys
t = sys.stdin.read().strip()
bad = set(';|&\`\$()<>!\n\r' + chr(39) + chr(34) + chr(92))
allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@')
clean = t.replace('https://','').replace('http://','')
print('ok' if t and not any(c in bad for c in t) and all(c in allowed for c in clean) else 'invalid')
")
```

Target format ต่าง tool ต้องการต่างกัน — `run_tool.sh` แปลงให้อัตโนมัติ:
- `nmap`, `dnsrecon` ต้องการ hostname/IP ล้วน (ไม่มี `http://`)
- `nikto`, `gobuster`, `sqlmap`, `whatweb` ต้องการ URL เต็ม (เติม `http://` ถ้าไม่มี)

## ollama_agent.py — Agentic loop

**System prompt ต้องเป็นภาษาอังกฤษและบังคับ step-by-step ชัดเจน** — ทดสอบแล้วว่า:
- `qwen3.6` (23GB) function calling ไม่เสถียร มักหยุดหลัง `register_scan` ไม่เรียก tool ต่อ
- `qwen2.5:3b` (2GB) ทำงานเสถียรกว่ามาก แนะนำเป็น default

```python
system_prompt = f"""You are a penetration testing agent. You MUST call tools sequentially.

MANDATORY WORKFLOW:
1. Call register_scan first with scan_id="{scan_id}" and targets={targets}
2. IMMEDIATELY after, call nmap with the target
3. Continue calling relevant tools based on results
4. Write final summary only after all tools are done

CRITICAL: Do NOT stop after register_scan — you MUST call nmap next."""
```

`MAX_ITERATIONS = 8` กัน infinite loop — ถ้า model ฉลาดพอจะใช้ 3-5 iterations ปกติ

## Debug commands ที่ใช้บ่อย

```bash
# ดู log การตัดสินใจ agent แบบ realtime
docker logs -f pentestai-mcp-python

# ทดสอบ tool call ตรงๆ ไม่ผ่าน agent loop
curl -X POST http://localhost:8088/register_scan -H "Content-Type: application/json" \
  -d '{"scan_id":"test-1","targets":["scanme.nmap.org"]}'
curl -X POST http://localhost:8088/call_tool -H "Content-Type: application/json" \
  -d '{"tool":"nmap","scan_id":"test-1","target":"scanme.nmap.org"}'

# แก้ python แล้วทดสอบเร็วไม่ build ใหม่
docker cp mcp-server-python/src/kali_executor.py pentestai-mcp-python:/app/src/kali_executor.py
docker compose restart mcp-python

# ยืนยันว่า tool รันจริงใน Kali (เปิดคู่กับการสั่ง scan)
docker exec -it pentestai-kali bash
watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"
```

## stdio mode (Claude Desktop) — ยังไม่ได้ test จริงในโปรเจกต์นี้

`mcp_server.py` ใช้ `mcp` library official รัน standalone (ไม่ผ่าน Docker):
```bash
cd mcp-server-python && python mcp_server.py
```
Config ตัวอย่างอยู่ที่ `claude_desktop_config.example.json` — ต้องแก้ absolute path เอง
