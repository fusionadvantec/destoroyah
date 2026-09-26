"""
ผลลัพธ์ tool ต้องไม่หาย:
- /call_tool คืน raw output ทั้งก้อน (backend เอาไปเก็บใน scan_outputs)
- ถ้าขั้นสรุปของ AI พัง หลัง tool รันเสร็จแล้ว ต้องยังคืน tool_calls
"""
import os
import sys
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# KaliExecutor() ถูกสร้างตอน import และเรียก docker.from_env() ทันที
# ใน CI ไม่มี docker daemon — stub ก่อน import เพื่อไม่ให้เทสไปแตะซ็อกเก็ต
import docker  # noqa: E402

docker.from_env = MagicMock(return_value=MagicMock())

from fastapi.testclient import TestClient  # noqa: E402

import http_bridge  # noqa: E402
from ollama_agent import AIAgent  # noqa: E402


def test_call_tool_returns_full_raw_output(monkeypatch):
    full = "PORT 22/tcp open ssh\n" * 400  # ชัดเจนว่ายาวกว่า 3000 ตัวอักษร
    assert len(full) > 3000

    def fake_run_tool(tool, target, flags="", scan_id="default"):
        return {
            "tool": tool,
            "target": target,
            "flags": flags,
            "exit_code": 0,
            "raw_output": full,
            "parsed": {"open_ports": [{"port": 22}]},
        }

    monkeypatch.setattr(http_bridge.executor, "run_tool", fake_run_tool)
    http_bridge.guardrail.register_scan("retain-1", ["scanme.nmap.org"])

    client = TestClient(http_bridge.app)
    resp = client.post(
        "/call_tool",
        json={"tool": "nmap", "scan_id": "retain-1", "target": "scanme.nmap.org"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["raw_output"] == full
    assert body["parsed"]["open_ports"][0]["port"] == 22

    monitor = client.get("/monitor").json()["commands"]
    assert monitor[0]["outputPreview"] == full[:500]
    assert len(monitor[0]["outputPreview"]) < len(full)


def test_summary_failure_still_returns_tool_results(monkeypatch):
    monkeypatch.setattr(
        "ollama_agent.providers.build_client",
        lambda provider, model: (
            object(),
            {"model": "qwen2.5:3b", "provider": "ollama", "label": "Ollama"},
        ),
    )
    agent = AIAgent()
    agent._get_tool_schemas = lambda: [{"name": "nmap", "description": "port scan"}]
    agent._plan = lambda *a, **k: (
        [{"name": "nmap", "params": {}}],
        {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
    )

    def execute(name, args):
        if name == "register_scan":
            return {"status": "registered"}
        return {"raw_output": "22/tcp open ssh", "flags": "-sV"}

    agent._execute_tool_call = execute

    def summarize(*a, **k):
        raise RuntimeError("connection reset by ollama")

    agent._summarize = summarize

    result = agent.run_scan("scan-1", ["scanme.nmap.org"], "find services")

    assert result["status"] == "completed"
    nmap_calls = [tc for tc in result["tool_calls"] if tc["tool"] == "nmap"]
    assert len(nmap_calls) == 1
    assert nmap_calls[0]["result"]["raw_output"] == "22/tcp open ssh"
    assert "ไม่สำเร็จ" in result["final_message"]
    assert result["usage"]["total_tokens"] == 5
