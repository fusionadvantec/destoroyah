# SKILL: Backend (Express + Socket.IO)

**Trigger:** Modifying files under `backend/src/` or working on API routes, scan pipelines, or orchestration logic.

---

# Technology Stack

- Express (ESM, `"type": "module"`)
- PostgreSQL (`pg`)
- Redis (Pub/Sub + caching)
- Socket.IO

The backend **no longer contains any AI SDKs**.

Do **not** add back:

- `openai`
- `@anthropic-ai/sdk`

All AI-related logic has been moved to **`mcp-server-python`**.

---

# Route Structure

```
src/routes/
├── auth.js
│   Login and registration
│   Uses SHA-256 password hashing (demo only, not production-grade)
│
├── scans.js
│   Classic Mode
│   User selects tools manually.
│   Executes tools sequentially and stores raw output in scan_outputs.
│
├── agentic.js
│   Agentic Mode
│   Calls mcp-python /agent/run and polls job status.
│
├── reports.js
│   Aggregates raw outputs from all executed tools into a single JSON report.
│   Performs no additional analysis.
│
└── monitor.js
    Proxy endpoints for mcp-python.
    See the MCP Server skill for details.
```

---

# Pipeline Pattern (Critical)

Both `scans.js` and `agentic.js` follow the same asynchronous pipeline architecture.

## Step 1

Insert a scan record with status:

```
queued
```

Immediately return the response to the client.

Do **not** wait for the scan pipeline to finish.

---

## Step 2

Run the scan pipeline asynchronously in the background.

Use:

```js
runPipeline(...).catch(console.error);
```

Never `await` the pipeline.

---

## Step 3

Publish progress updates through Redis.

```js
redis.publish(
  `scan:${scanId}`,
  JSON.stringify({
    event,
    ...data,
  })
);
```

Every major pipeline step should emit an event.

---

## Step 4

When the pipeline completes:

Update the scan status to either:

```
done
```

or

```
error
```

---

### Example

```js
router.post("/", async (req, res) => {
  const scanId = randomUUID();

  await db.query("INSERT INTO scans ...");

  res.json({
    scanId,
    status: "queued",
  });

  runPipeline(scanId, ...).catch(console.error);
});
```

---

# Fetch Timeout (Very Important)

Security tools such as:

- nmap
- nikto
- sqlmap
- gobuster

may require **3–15 minutes** to complete.

Never rely on the default Node.js `fetch()` timeout.

Always wrap requests to `mcp-server-python` using `AbortController`.

```js
function fetchWithTimeout(
  url,
  options = {},
  timeoutMs = 600000
) {
  const controller = new AbortController();

  const timer = setTimeout(
    () => controller.abort(),
    timeoutMs
  );

  return fetch(url, {
    ...options,
    signal: controller.signal,
  }).finally(() => clearTimeout(timer));
}
```

---

## Polling Logic

Polling requests should never terminate the scan because of a temporary timeout.

Correct pattern:

```js
try {
  const response = await fetchWithTimeout(
    url,
    {},
    15000
  );
} catch (pollError) {
  console.warn("Poll timeout, retrying...");
  continue;
}
```

Do **not** throw inside the polling loop.

A single polling timeout must never cause the entire scan to fail.

---

# Database Schema

The backend uses only the following tables:

- `scans`
- `scan_outputs`
- `reports`

`scan_outputs` stores **raw tool output only**.

There is:

- no severity
- no CVSS
- no findings table

Refer to:

```
.claude/skills/postgres/SKILL.md
```

for complete schema details.

---

# MCP Connection

```
MCP_PYTHON_URL=http://mcp-python:8088
```

The backend communicates exclusively with this MCP server.

The legacy configuration has been removed.

Do **not** add back:

- `MCP_SERVER_URL`
- `MCP_SECRET`

---

## Classic Mode (`scans.js`)

Workflow:

```
register_scan
      ↓
call_tool
      ↓
call_tool
      ↓
call_tool
```

The backend registers the scan once, then invokes each selected tool sequentially.

---

## Agentic Mode (`agentic.js`)

Workflow:

```
POST /agent/run
        ↓
Poll /agent/status/:id
        ↓
Receive completion
```

The AI decides which tools to execute, while the backend continuously polls for status updates.

---

# Do Not

- Do not import `openai`.
- Do not import `@anthropic-ai/sdk`.
- Do not move AI logic back into the backend.
- Do not add severity or CVSS columns to SQL queries.
- Do not reintroduce the old schema.
- Do not call long-running MCP endpoints using `fetch()` without a configurable timeout.
- Do not block API responses while waiting for scan pipelines to complete.
```