# SKILL: Ollama Integration

**Trigger:** Changing the AI model, modifying the system prompt, troubleshooting function calling, or migrating from Ollama to another AI provider (for example, the Anthropic Claude API).

---

# Current Deployment

## Ollama Runs on the Windows Host

Ollama is intentionally installed directly on the Windows host instead of running inside a Docker container.

### Reason

Many corporate Windows environments perform TLS certificate inspection.

When attempting to pull models from inside Docker, Ollama commonly fails with errors such as:

```text
x509: certificate signed by unknown authority
```

Running Ollama directly on Windows avoids this issue because Windows manages the trusted certificate store.

---

# Model Storage

Instead of downloading models inside Docker, the existing Windows model directory is mounted into the container.

Example:

```yaml
ollama:
  image: ollama/ollama:latest

  volumes:
    - C:/Users/{username}/.ollama:/root/.ollama

  healthcheck:
    test: ["CMD", "ollama", "list"]
```

The container should only access the mounted models.

It should never perform model downloads itself.

---

# Do Not Use ollama-init

Do **not** restore the old `ollama-init` service.

That service attempted to execute:

```text
ollama pull
```

inside Docker, which reintroduced the TLS certificate problem.

Models should always be downloaded directly on the Windows host.

---

# Recommended Model

The project has been tested primarily on systems with **8 GB RAM**.

| Model | Size | Approximate RAM | Function Calling | Recommendation |
|--------|------|-----------------|------------------|----------------|
| `qwen3.6` | 23 GB | 16 GB+ | Unstable; often stops after `register_scan` | Not recommended |
| `qwen2.5:3b` | 2 GB | ~3 GB | Stable and reliable | Recommended |

The default model should remain:

```text
OLLAMA_MODEL=qwen2.5:3b
```

---

# Changing the Model

Update the environment variable:

```env
OLLAMA_MODEL=qwen2.5:3b
```

After changing the model:

```bash
docker compose restart backend mcp-python
```

A full image rebuild is unnecessary.

---

# System Prompt

The system prompt should remain in **English**.

Testing has consistently shown that smaller language models follow function-calling instructions much more reliably in English than in Thai.

A good prompt should:

- clearly describe the workflow
- number each required step
- explicitly state which tool must be called next
- repeat the permitted `scan_id`
- repeat the allowed target list
- instruct the model not to terminate early

The complete implementation can be found in:

```text
mcp-server-python/src/ollama_agent.py
```

---

# Function Calling Troubleshooting

A common symptom is:

```text
[agent] AI finished — no more tool calls
```

even though the scan has not completed.

---

## Debugging Steps

Monitor the agent logs:

```bash
docker logs -f pentestai-mcp-python
```

Determine the iteration where the model stopped issuing tool calls.

Then verify the following:

1. Confirm that the configured model is `qwen2.5:3b`.
2. Review the system prompt to ensure the workflow is explicit and sequential.
3. If additional capability is required, consider testing `qwen2.5:7b`, provided sufficient memory is available (approximately 5 GB or more).

---

# Future Migration to Claude API

The project has already separated the AI provider from the execution logic.

When migrating from Ollama to the Anthropic Claude API, only:

```text
mcp-server-python/src/ollama_agent.py
```

should require significant changes.

The following components should remain unchanged:

- `guardrail.py`
- `kali_executor.py`
- `http_bridge.py`

The execution pipeline and security model are independent of the AI provider.

---

## Current Implementation

```python
from openai import OpenAI

client = OpenAI(
    base_url=f"{ollama_url}/v1",
    api_key="ollama",
)
```

---

## Claude API Example

```python
from anthropic import Anthropic

client = Anthropic(
    api_key=os.environ["ANTHROPIC_API_KEY"]
)
```

The primary implementation difference is the tool-calling response format.

Ollama uses OpenAI-compatible function calling.

Anthropic uses `tool_use` blocks.

Only the response parsing loop should need to be adapted.

---

# Alternative Integration

Another option is to bypass the custom agent loop entirely.

The project already includes:

```text
mcp_server.py
```

which implements the official MCP protocol over stdio.

This allows direct integration with:

- Claude Desktop
- Claude Code
- Claude Agent SDK
- Other MCP-compatible clients

In this architecture, the MCP client performs tool orchestration automatically, eliminating the need for a custom agent loop.

---

# Do Not

- Do not restore the `ollama-init` container.
- Do not perform `ollama pull` inside Docker containers.
- Do not change the default model from `qwen2.5:3b` without a specific reason.
- Do not translate the system prompt into Thai.
- Do not move provider-specific logic into `guardrail.py`, `kali_executor.py`, or `http_bridge.py`.
- Do not couple the execution pipeline to a specific AI provider.
```