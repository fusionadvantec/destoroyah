"""
Guardrail: host/prefix ต้องไม่ผ่านทั้งที่ normalize เหลือแค่ host
เพราะ nmap ตีความ /prefix เป็นการสแกนทั้งวง
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail, is_network_target  # noqa: E402


def test_bare_cidr_is_network_target():
    assert is_network_target("scanme.nmap.org/0")
    assert is_network_target("scanme.nmap.org/24")
    assert is_network_target("10.0.0.5/8")
    assert is_network_target("10.0.0.5/00")  # strtol อ่านเป็น 0


def test_single_host_and_url_are_not_network_targets():
    assert not is_network_target("scanme.nmap.org")
    assert not is_network_target("10.0.0.5")
    assert not is_network_target("http://scanme.nmap.org/admin")
    assert not is_network_target("http://example.com/item?id=1")
    # path ที่เป็นตัวเลขบน URL ไม่ใช่รูปแบบ CIDR ของ nmap (slash แรกอยู่ใน scheme)
    assert not is_network_target("http://example.com/24")


def test_registered_host_rejects_cidr_expansion():
    g = TargetGuardrail()
    g.register_scan("s1", ["scanme.nmap.org"])

    ok, _reason = g.validate_target("s1", "scanme.nmap.org")
    assert ok

    ok, reason = g.validate_target("s1", "scanme.nmap.org/0")
    assert not ok
    assert "network range" in reason

    ok, _reason = g.validate_target("s1", "scanme.nmap.org/24")
    assert not ok

    # host อื่นยังถูกปฏิเสธ
    ok, _reason = g.validate_target("s1", "evil.example")
    assert not ok
    ok, _reason = g.validate_target("s1", "scanme.nmap.org.evil.com")
    assert not ok


def test_url_on_registered_host_still_allowed():
    g = TargetGuardrail()
    g.register_scan("s1", ["http://example.com/app"])

    ok, reason = g.validate_target("s1", "http://example.com/item?id=1")
    assert ok, reason
    ok, reason = g.validate_target("s1", "example.com:443")
    assert ok, reason


def test_cidr_registered_as_target_is_not_executable():
    # ผู้ใช้ใส่ 10.0.0.0/24 — normalize เก็บแค่ 10.0.0.0
    # การยิงสตริงดิบกลับเข้า nmap ต้องไม่สแกนทั้ง /24
    g = TargetGuardrail()
    g.register_scan("s1", ["10.0.0.0/24"])
    ok, _reason = g.validate_target("s1", "10.0.0.0/24")
    assert not ok
    ok, _reason = g.validate_target("s1", "10.0.0.0")
    assert ok
