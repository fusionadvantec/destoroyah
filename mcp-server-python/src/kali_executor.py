# src/kali_executor.py
import json
import re

from guardrail import is_network_target
from tool_params import flags_are_allowed

ALLOWED_TOOLS = {"nmap", "nikto", "gobuster", "sqlmap", "whatweb", "dnsrecon"}
KALI_CONTAINER_NAME = "pentestai-kali"


class KaliExecutionError(Exception):
    pass


def _validate_target_format(target: str) -> bool:
    if not isinstance(target, str) or len(target) > 500:
        return False
    # '&' ยังห้าม — เป็น shell metacharacter ถ้า target หลุดไปแบบไม่ใส่ quote
    # query string ที่รองรับคือ ? = % + (เช่น http://example.com/item?id=1)
    for ch in [';', '|', '&', '`', '$', '(', ')', '<', '>', '!', '\n', '\r', "'", '"', '\\']:
        if ch in target:
            return False
    allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@?=%+')
    clean = target
    if clean.startswith('https://') or clean.startswith('http://'):
        clean = clean.split('://', 1)[1]
    return len(clean) > 0 and all(c in allowed for c in clean)


def _validate_flags(tool: str, flags: str) -> str:
    """คืน flags ถ้าตรง spec ของ tool นั้น

    ถ้าไม่ผ่าน ต้องโยน error — ห้ามคืนสตริงว่างแล้วให้ tool รันด้วยค่า default
    เพราะผู้ใช้/AI จะได้ผลสแกนคนละชุดกับที่ขอ โดยไม่มีสัญญาณว่า flag ถูกทิ้ง
    """
    if not flags:
        return ""
    ok, reason = flags_are_allowed(tool, flags)
    if not ok:
        raise KaliExecutionError(f"Invalid flags for {tool}: {reason}")
    return flags


class KaliExecutor:
    def __init__(self, docker_host=None):
        # import ตอนใช้จริง เพื่อให้ทดสอบตัว validate ได้โดยไม่ต้องมี docker SDK
        import docker
        self.client = docker.from_env() if not docker_host else docker.DockerClient(base_url=docker_host)

    def run_tool(self, tool: str, target: str, flags: str = "", scan_id: str = "default") -> dict:
        if tool not in ALLOWED_TOOLS:
            raise KaliExecutionError(f"Tool '{tool}' not allowed")

        if not _validate_target_format(target):
            raise KaliExecutionError(f"Invalid target format: {target}")

        # กัน host/prefix ที่ guardrail มองเป็น host เดียว แต่ nmap สแกนทั้งวง
        if is_network_target(target):
            raise KaliExecutionError(
                f"Invalid target format: network range is not allowed ({target})"
            )

        safe_flags = _validate_flags(tool, flags)

        try:
            from docker.errors import NotFound
            container = self.client.containers.get(KALI_CONTAINER_NAME)
        except NotFound:
            raise KaliExecutionError(f"Kali container '{KALI_CONTAINER_NAME}' not found")

        if container.status != "running":
            raise KaliExecutionError(f"Kali container not running (status: {container.status})")

        # ส่ง target ตรงๆ ไม่ต้อง JSON wrap — run_tool.sh รับ positional args
        args_json = json.dumps({
            "target": target,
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