"""ผล tool ต้องถูกส่งออกมาก่อน summary — backend จะได้เขียน DB แม้ summary จะค้างหรือพัง"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402

import providers  # noqa: E402
from ollama_agent import AIAgent, failed_job  # noqa: E402


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


class _Http:
    def get(self, path):
        assert path == "/tools"
        return _Resp({
            "tools": [
                {"name": "register_scan", "description": "register targets"},
                {"name": "nmap", "description": "scan ports"},
            ]
        })

    def post(self, path, json=None):
        if path == "/register_scan":
            return _Resp({"status": "registered"})
        assert path == "/call_tool"
        assert json["tool"] == "nmap"
        assert json["scan_id"] == "scan-1"
        assert json["target"] == "scanme.nmap.org"
        return _Resp({"raw_output": "80/tcp open http", "flags": "-sV"})


class _Message:
    def __init__(self, content):
        self.content = content


class _Completion:
    def __init__(self, content):
        self.choices = [type("Choice", (), {"message": _Message(content)})()]
        self.usage = None


def _install_client(monkeypatch, completions):
    class _Chat:
        def __init__(self):
            self.completions = completions

    class _Client:
        def __init__(self):
            self.chat = _Chat()

    monkeypatch.setattr(
        providers,
        "build_client",
        lambda provider, model: (_Client(), {
            "provider": "ollama",
            "label": "Ollama",
            "model": "qwen2.5:3b",
        }),
    )


def _agent():
    agent = AIAgent("http://bridge.invalid")
    agent.http = _Http()
    return agent


def test_progress_snapshot_includes_tool_output_before_summary(monkeypatch):
    events = []

    class _Completions:
        def __init__(self):
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return _Completion('{"tools":[{"name":"nmap","params":{}}]}')
            assert events, "summary started before any tool progress"
            finished = events[-1]["tool_calls"]
            assert [tc["tool"] for tc in finished] == ["register_scan", "nmap"]
            assert finished[-1]["result"]["raw_output"] == "80/tcp open http"
            # สำเนาตอน register ต้องไม่โตตาม tool ที่รันทีหลัง
            assert [tc["tool"] for tc in events[0]["tool_calls"]] == ["register_scan"]
            return _Completion("found port 80")

    _install_client(monkeypatch, _Completions())
    result = _agent().run_scan(
        "scan-1",
        ["scanme.nmap.org"],
        "ports",
        on_progress=events.append,
    )

    assert result["final_message"] == "found port 80"
    assert events[0]["tool_calls"][0]["tool"] == "register_scan"
    assert len(events[0]["tool_calls"]) == 1


def test_progress_is_already_reported_when_summary_raises(monkeypatch):
    events = []

    class _Completions:
        def __init__(self):
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return _Completion('{"tools":[{"name":"nmap","params":{}}]}')
            raise RuntimeError("summary timed out")

    _install_client(monkeypatch, _Completions())
    with pytest.raises(RuntimeError, match="summary timed out"):
        _agent().run_scan(
            "scan-1",
            ["scanme.nmap.org"],
            "ports",
            on_progress=events.append,
        )

    assert events[-1]["tool_calls"][-1]["result"]["raw_output"] == "80/tcp open http"


def test_failed_job_keeps_partial_tool_results():
    previous = {
        "status": "running",
        "result": {"tool_calls": [{"tool": "nmap", "result": {"raw_output": "80/tcp open"}}]},
    }
    failed = failed_job(previous, "summary timed out")
    assert failed["status"] == "error"
    assert failed["error"] == "summary timed out"
    assert failed["result"]["tool_calls"][0]["tool"] == "nmap"


def test_failed_job_without_progress_has_no_result():
    failed = failed_job({"status": "running"}, "plan failed")
    assert failed == {"status": "error", "error": "plan failed"}
