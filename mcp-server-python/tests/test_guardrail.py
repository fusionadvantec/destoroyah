# tests/test_guardrail.py
"""
ทดสอบ target allowlist — scheme ต้องถูกตัดได้แม้ผู้ใช้พิมพ์ HTTP:// หรือ HTTPS://
รัน: cd mcp-server-python && python -m pytest tests/ -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail  # noqa: E402


def test_normalize_strips_uppercase_http_scheme():
    g = TargetGuardrail()
    assert g._normalize("HTTP://scanme.nmap.org") == "scanme.nmap.org"
    assert g._normalize("HTTPS://scanme.nmap.org") == "scanme.nmap.org"
    assert g._normalize("Http://ScanMe.Nmap.Org/path") == "scanme.nmap.org"


def test_normalize_still_strips_lowercase_scheme_and_port():
    g = TargetGuardrail()
    assert g._normalize("http://scanme.nmap.org") == "scanme.nmap.org"
    assert g._normalize("https://scanme.nmap.org:8443/admin") == "scanme.nmap.org"


def test_uppercase_scheme_does_not_collapse_allowlist_to_scheme_token():
    g = TargetGuardrail()
    g.register_scan("scan-1", ["HTTP://scanme.nmap.org"])
    assert g._sessions["scan-1"].allowed_targets == ["scanme.nmap.org"]


def test_uppercase_scheme_cannot_authorize_a_different_host():
    g = TargetGuardrail()
    g.register_scan("scan-1", ["HTTP://scanme.nmap.org"])

    allowed, _ = g.validate_target("scan-1", "HTTP://scanme.nmap.org")
    assert allowed is True

    allowed, _ = g.validate_target("scan-1", "scanme.nmap.org")
    assert allowed is True

    allowed, reason = g.validate_target("scan-1", "HTTP://evil.example")
    assert allowed is False
    assert "evil.example" in reason

    allowed, _ = g.validate_target("scan-1", "HTTPS://evil.example")
    assert allowed is False


def test_lowercase_registration_still_rejects_other_hosts():
    g = TargetGuardrail()
    g.register_scan("scan-2", ["https://good.example"])
    allowed, _ = g.validate_target("scan-2", "https://evil.example")
    assert allowed is False
    allowed, _ = g.validate_target("scan-2", "good.example")
    assert allowed is True
