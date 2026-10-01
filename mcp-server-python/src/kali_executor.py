# src/kali_executor.py
import json
import re
import docker
from docker.errors import NotFound, APIError

ALLOWED_TOOLS = {"nmap", "nikto", "gobuster", "sqlmap", "whatweb", "dnsrecon"}
KALI_CONTAINER_NAME = "pentestai-kali"


class KaliExecutionError(Exception):
    pass


def _validate_target_format(target: str) -> bool:
    if not isinstance(target, str) or len(target) > 500:
        return False
    for ch in [';', '|', '&', '`', '$', '(', ')', '<', '>', '!', '\n', '\r', "'", '"', '\\']:
        if ch in target:
            return False
    allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@')
    clean = target
    if clean.startswith('https://') or clean.startswith('http://'):
        clean = clean.split('://', 1)[1]
    return len(clean) > 0 and all(c in allowed for c in clean)


# charset ที่อนุญาตใน flags string — ใช้ whitelist ไม่ใช้ regex (ตาม CLAUDE.md)
# ครอบคลุมสิ่งที่ 6 tools ต้องใช้ (เช่น -p 80,443 / --level=3 / -w /path/list.txt)
# ไม่มี shell metacharacter ใดๆ (; | & ` $ ( ) < > ! quote backslash space-splitting ปลอดภัย)
_FLAGS_ALLOWED = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,-_:/="
)


def _validate_flags(flags: str) -> str:
    """คืน flags ถ้าปลอดภัย (อยู่ใน whitelist และไม่ยาวเกิน) ไม่งั้นคืน '' """
    if not flags:
        return ""
    if len(flags) <= 200 and all(c in _FLAGS_ALLOWED for c in flags):
        return flags
    return ""


# nmap/dnsrecon รับได้แค่ host — URL ทั้งก้อนจะถูก resolve เป็นชื่อ host แล้วพัง
# web tools ต้องการ scheme — hostname ล้วนทำให้ gobuster/sqlmap ออกทันที
_HOST_TOOLS = frozenset({"nmap", "dnsrecon"})
_URL_TOOLS = frozenset({"nikto", "gobuster", "sqlmap", "whatweb"})


def _split_scheme(target: str) -> tuple[str, str]:
    """คืน (scheme รวม :// ถ้ามี, ส่วนที่เหลือ) — เทียบ scheme แบบไม่สนตัวพิมพ์"""
    lower = target.lower()
    for scheme in ("https://", "http://"):
        if lower.startswith(scheme):
            return target[: len(scheme)], target[len(scheme) :]
    return "", target


def _strip_port(host: str) -> str:
    """ตัด :port ท้าย host ออก โดยไม่พังกรณี IPv6"""
    if host.startswith("["):
        end = host.find("]")
        return host[1:end] if end != -1 else host
    if host.count(":") == 1:
        left, right = host.rsplit(":", 1)
        if right.isdigit():
            return left
    return host


def _host_only(target: str) -> str:
    """เหลือแค่ host — ตัด scheme, path, query, fragment และ port"""
    _scheme, rest = _split_scheme(target.strip())
    rest = rest.split("?", 1)[0]
    rest = rest.split("#", 1)[0]
    hostport = rest.split("/", 1)[0]
    return _strip_port(hostport)


def _ensure_http_url(target: str) -> str:
    """ถ้าไม่มี scheme ให้เติม http:// — มีอยู่แล้วคงสตริงเดิม (รวม path/query)"""
    target = target.strip()
    scheme, _rest = _split_scheme(target)
    if scheme:
        return target
    return "http://" + target


def derive_tool_target(tool: str, target: str) -> str:
    """ปรับรูปแบบ target ให้ตรงกับ tool โดยไม่เปลี่ยน host ที่ user กำหนด

    ตัวอย่าง: https://example.com/admin
      nmap/dnsrecon -> example.com
      nikto/gobuster/sqlmap/whatweb -> https://example.com/admin
    hostname ล้วนอย่าง example.com จะถูกเติม http:// ให้เฉพาะ web tools
    """
    if not isinstance(target, str):
        return target
    if tool in _HOST_TOOLS:
        host = _host_only(target)
        return host or target
    if tool in _URL_TOOLS:
        return _ensure_http_url(target)
    return target


class KaliExecutor:
    def __init__(self, docker_host=None):
        self.client = docker.from_env() if not docker_host else docker.DockerClient(base_url=docker_host)

    def run_tool(self, tool: str, target: str, flags: str = "", scan_id: str = "default") -> dict:
        if tool not in ALLOWED_TOOLS:
            raise KaliExecutionError(f"Tool '{tool}' not allowed")

        if not _validate_target_format(target):
            raise KaliExecutionError(f"Invalid target format: {target}")

        # ส่งรูปแบบที่ tool รับได้เข้า Kali — ค่าที่คืนให้ caller ยังเป็น target เดิมของ user
        tool_target = derive_tool_target(tool, target)
        if not _validate_target_format(tool_target):
            raise KaliExecutionError(f"Invalid target format: {target}")

        safe_flags = _validate_flags(flags)

        try:
            container = self.client.containers.get(KALI_CONTAINER_NAME)
        except NotFound:
            raise KaliExecutionError(f"Kali container '{KALI_CONTAINER_NAME}' not found")

        if container.status != "running":
            raise KaliExecutionError(f"Kali container not running (status: {container.status})")

        # ส่ง target ตรงๆ ไม่ต้อง JSON wrap — run_tool.sh รับ positional args
        args_json = json.dumps({
            "target": tool_target,
            "flags": safe_flags,
            "scanId": scan_id
        })

        # demux=True = Python SDK จัดการ stream แยก stdout/stderr ให้เอง
        # ไม่มีปัญหา 8-byte docker header
        exit_code, (stdout, stderr) = container.exec_run(
            cmd=["bash", "/usr/local/bin/run_tool", tool, args_json],
            stdout=True,
            stderr=True,
            demux=True,
        )

        stdout_str = stdout.decode("utf-8", errors="replace") if stdout else ""
        stderr_str = stderr.decode("utf-8", errors="replace") if stderr else ""

        # log เพื่อ debug
        import logging
        logger = logging.getLogger("kali-executor")
        logger.info(f"[{tool}] exit={exit_code} stdout_len={len(stdout_str)} stderr={stderr_str[:200] if stderr_str else ''}")

        raw_output = stdout_str
        if stderr_str.strip() and stderr_str.strip() != "":
            raw_output += f"\n[stderr]\n{stderr_str}"

        return {
            "tool": tool,
            "target": target,
            "flags": safe_flags,
            "exit_code": exit_code,
            "raw_output": raw_output,
            "parsed": self._parse_output(tool, stdout_str),
        }

    def _parse_output(self, tool: str, raw: str) -> dict:
        try:
            if tool == "nmap":
                return self._parse_nmap(raw)
            if tool == "gobuster":
                return self._parse_gobuster(raw)
            return json.loads(raw)
        except Exception:
            return {"raw": raw[:2000], "parse_error": True}

    def _parse_nmap(self, xml: str) -> dict:
        ports = []
        pattern = re.compile(
            r'<port protocol="(\w+)" portid="(\d+)">.*?'
            r'<state state="open".*?'
            r'(?:<service name="([^"]*)"(?:[^>]*version="([^"]*)")?)?',
            re.DOTALL,
        )
        for m in pattern.finditer(xml):
            ports.append({
                "protocol": m.group(1),
                "port": int(m.group(2)),
                "service": m.group(3) or "unknown",
                "version": m.group(4) or "",
            })
        os_match = re.search(r'osmatch name="([^"]+)" accuracy="(\d+)"', xml)
        os_guess = {"name": os_match.group(1), "accuracy": int(os_match.group(2))} if os_match else None
        return {"open_ports": ports, "port_count": len(ports), "os_guess": os_guess}

    def _parse_gobuster(self, text: str) -> dict:
        found = []
        for line in text.splitlines():
            m = re.match(r"^(/\S+)\s+\(Status:\s*(\d+)\)", line)
            if m:
                found.append({"path": m.group(1), "status": int(m.group(2))})
        return {"found_paths": found, "count": len(found)}