# SKILL: Backend (Express + Socket.IO)

Trigger: แก้ไฟล์ใน `backend/src/` หรืองาน API route/pipeline orchestration

## Stack
Express (ESM, `"type": "module"`), `pg` (PostgreSQL client), `redis` (pub/sub + cache), `socket.io`
**ไม่มี `openai`/`@anthropic-ai/sdk` ใน backend แล้ว** — AI calls ทั้งหมดย้ายไป `mcp-server-python`

## โครงสร้าง routes
```
src/routes/
├── auth.js       login/register, sha256 password hash (ง่ายๆ สำหรับ demo ไม่ใช่ production-grade)
├── scans.js       Classic mode — user เลือก tools, รัน sequential, เก็บผลที่ scan_outputs
├── agentic.js      Agentic mode — เรียก mcp-python /agent/run แล้ว poll สถานะ
├── reports.js      รวม raw output ทุก tool เป็น JSON report เดียว ไม่มีการวิเคราะห์เพิ่ม
└── monitor.js       (ดูใน mcp-server skill — proxy ไป mcp-python)
```

## Pipeline pattern (สำคัญ)

ทั้ง `scans.js` และ `agentic.js` ใช้ pattern เดียวกัน:
1. INSERT scan record สถานะ `queued` → ตอบ response ทันที (ไม่รอ pipeline เสร็จ)
2. รัน pipeline แบบ async ใน background (`.catch(console.error)` ไม่ await)
3. ทุก step publish event ผ่าน Redis: `redis.publish(\`scan:${scanId}\`, JSON.stringify({event, ...data}))`
4. จบแล้ว UPDATE status เป็น `done`/`error`

```js
router.post("/", async (req, res) => {
  const scanId = randomUUID();
  await db.query("INSERT INTO scans ...");
  res.json({ scanId, status: "queued" });  // ตอบทันที ไม่รอ
  runPipeline(scanId, ...).catch(console.error);  // รันใน background
});
```

## ⚠️ Fetch timeout — ต้องระวังเสมอ

Tools อย่าง nmap/nikto/sqlmap ใช้เวลา **3-15 นาที** Node.js default fetch timeout สั้นเกินไป
**ทุก fetch ที่เรียก mcp-python ต้อง wrap ด้วย `AbortController`:**

```js
function fetchWithTimeout(url, options = {}, timeoutMs = 600000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(url, { ...options, signal: controller.signal })
    .finally(() => clearTimeout(timer));
}
```

และตอน poll status เป็น loop ต้อง **catch timeout แล้ว retry ไม่ throw**:
```js
try {
  const resp = await fetchWithTimeout(url, {}, 15000);
} catch (pollErr) {
  console.warn("poll timeout, retrying...");
  continue;  // ห้าม throw ตรงนี้ ไม่งั้น scan ทั้งก้อนพังเพราะ poll เดียว timeout
}
```

## DB Schema ที่ backend ใช้

`scans`, `scan_outputs` (raw output ต่อ tool, ไม่มี severity), `reports` (JSON content)
ดู `.claude/skills/postgres/SKILL.md` สำหรับรายละเอียดเต็ม

## MCP connection

```
MCP_PYTHON_URL=http://mcp-python:8088   ← ตัวเดียวที่ backend คุยด้วย
```
ไม่มี `MCP_SERVER_URL`/`MCP_SECRET` แล้ว (Node.js mcp-server เดิมถูกลบ)

`scans.js` เรียก `/register_scan` แล้ว loop `/call_tool`
`agentic.js` เรียก `/agent/run` แล้ว poll `/agent/status/:id`

## ห้ามทำ

- ห้าม import `openai`/`@anthropic-ai/sdk` กลับเข้า backend — AI logic อยู่ที่ mcp-python เท่านั้น
- ห้ามเขียน severity/cvss column กลับเข้า query — schema ไม่มี column นั้นแล้ว
- ห้าม await fetch โดยไม่มี timeout เวลาเรียก endpoint ที่อาจใช้เวลานาน
