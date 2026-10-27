"""
CIDR ต้องไม่ยุบเหลือ IP เดียวตอนเทียบ allowlist

nmap ตีความ 10.0.0.5/24 เป็นทั้งวง ไม่ใช่ host เดียว
ถ้ายอมให้ตรงกับ allowlist ของ 10.0.0.5 จะสแกน host ที่ user ไม่ได้ลงทะเบียน
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail  # noqa: E402
from kali_executor import _validate_target_format  # noqa: E402


def test_single_ip_still_allowed():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["10.0.0.5"])
    ok, _ = guard.validate_target("s1", "10.0.0.5")
    assert ok


def test_cidr_does_not_match_single_registered_ip():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["10.0.0.5"])
    for widened in ("10.0.0.5/32", "10.0.0.5/24", "10.0.0.5/8", "10.0.0.5/0"):
        ok, reason = guard.validate_target("s1", widened)
        assert ok is False, widened
        assert "allowlist" in reason


def test_ipv4_with_port_and_prefix_does_not_collapse():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["10.0.0.5"])
    ok, _ = guard.validate_target("s1", "10.0.0.5:80/24")
    assert ok is False


def test_user_registered_cidr_still_matches_itself():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["10.0.0.0/24"])
    ok, _ = guard.validate_target("s1", "10.0.0.0/24")
    assert ok
    # host เดี่ยวในวงไม่ถือว่าเป็น target เดียวกัน
    ok_host, _ = guard.validate_target("s1", "10.0.0.1")
    assert ok_host is False


def test_ipv6_prefix_does_not_match_bare_address():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["2001:db8::1"])
    ok, _ = guard.validate_target("s1", "2001:db8::1/32")
    assert ok is False
    ok_same, _ = guard.validate_target("s1", "2001:DB8::1")
    assert ok_same is True


def test_url_path_on_ip_still_matches_host():
    # มี scheme = path ของ URL ไม่ใช่ CIDR ของ nmap
    guard = TargetGuardrail()
    guard.register_scan("s1", ["10.0.0.5"])
    ok, _ = guard.validate_target("s1", "http://10.0.0.5/admin")
    assert ok


def test_hostname_port_and_path_still_match_host():
    guard = TargetGuardrail()
    guard.register_scan("s1", ["example.com"])
    ok_port, _ = guard.validate_target("s1", "example.com:443")
    ok_path, _ = guard.validate_target("s1", "https://example.com/admin")
    assert ok_port is True
    assert ok_path is True


def test_hostname_slash_digits_is_not_treated_as_ip_cidr():
    # nmap ไม่ขยาย hostname/mask — ยังเทียบที่ host ตามเดิม
    guard = TargetGuardrail()
    guard.register_scan("s1", ["example.com"])
    ok, _ = guard.validate_target("s1", "example.com/24")
    assert ok is True


def test_executor_charset_would_allow_the_widened_target():
    # guardrail คือจุดที่ต้องปฏิเสธ — whitelist ของ executor รับ / และตัวเลข
    assert _validate_target_format("10.0.0.5/24") is True
    assert _validate_target_format("10.0.0.5/0") is True
