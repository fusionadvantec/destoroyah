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
from ollama_agent import AIAgent, failed_job
from guardrail import guardrail
import providers

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

BRIDGE_SELF_URL = os.environ.get("BRIDGE_SELF_URL", "http://localhost:8088")

app = bridge_app  # ใช้ FastAPI instance เดียวกัน เพิ่ม route ต่อ
app.title = "DESTOROYAH MCP — HTTP Bridge + Agent"

# agent เป็น stateless w.r.t. provider — provider/model ถูกส่งต่อ run_scan ในแต่ละ scan
agent = AIAgent(bridge_url=BRIDGE_SELF_URL)


@app.get("/providers")
async def get_providers():
    """คืนรายการ AI provider + model ที่ใช้ได้ ให้หน้า Settings เลือก"""
    return {"providers": providers.providers_info(), "default": providers.DEFAULT_PROVIDER}


class AgentRunRequest(BaseModel):
    scan_id: str
    targets: list[str]
    objective: str = "หาช่องโหว่ความปลอดภัยทั้งหมดบน target ที่กำหนด"
    provider: str | None = None
    model: str | None = None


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
        def on_progress(partial: dict):
            # ให้ /agent/status เห็น tool ที่จบแล้ว ระหว่างที่ summary ยังไม่กลับ
            _agent_jobs[req.scan_id] = {"status": "running", "result": partial}

        try:
            result = agent.run_scan(
                req.scan_id, req.targets, req.objective,
                provider=req.provider, model=req.model,
                on_progress=on_progress,
            )
            _agent_jobs[req.scan_id] = {"status": "done", "result": result}
        except Exception as e:
            logger.exception("agent run failed")
            _agent_jobs[req.scan_id] = failed_job(_agent_jobs.get(req.scan_id), str(e))

    background_tasks.add_task(_run)
    return {"status": "started", "scan_id": req.scan_id}


@app.get("/agent/status/{scan_id}")
async def agent_status(scan_id: str):
    return _agent_jobs.get(scan_id, {"status": "not_found"})
