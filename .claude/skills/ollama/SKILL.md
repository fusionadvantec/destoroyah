# SKILL: Ollama Integration

Trigger: เปลี่ยน model, แก้ system prompt, ปัญหา function calling, หรืออยาก swap เป็น Claude API

## Setup ปัจจุบัน — Ollama รันบน Windows host ไม่ใช่ container

**เหตุผลสำคัญ:** Docker Desktop บน Windows (โดยเฉพาะ corporate network) มี TLS certificate inspection
ทำให้ `ollama pull` จาก container fail ด้วย `x509: certificate signed by unknown authority`

**วิธีแก้ที่ใช้:** ติดตั้ง Ollama บน Windows ตรงๆ, pull model ที่นั่น (ไม่มีปัญหา cert เพราะ Windows จัดการเอง), แล้ว mount `.ollama` model folder เข้า container แทนการ pull ใน container

```yaml
ollama:
  image: ollama/ollama:latest
  volumes:
    - C:/Users/{username}/.ollama:/root/.ollama   # mount จาก Windows host
  # ไม่มี ports expose ออกมา — backend/mcp-python เรียกผ่าน internal network เท่านั้น
  healthcheck:
    test: ["CMD", "ollama", "list"]
```

**ห้าม** ใช้ `ollama-init` service ที่ pull model ผ่าน container อีก เพราะจะเจอ cert error ซ้ำ

## Model ที่ใช้ — ทำไมเลือก qwen2.5:3b

ทดสอบมาแล้ว 2 ตัวบนเครื่อง 8GB RAM:

| Model | ขนาด | RAM ใช้ | Function calling | สรุป |
|---|---|---|---|---|
| `qwen3.6` | 23GB | ~16GB+ | **ไม่เสถียร** — หยุดหลัง register_scan ไม่เรียก tool ต่อ | ❌ อย่าใช้บน 8GB RAM |
| `qwen2.5:3b` | 2GB | ~3GB | เสถียร เรียก tool ต่อเนื่องได้ | ✅ แนะนำ |

ถ้าจะเปลี่ยน model แก้ที่ `.env`:
```env
OLLAMA_MODEL=qwen2.5:3b
```
แล้ว `docker compose restart backend mcp-python` (ไม่ต้อง build ใหม่)

## System prompt ต้องเป็นภาษาอังกฤษ + step-by-step ชัดเจน

ทดสอบแล้วว่าโมเดลขนาดเล็ก follow function calling instruction เป็นภาษาอังกฤษได้แม่นกว่าภาษาไทยมาก
ดูตัวอย่างเต็มที่ `mcp-server-python/src/ollama_agent.py` — หลักการคือ:
- บอกลำดับขั้นตอนชัดเจน (1, 2, 3...)
- เน้นย้ำว่า "ห้ามหยุดหลัง step X — ต้องเรียก Y ต่อทันที"
- ระบุ scan_id และ target list ที่อนุญาตซ้ำในท้าย prompt

## Debug function calling ไม่ทำงาน

อาการ: log ขึ้น `[agent] AI finished — no more tool calls` ทั้งที่งานยังไม่เสร็จ

วิธี diagnose:
```bash
docker logs -f pentestai-mcp-python
# ดูว่า iteration ไหนที่ AI หยุดเรียก tool
```

ลำดับการแก้:
1. เช็คว่า model เป็น `qwen2.5:3b` หรือเปล่า (ไม่ใช่ qwen3.6 หรือ model ใหญ่อื่น)
2. เช็ค system prompt ว่าบังคับ step-by-step ชัดพอไหม
3. ถ้ายังไม่ work ลอง `qwen2.5:7b` (ต้องการ RAM มากกว่า ~5GB)

## ย้ายไป Claude API ในอนาคต

แก้แค่ `ollama_agent.py` ไฟล์เดียว — **ไม่ต้องแตะ `guardrail.py`, `kali_executor.py`, `http_bridge.py`**
เพราะ core logic แยกออกจาก AI provider แล้ว

```python
# เดิม — Ollama via OpenAI-compatible API
from openai import OpenAI
client = OpenAI(base_url=f"{ollama_url}/v1", api_key="ollama")

# ใหม่ — Anthropic SDK
from anthropic import Anthropic
client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
# tool calling format ต่างกันเล็กน้อย (tool_use blocks แทน function_call)
# ต้องแก้ loop ที่ parse response ด้วย
```

อีกทางคือใช้ `mcp_server.py` (stdio) ตรงๆ ผ่าน Claude Desktop หรือ Claude Agent SDK โดยไม่ต้องเขียน agent loop เองเลย — Claude จัดการ tool calling ให้อัตโนมัติผ่าน MCP protocol
