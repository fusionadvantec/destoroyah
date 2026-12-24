# tests/test_guardrail_empty_host.py
"""
target ที่ไม่มี host ต้องไม่ยุบ allowlist เป็นสตริงว่าง
รัน: cd mcp-server-python && python -m pytest tests/ -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail  # noqa: E402


EMPTY_HOST_TARGETS = [
    "/admin",
    "/scanme.nmap.org",
    "//scanme.nmap.org",
    "http:///scanme.nmap.org",
    "https:///evil.example",
    "http://",
    "https://",
    "http://[]",
]


def test_normalize_empty_host_targets_become_empty():
    g = TargetGuardrail()
    for target in EMPTY_HOST_TARGETS:
        assert g._normalize(target) == "", target


def test_register_drops_empty_host_targets():
    g = TargetGuardrail()
    g.register_scan("scan-empty", ["/admin", "//scanme.nmap.org", "http:///scanme.nmap.org"])
    assert g._sessions["scan-empty"].allowed_targets == []


def test_empty_host_registration_cannot_authorize_another_empty_host_target():
    g = TargetGuardrail()
    g.register_scan("scan-empty", ["/admin"])

    allowed, reason = g.validate_target("scan-empty", "/evil")
    assert allowed is False
    assert reason

    allowed, _ = g.validate_target("scan-empty", "//evil.example")
    assert allowed is False

    allowed, _ = g.validate_target("scan-empty", "http:///evil.example")
    assert allowed is False


def test_protocol_relative_registration_cannot_authorize_a_different_host():
    g = TargetGuardrail()
    g.register_scan("scan-rel", ["//scanme.nmap.org"])

    allowed, _ = g.validate_target("scan-rel", "//evil.example")
    assert allowed is False

    allowed, _ = g.validate_target("scan-rel", "http:///evil.example")
    assert allowed is False


def test_normal_host_registration_still_allows_same_host_and_rejects_others():
    g = TargetGuardrail()
    g.register_scan("scan-ok", ["https://scanme.nmap.org/path"])

    allowed, _ = g.validate_target("scan-ok", "scanme.nmap.org")
    assert allowed is True

    allowed, _ = g.validate_target("scan-ok", "http://scanme.nmap.org:8080/")
    assert allowed is True

    allowed, _ = g.validate_target("scan-ok", "evil.example")
    assert allowed is False

    allowed, _ = g.validate_target("scan-ok", "/admin")
    assert allowed is False
