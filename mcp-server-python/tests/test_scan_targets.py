"""
ล็อกพฤติกรรมของ target ที่ user ส่งมา

- URL ที่มี query string (sqlmap) ต้องผ่าน format check และตรง allowlist ของ host เดิม
- host คนละตัวที่ซ่อนใน query/fragment ต้องถูกปฏิเสธ
- agentic scan ต้องรันแผนกับทุก target ที่ user กำหนด ไม่ใช่แค่ตัวแรก และไม่ใช้ target จากแผนของ AI
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail  # noqa: E402
from kali_executor import _TARGET_ALLOWED_CHARS, _validate_target_format  # noqa: E402
import ollama_agent  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUN_TOOL = os.path.join(ROOT, "kali-tools", "run_tool.sh")


def test_query_string_url_is_a_valid_target_format():
    url = "http://example.com/item?id=1&cat=2"
    assert _validate_target_format(url) is True
    assert _validate_target_format("http://example.com/page?id=1") is True
    assert _validate_target_format("https://example.com/search?q=a+b%20c") is True


def test_shell_metacharacters_still_rejected():
    for bad in [
        "http://example.com/item?id=1;id",
        "http://example.com/item?id=$(id)",
        "http://example.com/item?id=`id`",
        "http://example.com/a|b",
        "http://example.com/a\nb",
        'http://example.com/a"b',
        "http://example.com/a'b",
        "http://example.com/a\\b",
    ]:
        assert _validate_target_format(bad) is False, bad


def test_hostname_and_ipv6_still_valid():
    assert _validate_target_format("scanme.nmap.org") is True
    assert _validate_target_format("http://[::1]:8080/") is True


def test_run_tool_sh_uses_the_same_target_charset():
    script = open(RUN_TOOL, encoding="utf-8").read()
    assert _TARGET_ALLOWED_CHARS in script
    # & ต้องไม่อยู่ใน bad-set ของสคริปต์ ไม่งั้น query หลายพารามิเตอร์ถูกปฏิเสธก่อนถึง tool
    assert "bad = set(';|&" not in script


def _run_tool_validation(target: str) -> subprocess.CompletedProcess:
    import json
    args = json.dumps({"target": target, "flags": "", "scanId": "abc-123"})
    return subprocess.run(
        ["bash", RUN_TOOL, "nmap", args],
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_run_tool_sh_accepts_sqlmap_style_query_url():
    proc = _run_tool_validation("http://example.com/item?id=1&cat=2")
    assert "invalid target format" not in proc.stderr
    assert "target=http://example.com/item?id=1&cat=2" in proc.stderr


def test_run_tool_sh_rejects_shell_metacharacter():
    proc = _run_tool_validation("http://example.com/item?id=1;id")
    assert proc.returncode != 0
    assert "invalid target format" in proc.stderr


def test_guardrail_treats_query_as_same_host_and_blocks_other_hosts():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["example.com"])

    allowed = [
        "http://example.com/item?id=1",
        "http://example.com/item?id=1&cat=2",
        "http://example.com?id=1",
        "https://example.com:8443/a?x=1",
    ]
    for target in allowed:
        ok, reason = guard.validate_target("s1", target)
        assert ok, (target, reason)

    blocked = [
        "http://evil.com/item?id=1",
        "http://evil.com?next=http://example.com",
        "http://example.com.evil.com/item?id=1",
        "http://evil.com#example.com",
        "http://example.com@evil.com/item?id=1",
        "http://evil.com@example.com/item?id=1",
    ]
    for target in blocked:
        ok, _reason = guard.validate_target("s1", target)
        assert not ok, target


def test_agent_runs_plan_on_every_user_target_not_the_ai_target(monkeypatch):
    agent = ollama_agent.AIAgent()
    calls = []

    def fake_execute(tool_name, arguments):
        calls.append((tool_name, dict(arguments)))
        return {"raw_output": "ok", "flags": "-sV"}

    agent._execute_tool_call = fake_execute
    agent._get_tool_schemas = lambda: [
        {"name": "nmap", "description": "ports", "inputSchema": {}},
        {"name": "register_scan", "description": "reg", "inputSchema": {}},
    ]

    def fake_plan(client, model, catalog, valid_names, targets, objective):
        # แผนแอบระบุ target อื่น — ต้องไม่ถูกนำไปรัน
        return [{"name": "nmap", "params": {"-sV": True}, "target": "evil.example"}], {}

    agent._plan = fake_plan
    agent._summarize = lambda *a, **k: ("summary", {})
    monkeypatch.setattr(
        ollama_agent.providers,
        "build_client",
        lambda provider, model: (object(), {
            "provider": "ollama", "label": "Ollama", "model": "qwen2.5:3b",
        }),
    )

    result = agent.run_scan("scan-1", ["a.example", "b.example"], "find issues")

    assert result["status"] == "completed"
    scanned = [args["target"] for name, args in calls if name == "nmap"]
    assert scanned == ["a.example", "b.example"]
    assert all(args.get("target") != "evil.example" for _name, args in calls)
    reg = [args for name, args in calls if name == "register_scan"]
    assert reg == [{"scan_id": "scan-1", "targets": ["a.example", "b.example"]}]


def test_agent_rejects_empty_targets():
    agent = ollama_agent.AIAgent()
    with pytest.raises(ValueError):
        agent.run_scan("scan-1", [], "find issues")
