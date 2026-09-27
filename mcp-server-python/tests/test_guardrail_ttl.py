"""
TTL ของ guardrail ต้องเลื่อนทุกครั้งที่ target ผ่าน
ไม่งั้น classic scan ที่รันนานกว่า 1 ชม. (หลาย target * หลาย tool) จะถูกปฏิเสธกลางทาง
รัน: cd mcp-server-python && python -m pytest tests/test_guardrail_ttl.py -v
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guardrail import TargetGuardrail  # noqa: E402


def test_long_running_scan_stays_allowed_when_each_gap_is_under_ttl():
    """จำลอง 6 tools * 4 targets โดยแต่ละครั้งห่างกัน 700 วินาที (รวมเกิน 1 ชม.)"""
    guard = TargetGuardrail()
    targets = ["h1.example", "h2.example", "h3.example", "h4.example"]
    guard.register_scan("scan-1", targets)
    session = guard._sessions["scan-1"]

    for step in range(len(targets) * 6):
        host = targets[step % len(targets)]
        ok, reason = guard.validate_target("scan-1", host)
        assert ok, f"step {step} rejected: {reason}"
        # เวลาผ่านไปหลัง validate — ถ้ารีเซ็ตแล้ว อายุจะเหลือแค่ช่วงนี้ ไม่สะสมตั้งแต่ตอน register
        session.created_at -= 700

    assert 24 * 700 > session.ttl_seconds


def test_idle_session_still_expires():
    guard = TargetGuardrail()
    guard.register_scan("scan-1", ["scanme.nmap.org"])
    guard._sessions["scan-1"].created_at = time.time() - 3601

    ok, reason = guard.validate_target("scan-1", "scanme.nmap.org")

    assert ok is False
    assert "หมดอายุ" in reason


def test_rejected_target_does_not_extend_session():
    guard = TargetGuardrail()
    guard.register_scan("scan-1", ["scanme.nmap.org"])
    session = guard._sessions["scan-1"]
    session.created_at = time.time() - 3500
    frozen = session.created_at

    ok, _reason = guard.validate_target("scan-1", "evil.example")

    assert ok is False
    assert session.created_at == frozen


def test_successful_validation_resets_the_clock():
    guard = TargetGuardrail()
    guard.register_scan("scan-1", ["scanme.nmap.org"])
    session = guard._sessions["scan-1"]
    session.created_at = time.time() - 3500

    ok, reason = guard.validate_target("scan-1", "http://scanme.nmap.org/path")

    assert ok, reason
    assert time.time() - session.created_at < 5
