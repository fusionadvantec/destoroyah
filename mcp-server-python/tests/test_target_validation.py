"""
Target format validation — query strings must reach sqlmap, shell metacharacters must not.

The new-scan UI tells users to enter sqlmap targets as
``http://example.com/item?id=1``. Both the Python executor and run_tool.sh
have to accept that shape, and still reject command separators.
"""
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from kali_executor import _validate_target_format  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUN_TOOL = os.path.join(ROOT, "kali-tools", "run_tool.sh")


def test_documented_sqlmap_url_is_allowed():
    # exact shape shown in the new-scan form and the kali skill
    assert _validate_target_format("http://example.com/item?id=1")
    assert _validate_target_format("http://example.com/page?id=1&name=a%20b")
    assert _validate_target_format("https://example.com/search?q=test+1")


def test_plain_host_and_url_still_allowed():
    assert _validate_target_format("scanme.nmap.org")
    assert _validate_target_format("192.168.1.10")
    assert _validate_target_format("http://scanme.nmap.org")
    assert _validate_target_format("http://example.com:8080/admin")


def test_shell_metacharacters_rejected():
    blocked = [
        "http://example.com/;id",
        "http://example.com/|id",
        "http://example.com/$(id)",
        "http://example.com/`id`",
        'http://example.com/"id"',
        "http://example.com/'id'",
        "example.com;rm",
        "example.com`id`",
        "example.com$(id)",
        "http://example.com/\\id",
        "example.com\nid",
    ]
    for target in blocked:
        assert not _validate_target_format(target), target


def test_overlong_target_rejected():
    assert not _validate_target_format("a" * 501)


def _run_tool(target: str) -> subprocess.CompletedProcess:
    args = json.dumps({"target": target, "flags": "", "scanId": "abc-def"})
    return subprocess.run(
        ["bash", RUN_TOOL, "sqlmap", args],
        capture_output=True,
        text=True,
        timeout=20,
    )


@pytest.mark.skipif(not os.path.exists(RUN_TOOL), reason="run_tool.sh not present")
def test_run_tool_sh_accepts_query_string():
    # validation runs before the tool binary; a missing sqlmap is not a format error
    result = _run_tool("http://example.com/page?id=1&x=2")
    assert result.returncode == 0, result.stderr
    assert "invalid target format" not in result.stderr


@pytest.mark.skipif(not os.path.exists(RUN_TOOL), reason="run_tool.sh not present")
def test_run_tool_sh_rejects_shell_metacharacters():
    result = _run_tool("http://example.com/;id")
    assert result.returncode != 0
    assert "invalid target format" in result.stderr
