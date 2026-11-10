"""
Agentic scan ต้องรันทุก target ที่ user ส่งมา และต้องไม่ทิ้งผล tool
เมื่อขั้นตอนสรุป (summary) หรือ tool ตัวใดตัวหนึ่งพัง

รัน: cd mcp-server-python && python -m pytest tests/test_agent_targets.py -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402

import providers  # noqa: E402
from ollama_agent import AIAgent, locked_targets  # noqa: E402


def test_locked_targets_keeps_every_user_target_in_order():
    assert locked_targets(["10.0.0.1", "10.0.0.2", "scanme.nmap.org"]) == [
        "10.0.0.1",
        "10.0.0.2",
        "scanme.nmap.org",
    ]


def test_locked_targets_strips_blanks_and_duplicates():
    assert locked_targets([" 10.0.0.1 ", "", "10.0.0.1", "  ", "10.0.0.2"]) == [
        "10.0.0.1",
        "10.0.0.2",
    ]


def test_locked_targets_ignores_non_strings_and_empty():
    assert locked_targets(None) == []
    assert locked_targets([None, 1, "ok"]) == ["ok"]


def _agent_with_plan(monkeypatch, plan, summarize=None, execute=None):
    """สร้าง agent ที่ไม่แตะ network — plan/tool/summary ถูกแทนที่"""
    monkeypatch.setattr(
        providers,
        "build_client",
        lambda provider, model: (
            object(),
            {"provider": "ollama", "label": "Ollama", "model": "test-model"},
        ),
    )
    agent = AIAgent(bridge_url="http://bridge.invalid")
    agent._get_tool_schemas = lambda: [
        {"name": "register_scan", "description": "register"},
        {"name": "nmap", "description": "port scan"},
        {"name": "whatweb", "description": "fingerprint"},
    ]
    agent._plan = lambda *args, **kwargs: (plan, {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4})

    calls = []

    def default_execute(name, args):
        calls.append((name, args.get("target")))
        return {"raw_output": f"{name} ok", "flags": "-sV"}

    agent._execute_tool_call = execute or default_execute
    if summarize is not None:
        agent._summarize = summarize
    else:
        agent._summarize = lambda *args, **kwargs: ("summary", {"prompt_tokens": 2, "completion_tokens": 2, "total_tokens": 4})
    return agent, calls


def test_run_scan_executes_every_locked_target(monkeypatch):
    plan = [
        {"name": "nmap", "params": {"-sV": True}},
        {"name": "whatweb", "params": {}},
    ]
    agent, calls = _agent_with_plan(monkeypatch, plan)
    result = agent.run_scan("scan-1", ["10.0.0.1", "10.0.0.2"], "find issues")

    tool_calls = [tc for tc in result["tool_calls"] if tc["tool"] != "register_scan"]
    assert [(tc["tool"], tc["args"]["target"]) for tc in tool_calls] == [
        ("nmap", "10.0.0.1"),
        ("nmap", "10.0.0.2"),
        ("whatweb", "10.0.0.1"),
        ("whatweb", "10.0.0.2"),
    ]
    # register_scan ต้องล็อกครบทุก target ไม่ใช่แค่ตัวแรก
    assert calls[0] == ("register_scan", None)
    assert result["tool_calls"][0]["args"]["targets"] == ["10.0.0.1", "10.0.0.2"]
    assert result["status"] == "completed"


def test_summary_failure_still_returns_tool_results(monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("model overloaded")

    agent, _calls = _agent_with_plan(
        monkeypatch,
        [{"name": "nmap", "params": {}}],
        summarize=explode,
    )
    result = agent.run_scan("scan-1", ["10.0.0.1", "10.0.0.2"], "find issues")

    assert result["status"] == "completed"
    nmap_targets = [tc["args"]["target"] for tc in result["tool_calls"] if tc["tool"] == "nmap"]
    assert nmap_targets == ["10.0.0.1", "10.0.0.2"]
    assert "RuntimeError" in result["final_message"]
    # token ของแผนที่สำเร็จแล้วยังอยู่ แม้ summary จะไม่มี usage
    assert result["usage"]["total_tokens"] == 4


def test_one_tool_failure_does_not_drop_earlier_results(monkeypatch):
    def execute(name, args):
        if name != "register_scan" and args.get("target") == "10.0.0.2":
            raise RuntimeError("kali down")
        return {"raw_output": "ok", "flags": ""}

    agent, _calls = _agent_with_plan(
        monkeypatch,
        [{"name": "nmap", "params": {}}],
        execute=execute,
    )
    result = agent.run_scan("scan-1", ["10.0.0.1", "10.0.0.2"], "find issues")

    nmap = [tc for tc in result["tool_calls"] if tc["tool"] == "nmap"]
    assert nmap[0]["result"]["raw_output"] == "ok"
    assert nmap[1]["result"]["error"] is True
    assert "kali down" in nmap[1]["result"]["message"]


def test_run_scan_rejects_empty_targets(monkeypatch):
    agent, _calls = _agent_with_plan(monkeypatch, [{"name": "nmap", "params": {}}])
    with pytest.raises(ValueError):
        agent.run_scan("scan-1", ["  ", ""], "find issues")
