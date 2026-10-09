"""
ไฟล์รายงานที่ไม่มีอยู่ไม่ใช่ผลสแกนว่าไม่พบอะไร

nikto/gobuster/whatweb/dnsrecon เคยแต่งผลว่างตอน tool ล้มหรือถูก timeout ตัด
แล้วสคริปต์จบด้วย exit 0 — ผู้ใช้เห็นว่าสแกนเสร็จและไม่พบช่องโหว่
"""
import json
import os
import stat
import subprocess
import sys
from unittest.mock import MagicMock

import docker  # noqa: E402

docker.from_env = MagicMock(return_value=MagicMock())

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from fastapi.testclient import TestClient  # noqa: E402

import http_bridge  # noqa: E402

SCRIPT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "kali-tools", "run_tool.sh")
)


def _exe(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _env_with(bindir):
    env = os.environ.copy()
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
    return env


def _run(bindir, tool, scan_id, target="scanme.nmap.org"):
    args = json.dumps({"target": target, "flags": "", "scanId": scan_id})
    return subprocess.run(
        ["bash", SCRIPT, tool, args],
        capture_output=True,
        text=True,
        env=_env_with(bindir),
        check=False,
    )


def _timeout_passthrough(bindir):
    _exe(bindir / "timeout", "#!/bin/sh\nshift\nexec \"$@\"\n")


def test_nikto_failure_is_not_an_empty_vulnerability_report(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _timeout_passthrough(bindir)
    _exe(bindir / "nikto", "#!/bin/sh\necho 'still scanning'\nexit 1\n")

    proc = _run(bindir, "nikto", "nikto-fail", "http://scanme.nmap.org")

    assert proc.returncode == 1, proc.stderr
    assert "INCOMPLETE" in proc.stdout
    assert proc.stdout.splitlines()[0].startswith("[run_tool] INCOMPLETE tool=nikto exit=1")
    assert '{"vulnerabilities":[]}' not in proc.stdout
    assert "still scanning" in proc.stdout


def test_nikto_timeout_is_not_an_empty_vulnerability_report(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _exe(bindir / "timeout", "#!/bin/sh\nexit 124\n")
    _exe(bindir / "nikto", "#!/bin/sh\necho 'should not run'\nexit 0\n")

    proc = _run(bindir, "nikto", "nikto-timeout", "http://scanme.nmap.org")

    assert proc.returncode == 124, proc.stderr
    assert "exit=124" in proc.stdout
    assert "INCOMPLETE" in proc.stdout
    assert '{"vulnerabilities":[]}' not in proc.stdout
    assert "should not run" not in proc.stdout


def test_nikto_real_empty_report_is_preserved(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _timeout_passthrough(bindir)
    _exe(
        bindir / "nikto",
        "#!/bin/sh\n"
        "prev=\n"
        "for a in \"$@\"; do\n"
        "  if [ \"$prev\" = \"-output\" ]; then printf '%s\\n' '{\"vulnerabilities\":[]}' > \"$a\"; fi\n"
        "  prev=$a\n"
        "done\n"
        "echo 'nikto done'\n"
        "exit 0\n",
    )

    proc = _run(bindir, "nikto", "nikto-empty-real", "http://scanme.nmap.org")

    assert proc.returncode == 0, proc.stderr
    assert "INCOMPLETE" not in proc.stdout
    assert '{"vulnerabilities":[]}' in proc.stdout
    assert "nikto done" in proc.stdout


def test_gobuster_failure_is_not_no_results(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _timeout_passthrough(bindir)
    _exe(bindir / "gobuster", "#!/bin/sh\necho 'wordlist error'\nexit 1\n")

    proc = _run(bindir, "gobuster", "gobuster-fail", "http://scanme.nmap.org")

    assert proc.returncode == 1, proc.stderr
    assert "INCOMPLETE" in proc.stdout
    assert "no results" not in proc.stdout
    assert "wordlist error" in proc.stdout


def test_whatweb_failure_is_not_an_empty_array(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _timeout_passthrough(bindir)
    _exe(bindir / "whatweb", "#!/bin/sh\necho 'connection refused'\nexit 1\n")

    proc = _run(bindir, "whatweb", "whatweb-fail", "http://scanme.nmap.org")

    assert proc.returncode == 1, proc.stderr
    assert "INCOMPLETE" in proc.stdout
    assert "[]" not in proc.stdout
    assert "connection refused" in proc.stdout


def test_whatweb_real_report_is_preserved(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _timeout_passthrough(bindir)
    _exe(
        bindir / "whatweb",
        "#!/bin/sh\n"
        "for a in \"$@\"; do\n"
        "  case \"$a\" in\n"
        "    --log-json=*) printf '%s\\n' '[{\"name\":\"Apache\"}]' > \"${a#--log-json=}\" ;;\n"
        "  esac\n"
        "done\n"
        "exit 0\n",
    )

    proc = _run(bindir, "whatweb", "whatweb-ok", "http://scanme.nmap.org")

    assert proc.returncode == 0, proc.stderr
    assert "INCOMPLETE" not in proc.stdout
    assert '"Apache"' in proc.stdout


def test_dnsrecon_failure_is_not_an_empty_array(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _timeout_passthrough(bindir)
    _exe(bindir / "dnsrecon", "#!/bin/sh\necho 'zone transfer failed'\nexit 1\n")

    proc = _run(bindir, "dnsrecon", "dnsrecon-fail")

    assert proc.returncode == 1, proc.stderr
    assert "INCOMPLETE" in proc.stdout
    assert "[]" not in proc.stdout


def test_nmap_timeout_marks_incomplete(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _exe(bindir / "timeout", "#!/bin/sh\nexit 124\n")
    _exe(bindir / "nmap", "#!/bin/sh\nexit 0\n")

    proc = _run(bindir, "nmap", "nmap-timeout")

    assert proc.returncode == 124, proc.stderr
    assert "INCOMPLETE tool=nmap exit=124" in proc.stdout


def test_nonzero_exit_is_not_recorded_as_monitor_success(monkeypatch):
    def fake_run_tool(tool, target, flags="", scan_id="default"):
        return {
            "tool": tool,
            "target": target,
            "flags": flags,
            "exit_code": 124,
            "raw_output": "[run_tool] INCOMPLETE tool=nikto exit=124\nstill scanning\n",
            "parsed": {},
        }

    monkeypatch.setattr(http_bridge.executor, "run_tool", fake_run_tool)
    http_bridge.guardrail.register_scan("incomplete-1", ["scanme.nmap.org"])

    client = TestClient(http_bridge.app)
    resp = client.post(
        "/call_tool",
        json={"tool": "nikto", "scan_id": "incomplete-1", "target": "http://scanme.nmap.org"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "INCOMPLETE" in body["raw_output"]
    assert body["exit_code"] == 124

    monitor = client.get("/monitor").json()["commands"]
    assert monitor[0]["status"] == "error"
    assert monitor[0]["error"] == "tool exit 124"
