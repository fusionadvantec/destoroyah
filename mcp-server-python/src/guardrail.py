# src/guardrail.py
"""
Guardrail: target ต้องมาจาก user เท่านั้น — AI เปลี่ยน/เพิ่ม target เองไม่ได้

วิธีทำงาน:
1. ตอน user สร้าง scan → backend เรียก register_scan_targets() เก็บ allowlist
2. ทุกครั้งที่ AI เรียก tool → validate_target() เช็คว่า target อยู่ใน allowlist ไหม
3. ถ้าไม่อยู่ → ปฏิเสธทันที ไม่ส่งต่อไป Kali
"""
import re
import time
import ipaddress
from dataclasses import dataclass, field


@dataclass
class ScanSession:
    """หนึ่ง session ต่อหนึ่ง scan ที่ user สร้าง"""
    scan_id: str
    allowed_targets: list[str]
    created_at: float = field(default_factory=time.time)
    ttl_seconds: int = 3600  # session หมดอายุใน 1 ชม.

    def is_expired(self) -> bool:
        return (time.time() - self.created_at) > self.ttl_seconds


class TargetGuardrail:
    """
    In-memory registry ของ scan sessions และ target ที่อนุญาต
    Production ควรย้ายไป Redis เพื่อ persist ข้าม restart
    """

    def __init__(self):
        self._sessions: dict[str, ScanSession] = {}

    def register_scan(self, scan_id: str, targets: list[str]) -> None:
        """เรียกตอน user สร้าง scan ใหม่ — ล็อก target ที่อนุญาตไว้"""
        cleaned = [self._normalize(t) for t in targets]
        self._sessions[scan_id] = ScanSession(scan_id=scan_id, allowed_targets=cleaned)

    def validate_target(self, scan_id: str, target: str) -> tuple[bool, str]:
        """
        เช็คว่า target ที่ AI ขอ scan อยู่ใน allowlist ของ scan_id นี้ไหม
        return (is_allowed, reason)
        """
        session = self._sessions.get(scan_id)
        if session is None:
            return False, f"Unknown scan_id: {scan_id} — ต้อง register_scan ก่อน"

        if session.is_expired():
            return False, f"Scan session {scan_id} หมดอายุแล้ว (เกิน {session.ttl_seconds}s)"

        # host/prefix (เช่น example.com/0) ถูก normalize เหลือแค่ host แล้วจะตรง allowlist
        # แต่ nmap ยังได้รับสตริงดิบ และตีความ /prefix เป็นการสแกนทั้งวง — ต้องปฏิเสธก่อน
        if is_network_target(target):
            return False, (
                f"Target '{target}' เป็น network range (CIDR) — "
                f"อนุญาตเฉพาะ host เดี่ยวที่ตรง allowlist"
            )

        # เทียบแบบ normalized ทั้งสองฝั่ง — allowed_targets ถูก normalize ตอน register แล้ว
        # (ตัด http:// / :port / path ออก) จึงต้อง normalize target ขาเข้าด้วยให้ host ตรงกัน
        # เช่น 'http://scanme.nmap.org' -> 'scanme.nmap.org' ตรงกับ allowlist
        # หมายเหตุ: ยังเป็น exact host match — AI เปลี่ยน/เพิ่ม host เองไม่ได้ (guardrail ไม่อ่อนลง)
        normalized = self._normalize(target)

        for allowed in session.allowed_targets:
            if self._target_matches(normalized, allowed):
                return True, "ok"

        return False, (
            f"Target '{target}' ไม่อยู่ใน allowlist ของ scan นี้ "
            f"(อนุญาตเฉพาะ: {', '.join(session.allowed_targets)}). "
        )

    def _normalize(self, target: str) -> str:
        """ลบ http:// https:// path trailing slash และ :port ออก — เหลือแค่ host

        หมายเหตุ: การตัด port ออกไม่ได้ทำให้ AI เปลี่ยน host ได้ — host ยังต้องตรง
        allowlist อยู่ดี เป็นแค่การ normalize ให้ 'host:80' กับ 'host' ถือว่าตัวเดียวกัน
        """
        t = re.sub(r"^https?://", "", target.strip())
        t = t.split("/")[0]
        t = self._strip_port(t)
        return t.lower()

    def _strip_port(self, host: str) -> str:
        """ตัด :port ท้าย host ออก โดยไม่พังกรณี IPv6"""
        # IPv6 มี bracket: [::1]:80 -> ::1
        if host.startswith("["):
            end = host.find("]")
            return host[1:end] if end != -1 else host
        # host:port หรือ ipv4:port — ตัดเฉพาะ :digits ท้าย และเฉพาะเมื่อมี colon เดียว
        # (หลาย colon โดยไม่มี bracket = bare IPv6 ปล่อยไว้)
        if host.count(":") == 1:
            left, right = host.rsplit(":", 1)
            if right.isdigit():
                return left
        return host

    def _target_matches(self, target: str, allowed: str) -> bool:
        # exact host match เท่านั้น (ทั้งสองฝั่ง normalize มาแล้ว)
        # CIDR / wildcard ปิดไว้โดยตั้งใจ — ให้เข้มที่สุด: host ต้องตรง allowlist เป๊ะ
        if target == allowed:
            return True

        # # ลอง match แบบ CIDR (เช่น allowed = "10.0.0.0/24")
        # try:
        #     if "/" in allowed:
        #         network = ipaddress.ip_network(allowed, strict=False)
        #         ip = ipaddress.ip_address(target)
        #         if ip in network:
        #             return True
        # except ValueError:
        #     pass

        # ลอง match wildcard domain (เช่น allowed = "*.example.com")
        # if allowed.startswith("*."):
        #     domain_suffix = allowed[1:]  # ".example.com"
        #     if target.endswith(domain_suffix) or target == allowed[2:]:
        #         return True

        return False

    def cleanup_expired(self) -> int:
        """ลบ session ที่หมดอายุ — เรียกเป็น periodic job"""
        expired = [sid for sid, s in self._sessions.items() if s.is_expired()]
        for sid in expired:
            del self._sessions[sid]
        return len(expired)


def is_network_target(target: str) -> bool:
    """True เมื่อ target เป็น host/prefixlen ที่ nmap สแกนเป็นทั้งเครือข่าย

    การ normalize ตัดท่อนหลัง '/' ทิ้งก่อนเทียบ allowlist ดังนั้น 'example.com/0'
    จะกลายเป็น 'example.com' แล้วผ่านทั้งที่ nmap สแกนทุกที่อยู่
    URL ที่มี scheme (http://host/path) ไม่ใช่รูปแบบ CIDR ของ nmap — ไม่ถือว่าใช่
    """
    if not isinstance(target, str):
        return False
    t = target.strip()
    if "://" in t or "/" not in t:
        return False
    left, right = t.split("/", 1)
    return bool(left) and right.isdigit()


# Singleton instance ใช้ร่วมกันทั้งโปรเซส
guardrail = TargetGuardrail()
