"""
ล็อกการแปลง target ต่อ tool

Quick Scan ส่ง target เดียวกันให้ทุก tool
- URL (เช่น https://example.com) ทำให้ nmap resolve ไม่เจอ
- hostname ล้วนทำให้ gobuster/sqlmap ปฏิเสธเพราะไม่มี scheme
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from kali_executor import (  # noqa: E402
    KaliExecutionError,
    KaliExecutor,
    derive_tool_target,
)


def test_host_tools_strip_url_to_hostname():
    assert derive_tool_target("nmap", "https://example.com/admin") == "example.com"
    assert derive_tool_target("nmap", "http://example.com:8443/path") == "example.com"
    assert derive_tool_target("nmap", "HTTP://Example.COM/a") == "Example.COM"
    assert derive_tool_target("dnsrecon", "https://example.com/a") == "example.com"


def test_host_tools_keep_plain_host_and_ip():
    assert derive_tool_target("nmap", "scanme.nmap.org") == "scanme.nmap.org"
    assert derive_tool_target("nmap", "192.168.1.10") == "192.168.1.10"
    assert derive_tool_target("nmap", "192.168.1.10:8080") == "192.168.1.10"
    assert derive_tool_target("nmap", "http://[::1]:8080/") == "::1"


def test_web_tools_keep_url_and_add_scheme_when_missing():
    assert derive_tool_target("gobuster", "example.com") == "http://example.com"
    assert derive_tool_target("sqlmap", "example.com/item") == "http://example.com/item"
    assert derive_tool_target("nikto", "https://example.com/a") == "https://example.com/a"
    assert derive_tool_target("whatweb", "192.168.1.10") == "http://192.168.1.10"
    assert derive_tool_target("nikto", "http://[::1]:8080/") == "http://[::1]:8080/"


def test_host_only_drops_query_and_fragment_without_following_them():
    # query/fragment ไม่ใช่ host — ห้ามเอาค่าในนั้นไปสแกน
    assert derive_tool_target("nmap", "https://example.com/item?id=1&next=evil.com") == "example.com"
    assert derive_tool_target("nmap", "http://example.com#evil.com") == "example.com"
    assert derive_tool_target("sqlmap", "http://example.com/item?id=1") == "http://example.com/item?id=1"


class _Container:
    status = "running"

    def __init__(self, seen):
        self._seen = seen

    def exec_run(self, cmd, stdout, stderr, demux):
        self._seen["cmd"] = cmd
        self._seen["demux"] = demux
        return 0, (b"ok", b"")


def _executor(seen):
    executor = KaliExecutor.__new__(KaliExecutor)

    class _Containers:
        def get(self, name):
            seen["container"] = name
            return _Container(seen)

    executor.client = type("Client", (), {"containers": _Containers()})()
    return executor


def test_executor_sends_host_to_nmap_but_reports_original_target():
    seen = {}
    result = _executor(seen).run_tool(
        tool="nmap",
        target="https://example.com/admin",
        flags="-sV",
        scan_id="11111111-1111-1111-1111-111111111111",
    )
    payload = json.loads(seen["cmd"][3])
    assert seen["cmd"][:3] == ["bash", "/usr/local/bin/run_tool", "nmap"]
    assert payload["target"] == "example.com"
    assert payload["flags"] == "-sV"
    assert seen["demux"] is True
    assert result["target"] == "https://example.com/admin"
    assert result["raw_output"] == "ok"


def test_executor_adds_scheme_for_gobuster():
    seen = {}
    result = _executor(seen).run_tool(
        tool="gobuster",
        target="example.com",
        flags="",
        scan_id="abc",
    )
    payload = json.loads(seen["cmd"][3])
    assert payload["target"] == "http://example.com"
    assert result["target"] == "example.com"


def test_executor_rejects_invalid_target_before_exec():
    seen = {}
    with pytest.raises(KaliExecutionError):
        _executor(seen).run_tool(tool="nmap", target="example.com;id", flags="", scan_id="abc")
    assert "cmd" not in seen
