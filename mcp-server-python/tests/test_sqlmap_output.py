"""
sqlmap stdout คือผลลัพธ์ชุดเดียวที่ถูกเก็บ — ต้องไม่ถูกตัดเหลือ 50 บรรทัดท้าย
รัน: cd mcp-server-python && python -m pytest tests/test_sqlmap_output.py -v
"""
import json
import os
import stat
import subprocess

SCRIPT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "kali-tools", "run_tool.sh")
)


def test_sqlmap_stdout_keeps_lines_before_the_last_50(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()

    # GNU timeout interface: timeout <duration> <cmd> ...
    timeout_bin = bindir / "timeout"
    timeout_bin.write_text("#!/bin/sh\nshift\nexec \"$@\"\n")
    timeout_bin.chmod(timeout_bin.stat().st_mode | stat.S_IEXEC)

    lines = [f"LINE-{i:03d}" for i in range(1, 81)]
    sqlmap_bin = bindir / "sqlmap"
    sqlmap_bin.write_text(
        "#!/bin/sh\nprintf '%s\\n' " + " ".join(f"'{line}'" for line in lines) + "\n"
    )
    sqlmap_bin.chmod(sqlmap_bin.stat().st_mode | stat.S_IEXEC)

    args = json.dumps({
        "target": "http://example.com",
        "flags": "",
        "scanId": "sqlmap-keep-full",
    })
    env = os.environ.copy()
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")

    proc = subprocess.run(
        ["bash", SCRIPT, "sqlmap", args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert proc.returncode == 0, proc.stderr
    output = proc.stdout.splitlines()
    assert output[0] == "LINE-001"
    assert output[-1] == "LINE-080"
    assert len(output) == 80
