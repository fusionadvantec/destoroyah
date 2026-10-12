"""
flags ที่ส่งเข้า Kali ต้องเป็นพารามิเตอร์ของ tool นั้นเท่านั้น
ห้ามมี positional argument (hostname/URL) ปนมา — nmap/whatweb จะสแกน host นั้นเพิ่ม
โดยไม่ผ่าน guardrail

รัน: cd mcp-server-python && python -m pytest tests/test_flag_validation.py -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402

from tool_params import (  # noqa: E402
    FLAGS_ALLOWED,
    FLAGS_MAX_LEN,
    TOOL_PARAMS,
    FlagValidationError,
    build_flags,
    normalize_flag_string,
)


# flags ที่ backend ส่งเมื่อ user ไม่ได้เลือก param เอง (scans.js buildToolArgs)
_NMAP_INTENSITY = (
    "-sV --open -T1",
    "-sV --open -T3",
    "-sV -sC -A --open -T4",
)


def test_empty_flags_stay_empty():
    assert normalize_flag_string("nmap", "") == ""
    assert normalize_flag_string("nmap", None) == ""
    assert normalize_flag_string("nmap", "   ") == ""


def test_classic_nmap_intensity_flags_are_allowed():
    for flags in _NMAP_INTENSITY:
        assert normalize_flag_string("nmap", flags) == flags


def test_build_flags_output_is_allowed_for_every_tool():
    samples = {
        "nmap": {"-sV": True, "-sC": True, "-A": True, "-O": True, "-Pn": True,
                 "--open": True, "-p": "80,443", "--top-ports": "100", "-T": "3"},
        "nikto": {"-ssl": True, "-port": "443", "-Tuning": "1234abc", "-maxtime": "120s"},
        "gobuster": {"-x": "php,html", "-t": "10", "-s": "200,301", "-k": True,
                     "wordlist": "common"},
        "sqlmap": {"--level": "5", "--risk": "3", "-p": "id", "--technique": "BEUSTQ",
                   "--dbs": True, "--tables": True},
        "whatweb": {"-a": "3", "-v": True},
        "dnsrecon": {"-t": "axfr", "-a": True},
    }
    assert set(samples) == set(TOOL_PARAMS)
    for tool, params in samples.items():
        flags, _applied, errors = build_flags(tool, params)
        assert errors == [], errors
        assert normalize_flag_string(tool, flags) == flags


def test_long_but_valid_flags_are_not_silently_dropped():
    # เดิม _validate_flags คืน "" เมื่อยาวเกิน 200 แล้ว tool รันด้วยค่า default
    ports = "80," * 30  # 90 ตัวอักษร — ผ่าน value whitelist
    flags, _applied, errors = build_flags("nmap", {
        "-sV": True, "-sC": True, "-A": True, "-O": True, "-Pn": True, "--open": True,
        "-p": ports, "--top-ports": "1" * 80, "-T": "4",
    })
    assert errors == []
    assert len(flags) > 200
    assert len(flags) <= FLAGS_MAX_LEN
    assert normalize_flag_string("nmap", flags) == flags


def test_extra_hostname_is_rejected():
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "-sV example.com")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "-sV -p 80 example.com")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("whatweb", "http://evil.com")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("whatweb", "-a 3 http://evil.com")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("gobuster", "-u http://evil.com")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nikto", "-h evil.com")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("dnsrecon", "-d other.com")


def test_shell_metacharacters_and_unknown_flags_are_rejected():
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "-sV;id")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "--script=default")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "-T9")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "-p")
    with pytest.raises(FlagValidationError):
        normalize_flag_string("gobuster", "-w /etc/passwd")


def test_flags_over_max_length_are_rejected():
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", "-sV " + ("A" * FLAGS_MAX_LEN))


def test_non_string_flags_are_rejected():
    with pytest.raises(FlagValidationError):
        normalize_flag_string("nmap", ["-sV"])


def test_flag_charset_matches_run_tool_shell():
    shell = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,-_:/= ")
    assert FLAGS_ALLOWED == shell
