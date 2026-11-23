"""
สรุปผลของ agentic scan ล้มหลังเครื่องมือรันจบ ต้องไม่ทิ้งผลดิบ

รัน: cd mcp-server-python && python -m pytest tests/test_ollama_agent.py -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import ollama_agent  # noqa: E402


def _agent(monkeypatch, summarize):
    monkeypatch.setattr(
        ollama_agent.providers,
        "build_client",
        lambda provider, model: (
            object(),
            {"provider": "ollama", "label": "Ollama", "model": "qwen2.5:3b"},
        ),
    )
    agent = ollama_agent.AIAgent(bridge_url="http://127.0.0.1:9")
    agent._get_tool_schemas = lambda: [
        {"name": "nmap", "description": "port scan", "inputSchema": {}}
    ]
    agent._plan = lambda *args, **kwargs: (
        [{"name": "nmap", "params": {}}],
        {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
    )

    def execute(tool_name, arguments):
        if tool_name == "register_scan":
            return {"status": "registered"}
        return {"raw_output": "PORT 22 open", "flags": "-sV"}

    agent._execute_tool_call = execute
    agent._summarize = summarize
    return agent


def test_summary_failure_keeps_finished_tool_results(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("connection reset by ollama")

    result = _agent(monkeypatch, boom).run_scan(
        "scan-1", ["scanme.nmap.org"], "check ports"
    )

    assert result["status"] == "completed"
    tools = [tc for tc in result["tool_calls"] if tc["tool"] == "nmap"]
    assert len(tools) == 1
    assert tools[0]["result"]["raw_output"] == "PORT 22 open"
    assert tools[0]["args"]["target"] == "scanme.nmap.org"
    assert tools[0]["args"]["scan_id"] == "scan-1"
    assert "ไม่สำเร็จ" in result["final_message"]
    # ข้อความ error จาก provider อาจมี URL/token — ห้ามส่งกลับไปเก็บในรายงาน
    assert "connection reset" not in result["final_message"]
    assert result["usage"]["total_tokens"] == 4


def test_summary_success_is_returned(monkeypatch):
    result = _agent(
        monkeypatch,
        lambda *args, **kwargs: (
            "พบพอร์ต 22",
            {"prompt_tokens": 2, "completion_tokens": 2, "total_tokens": 4},
        ),
    ).run_scan("scan-1", ["scanme.nmap.org"], "check ports")

    assert result["final_message"] == "พบพอร์ต 22"
    assert result["usage"]["total_tokens"] == 8
    assert result["status"] == "completed"
