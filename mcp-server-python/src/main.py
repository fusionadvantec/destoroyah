# src/main.py
"""
Entry point หลักสำหรับ HTTP mode
รวม http_bridge (tool execution) + agent trigger endpoint (agentic loop)

Backend (Node.js) เรียก POST /agent/run เพื่อสั่งให้ Ollama เริ่ม scan แบบ agentic
"""
import os
import logging
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel

from http_bridge import app as bridge_app  # นำ routes ของ http_bridge มาต่อ
from ollama_agent import OllamaAgent
from guardrail import guardrail

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
BRIDGE_SELF_URL = os.environ.get("BRIDGE_SELF_URL", "http://localhost:8088")

app = bridge_app  # ใช้ FastAPI instance เดียวกัน เพิ่ม route ต่อ
app.title = "DESTOROTAH MCP — HTTP Bridge + Agent"

agent = OllamaAgent(ollama_url=OLLAMA_URL, model=OLLAMA_MODEL, bridge_url=BRIDGE_SELF_URL)


class AgentRunRequest(BaseModel):
    scan_id: str
    targets: list[str]
    objective: str = "หาช่องโหว่ความปลอดภัยทั้งหมดบน target ที่กำหนด"


# in-memory job tracking — production ควรใช้ Redis
_agent_jobs: dict[str, dict] = {}


@app.post("/agent/run")
async def agent_run(req: AgentRunRequest, background_tasks: BackgroundTasks):
    """
    เริ่ม agentic scan แบบ async — AI จะตัดสินใจเองว่าเรียก tool ไหนบ้าง
    target ถูกล็อกด้วย guardrail ตั้งแต่ register_scan
    """
    guardrail.register_scan(req.scan_id, req.targets)
    _agent_jobs[req.scan_id] = {"status": "running"}

    def _run():
        try:
            result = agent.run_scan(req.scan_id, req.targets, req.objective)
            _agent_jobs[req.scan_id] = {"status": "done", "result": result}
        except Exception as e:
            logger.exception("agent run failed")
            _agent_jobs[req.scan_id] = {"status": "error", "error": str(e)}

    background_tasks.add_task(_run)
    return {"status": "started", "scan_id": req.scan_id}


@app.get("/agent/status/{scan_id}")
async def agent_status(scan_id: str):
    return _agent_jobs.get(scan_id, {"status": "not_found"})
