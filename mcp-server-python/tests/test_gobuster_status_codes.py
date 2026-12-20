"""
gobuster 3 ตั้ง -b 404 เป็นค่าเริ่มต้น และปฏิเสธเมื่อใช้คู่กับ -s
run_tool.sh ต้องล้าง blacklist เมื่อมี status codes ไม่เช่นนั้นสแกนไม่เริ่ม
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

RUN_TOOL = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "kali-tools", "run_tool.sh")
)


def test_run_tool_clears_gobuster_blacklist_when_status_codes_are_set():
    with open(RUN_TOOL, encoding="utf-8") as fh:
        script = fh.read()
    gobuster_block = script.split("gobuster)", 1)[1].split(";;", 1)[0]
    assert "GOBUSTER_BLACKLIST=(-b \"\")" in gobuster_block
    assert '"${GOBUSTER_BLACKLIST[@]}"' in gobuster_block
    assert '"$FLAGS" == *"-s"*' in gobuster_block


def test_gobuster_status_codes_require_empty_blacklist():
    gobuster = shutil.which("gobuster")
    if not gobuster:
        pytest.skip("gobuster is not installed")

    with tempfile.TemporaryDirectory() as tmp:
        wordlist = os.path.join(tmp, "wl.txt")
        with open(wordlist, "w", encoding="utf-8") as fh:
            fh.write("/\n")

        rejected = subprocess.run(
            [
                gobuster, "dir",
                "-u", "http://127.0.0.1",
                "-s", "200,204,301,302",
                "-w", wordlist,
                "-q", "--no-error",
            ],
            capture_output=True,
            text=True,
        )
        combined = (rejected.stdout or "") + (rejected.stderr or "")
        assert rejected.returncode != 0
        assert "status-codes-blacklist" in combined

        accepted = subprocess.run(
            [
                gobuster, "dir",
                "-u", "http://127.0.0.1",
                "-s", "200,204,301,302",
                "-w", wordlist,
                "-b", "",
                "-q", "--no-error",
            ],
            capture_output=True,
            text=True,
        )
        accepted_out = (accepted.stdout or "") + (accepted.stderr or "")
        assert "status-codes-blacklist" not in accepted_out
        assert "please set only one" not in accepted_out


def test_run_tool_gobuster_status_codes_are_not_rejected():
    if not shutil.which("gobuster"):
        pytest.skip("gobuster is not installed")

    with tempfile.TemporaryDirectory() as tmp:
        wordlist = os.path.join(tmp, "wl.txt")
        with open(wordlist, "w", encoding="utf-8") as fh:
            fh.write("/\n")

        proc = subprocess.run(
            [
                "bash",
                RUN_TOOL,
                "gobuster",
                json.dumps({
                    "target": "http://127.0.0.1",
                    "flags": f"-s 200,204,301,302 -w {wordlist}",
                    "scanId": "gobuster-status-codes",
                }),
            ],
            capture_output=True,
            text=True,
        )
        combined = (proc.stdout or "") + (proc.stderr or "")
        assert "please set only one" not in combined
        assert "status-codes-blacklist" not in combined
