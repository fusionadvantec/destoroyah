# tests/test_tool_params.py
"""
ทดสอบ build_flags — จุดสำคัญ: optional ที่ไม่ได้เลือกต้องถูกตัดทิ้ง ไม่ทำให้ command พัง
รัน: cd mcp-server-python && python -m pytest tests/ -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402
from tool_params import build_flags, all_tool_params, TOOL_PARAMS, flags_are_allowed  # noqa: E402


# ─── optional behavior: ไม่ได้เลือก = ตัดทิ้ง ────────────────
def test_no_params_produces_empty_flags():
    flags, applied, errors = build_flags("nmap", {})
    assert flags == ""
    assert applied == []
    assert errors == []


def test_none_params_produces_empty_flags():
    flags, applied, errors = build_flags("nmap", None)
    assert flags == ""
    assert errors == []


def test_empty_value_is_omitted_not_added_as_empty():
    # optional value ที่ส่งค่าว่าง -> ต้องไม่กลายเป็น "-p " เปล่าๆ
    flags, applied, errors = build_flags("nmap", {"-p": "", "-sV": False})
    assert flags == ""
    assert "-p" not in flags
    assert errors == []


def test_false_bool_is_omitted():
    flags, _, errors = build_flags("nmap", {"-sV": False, "-sC": False})
    assert flags == ""
    assert errors == []


# ─── boolean flags ───────────────────────────────────────────
def test_bool_true_adds_flag():
    flags, applied, errors = build_flags("nmap", {"-sV": True, "-sC": True})
    assert "-sV" in applied
    assert "-sC" in applied
    assert errors == []


def test_bool_accepts_string_true():
    flags, applied, _ = build_flags("nmap", {"-sV": "true"})
    assert "-sV" in applied


# ─── value params ────────────────────────────────────────────
def test_value_param_space_style():
    flags, applied, errors = build_flags("nmap", {"-p": "80,443"})
    assert applied == ["-p", "80,443"]
    assert flags == "-p 80,443"
    assert errors == []


def test_value_param_rejects_shell_metacharacters():
    # ; เป็น shell metacharacter -> ต้องถูกปฏิเสธ ไม่ประกอบเป็น flag
    flags, applied, errors = build_flags("nmap", {"-p": "80; rm -rf /"})
    assert flags == ""
    assert errors and "invalid characters" in errors[0]


# ─── enum params + styles ────────────────────────────────────
def test_enum_attached_style_nmap_timing():
    flags, applied, errors = build_flags("nmap", {"-T": "4"})
    assert applied == ["-T4"]
    assert errors == []


def test_enum_equals_style_sqlmap_level():
    flags, applied, errors = build_flags("sqlmap", {"--level": "3"})
    assert applied == ["--level=3"]
    assert errors == []


def test_enum_invalid_choice_reports_error():
    flags, applied, errors = build_flags("sqlmap", {"--level": "9"})
    assert flags == ""
    assert errors and "must be one of" in errors[0]


# ─── gobuster wordlist alias -> path ─────────────────────────
def test_gobuster_wordlist_maps_to_path():
    flags, applied, errors = build_flags("gobuster", {"wordlist": "common"})
    assert applied == ["-w", "/usr/share/dirb/wordlists/common.txt"]
    assert errors == []


def test_gobuster_wordlist_invalid_alias():
    flags, applied, errors = build_flags("gobuster", {"wordlist": "does-not-exist"})
    assert flags == ""
    assert errors


# ─── combined / ordering ─────────────────────────────────────
def test_combined_params_all_six_tools_run():
    # ทุก tool ต้อง build ได้โดยไม่ error เมื่อส่ง param ที่ถูกต้อง
    cases = {
        "nmap": {"-sV": True, "-p": "80,443", "-T": "3"},
        "nikto": {"-ssl": True, "-port": "443"},
        "gobuster": {"-x": "php,html", "-t": "10"},
        "sqlmap": {"--level": "2", "--dbs": True},
        "whatweb": {"-a": "3", "-v": True},
        "dnsrecon": {"-t": "std", "-a": True},
    }
    for tool, params in cases.items():
        flags, applied, errors = build_flags(tool, params)
        assert errors == [], f"{tool} unexpected errors: {errors}"
        assert applied, f"{tool} produced no flags"


def test_unknown_tool_reports_error():
    flags, applied, errors = build_flags("metasploit", {"-x": "1"})
    assert flags == ""
    assert errors


# ─── spec integrity ──────────────────────────────────────────
def test_all_six_tools_have_specs():
    assert set(TOOL_PARAMS.keys()) == {"nmap", "nikto", "gobuster", "sqlmap", "whatweb", "dnsrecon"}


# ─── flag allowlist: กันตัวเลือกที่ขยายเป้าหมาย ───────────────
INTENSITY_PRESETS = ["-sV --open -T1", "-sV --open -T3", "-sV -sC -A --open -T4"]


def test_intensity_presets_pass_allowlist():
    for flags in INTENSITY_PRESETS:
        ok, reason = flags_are_allowed("nmap", flags)
        assert ok, reason


def test_build_flags_output_always_passes_allowlist():
    cases = {
        "nmap": {"-sV": True, "-sC": True, "-A": True, "-O": True, "-Pn": True,
                 "--open": True, "-p": "1" * 100, "--top-ports": "9" * 100, "-T": "3"},
        "nikto": {"-ssl": True, "-nossl": True, "-port": "443", "-Tuning": "1234abc", "-maxtime": "120s"},
        "gobuster": {"-x": "php,html,txt", "-t": "10", "-s": "200,204,301,302",
                     "-k": True, "wordlist": "big"},
        "sqlmap": {"--level": "5", "--risk": "3", "-p": "id", "--technique": "BEUSTQ",
                   "--dbs": True, "--tables": True},
        "whatweb": {"-a": "3", "-v": True},
        "dnsrecon": {"-t": "axfr", "-a": True},
    }
    for tool, params in cases.items():
        flags, _applied, errors = build_flags(tool, params)
        assert errors == [], errors
        assert len(flags) <= 800
        ok, reason = flags_are_allowed(tool, flags)
        assert ok, f"{tool}: {reason} ({flags})"


def test_empty_flags_are_allowed():
    ok, reason = flags_are_allowed("nmap", "")
    assert ok, reason
    ok, reason = flags_are_allowed("nmap", None)
    assert ok, reason


def test_nmap_random_and_list_targets_are_rejected():
    for flags in ["-iR 1000", "-sV -iR 5", "-iL /etc/hosts", "--input-filename /etc/hosts",
                  "--random-targets 10", "--script=vuln", "-p --script"]:
        ok, _reason = flags_are_allowed("nmap", flags)
        assert not ok, flags


def test_value_that_looks_like_a_flag_is_rejected():
    ok, _reason = flags_are_allowed("sqlmap", "-p --os-shell")
    assert not ok


def test_gobuster_rejects_arbitrary_wordlist_path():
    ok, _reason = flags_are_allowed("gobuster", "-w /etc/passwd")
    assert not ok


def test_shell_metacharacters_in_flags_rejected():
    ok, _reason = flags_are_allowed("nmap", "-p 80;id")
    assert not ok


def test_every_param_has_required_fields():
    for tool, spec in all_tool_params().items():
        for p in spec:
            assert "name" in p and "flag" in p and "type" in p
            assert p["type"] in ("bool", "value", "enum")
            if p["type"] == "enum":
                assert p.get("choices"), f"{tool}.{p['name']} enum needs choices"
