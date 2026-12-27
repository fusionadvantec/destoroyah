"""
ทดสอบว่า target ที่ normalize แล้วเหลือแค่ scheme ต้องไม่เปิด allowlist ข้าม host
รัน: cd mcp-server-python && python -m pytest tests/ -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail  # noqa: E402


def test_normal_http_url_still_matches_registered_host():
    g = TargetGuardrail()
    g.register_scan("s1", ["http://scanme.nmap.org/path"])
    ok, reason = g.validate_target("s1", "scanme.nmap.org")
    assert ok, reason


def test_different_host_is_rejected():
    g = TargetGuardrail()
    g.register_scan("s1", ["scanme.nmap.org"])
    ok, _ = g.validate_target("s1", "evil.example")
    assert not ok


def test_single_slash_http_url_does_not_authorize_another_host():
    g = TargetGuardrail()
    g.register_scan("s1", ["http:/scanme.nmap.org"])
    assert g._sessions["s1"].allowed_targets == []
    ok, _ = g.validate_target("s1", "http:/evil.example")
    assert not ok


def test_ftp_url_does_not_authorize_another_host():
    g = TargetGuardrail()
    g.register_scan("s1", ["ftp://files.example.com"])
    assert g._sessions["s1"].allowed_targets == []
    ok, _ = g.validate_target("s1", "ftp://evil.example")
    assert not ok


def test_https_single_slash_url_does_not_authorize_another_host():
    g = TargetGuardrail()
    g.register_scan("s1", ["https:/scanme.nmap.org"])
    ok, _ = g.validate_target("s1", "https:/evil.example")
    assert not ok


def test_scheme_only_target_is_rejected_even_if_allowlist_contains_it():
    g = TargetGuardrail()
    g.register_scan("s1", ["scanme.nmap.org"])
    # จำลอง session เก่าที่เคยเก็บ token 'http:' ไว้ก่อนมีตัวกรอง
    g._sessions["s1"].allowed_targets.append("http:")
    ok, _ = g.validate_target("s1", "http:/evil.example")
    assert not ok


def test_ipv6_and_port_targets_still_match():
    g = TargetGuardrail()
    g.register_scan("s1", ["http://[::1]:8080/"])
    ok, reason = g.validate_target("s1", "[::1]")
    assert ok, reason
