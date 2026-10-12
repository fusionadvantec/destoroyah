# src/tool_params.py
"""
Structured parameter spec สำหรับ 6 tools — เป็น single source of truth เดียว
ใช้ร่วมกันทั้ง Manual Scan (user เลือก param) และ AI Scan (AI เลือก param)

หลักการสำคัญ (ตาม CLAUDE.md):
- ไม่ใช้ regex validate — ใช้ character whitelist (ปลอดภัย/คาดเดาได้กว่า)
- optional param ที่ไม่ได้กำหนด → ตัดทิ้ง ไม่ใส่ flag เปล่า ไม่ทำให้ command พัง
- build_flags() คืน string ของ flags ที่ validate แล้ว พร้อมส่งให้ run_tool.sh

param spec แต่ละตัว:
  name        ชื่อ param (key ที่ frontend/AI ส่งมา)
  flag        flag จริงที่ใส่ใน command เช่น "-sV", "-p", "--level"
  type        "bool" | "value" | "enum"
  required    True/False
  style       วิธีประกอบ flag กับ value:
                "flag"     -> แค่ flag เดี่ยว (bool)            เช่น -sV
                "space"    -> flag เว้นวรรค value               เช่น -p 80,443
                "attached" -> flag ติด value                    เช่น -T3
                "equals"   -> flag=value                         เช่น --level=3
  choices     รายการค่าที่ยอมรับ (เฉพาะ type=enum)
  description คำอธิบายภาษาไทย (ให้ UI แสดง)
  placeholder ตัวอย่างค่า (ให้ UI แสดงใน input)
"""

# charset ที่อนุญาตใน "ค่า" ของ param — ไม่มี shell metacharacter ใดๆ
# ครอบคลุมสิ่งที่ 6 tools ต้องใช้: ตัวเลข ตัวอักษร . , - _ : / =
_VALUE_ALLOWED = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,-_:/="
)


def _value_is_safe(value: str) -> bool:
    """ค่าต้องไม่ว่าง ไม่ยาวเกิน และมีแต่อักขระใน whitelist (ห้ามเว้นวรรค)"""
    if not isinstance(value, str):
        return False
    value = value.strip()
    if not value or len(value) > 100:
        return False
    return all(c in _VALUE_ALLOWED for c in value)


# ─── Parameter definitions ต่อ tool ──────────────────────────
TOOL_PARAMS: dict[str, list[dict]] = {
    "nmap": [
        {"name": "-sV", "flag": "-sV", "type": "bool", "required": False, "style": "flag",
         "description": "ตรวจ service/version ของแต่ละพอร์ต"},
        {"name": "-sC", "flag": "-sC", "type": "bool", "required": False, "style": "flag",
         "description": "รัน NSE default scripts"},
        {"name": "-A", "flag": "-A", "type": "bool", "required": False, "style": "flag",
         "description": "โหมด aggressive (OS + version + scripts + traceroute)"},
        {"name": "-O", "flag": "-O", "type": "bool", "required": False, "style": "flag",
         "description": "ตรวจ OS detection"},
        {"name": "-Pn", "flag": "-Pn", "type": "bool", "required": False, "style": "flag",
         "description": "ข้าม host discovery (ถือว่า host online เสมอ)"},
        {"name": "--open", "flag": "--open", "type": "bool", "required": False, "style": "flag",
         "description": "แสดงเฉพาะพอร์ตที่เปิด"},
        {"name": "-p", "flag": "-p", "type": "value", "required": False, "style": "space",
         "description": "พอร์ตที่จะสแกน", "placeholder": "80,443 หรือ 1-1000"},
        {"name": "--top-ports", "flag": "--top-ports", "type": "value", "required": False, "style": "space",
         "description": "สแกนเฉพาะ N พอร์ตยอดนิยม", "placeholder": "100"},
        {"name": "-T", "flag": "-T", "type": "enum", "required": False, "style": "attached",
         "choices": ["0", "1", "2", "3", "4", "5"],
         "description": "timing template (0=ช้าสุด/เงียบ, 5=เร็วสุด/ดัง)"},
    ],
    "nikto": [
        {"name": "-ssl", "flag": "-ssl", "type": "bool", "required": False, "style": "flag",
         "description": "บังคับใช้ SSL/TLS"},
        {"name": "-nossl", "flag": "-nossl", "type": "bool", "required": False, "style": "flag",
         "description": "ปิดการใช้ SSL/TLS"},
        {"name": "-port", "flag": "-port", "type": "value", "required": False, "style": "space",
         "description": "พอร์ตของ web server", "placeholder": "80,443"},
        {"name": "-Tuning", "flag": "-Tuning", "type": "value", "required": False, "style": "space",
         "description": "เลือกประเภทการทดสอบ (Nikto tuning)", "placeholder": "1234abc"},
        {"name": "-maxtime", "flag": "-maxtime", "type": "value", "required": False, "style": "space",
         "description": "เวลาสูงสุดต่อการสแกน", "placeholder": "120s"},
    ],
    "gobuster": [
        {"name": "-x", "flag": "-x", "type": "value", "required": False, "style": "space",
         "description": "นามสกุลไฟล์ที่จะลอง", "placeholder": "php,html,txt"},
        {"name": "-t", "flag": "-t", "type": "value", "required": False, "style": "space",
         "description": "จำนวน threads", "placeholder": "10"},
        {"name": "-s", "flag": "-s", "type": "value", "required": False, "style": "space",
         "description": "status code ที่ถือว่าเจอ", "placeholder": "200,204,301,302"},
        {"name": "-k", "flag": "-k", "type": "bool", "required": False, "style": "flag",
         "description": "ข้ามการตรวจใบรับรอง TLS"},
        {"name": "wordlist", "flag": "-w", "type": "enum", "required": False, "style": "space",
         "choices": ["common", "big", "small"],
         "description": "เลือก wordlist (common=เริ่มต้น)"},
    ],
    "sqlmap": [
        {"name": "--level", "flag": "--level", "type": "enum", "required": False, "style": "equals",
         "choices": ["1", "2", "3", "4", "5"],
         "description": "ระดับความลึกของการทดสอบ (1-5)"},
        {"name": "--risk", "flag": "--risk", "type": "enum", "required": False, "style": "equals",
         "choices": ["1", "2", "3"],
         "description": "ระดับความเสี่ยงของ payload (1-3)"},
        {"name": "-p", "flag": "-p", "type": "value", "required": False, "style": "space",
         "description": "parameter ที่จะทดสอบ", "placeholder": "id"},
        {"name": "--technique", "flag": "--technique", "type": "value", "required": False, "style": "equals",
         "description": "เทคนิค SQLi ที่จะใช้", "placeholder": "BEUSTQ"},
        {"name": "--dbs", "flag": "--dbs", "type": "bool", "required": False, "style": "flag",
         "description": "enumerate รายชื่อฐานข้อมูล"},
        {"name": "--tables", "flag": "--tables", "type": "bool", "required": False, "style": "flag",
         "description": "enumerate รายชื่อตาราง"},
    ],
    "whatweb": [
        {"name": "-a", "flag": "-a", "type": "enum", "required": False, "style": "space",
         "choices": ["1", "3", "4"],
         "description": "ระดับความ aggressive (1=เบา, 3=ปานกลาง, 4=หนัก)"},
        {"name": "-v", "flag": "-v", "type": "bool", "required": False, "style": "flag",
         "description": "แสดงผลแบบละเอียด (verbose)"},
    ],
    "dnsrecon": [
        {"name": "-t", "flag": "-t", "type": "enum", "required": False, "style": "space",
         "choices": ["std", "brt", "axfr", "srv", "soa"],
         "description": "ประเภทการ recon (std=มาตรฐาน, axfr=zone transfer)"},
        {"name": "-a", "flag": "-a", "type": "bool", "required": False, "style": "flag",
         "description": "ลองทำ AXFR zone transfer"},
    ],
}

# gobuster wordlist alias -> path จริงใน Kali container
_GOBUSTER_WORDLISTS = {
    "common": "/usr/share/dirb/wordlists/common.txt",
    "big": "/usr/share/dirb/wordlists/big.txt",
    "small": "/usr/share/dirb/wordlists/small.txt",
}


def get_tool_params(tool: str) -> list[dict]:
    """คืน spec ของ tool (list ว่างถ้าไม่รู้จัก)"""
    return TOOL_PARAMS.get(tool, [])


def all_tool_params() -> dict[str, list[dict]]:
    """คืน spec ทั้งหมด — ให้ frontend/agent ดึงไปสร้าง UI / เลือก param"""
    return TOOL_PARAMS


def build_flags(tool: str, params: dict | None) -> tuple[str, list[str], list[str]]:
    """
    ประกอบ flag string จาก structured params ที่ validate แล้ว

    return (flag_string, applied, errors)
      flag_string : string พร้อมส่งให้ run_tool.sh (เช่น "-sV -p 80,443")
      applied     : list ของ token ที่ใส่จริง (ให้ UI/monitor แสดง)
      errors      : list ข้อความ error (param บังคับหายไป / ค่าไม่ถูกต้อง)

    กติกา:
    - optional ที่ไม่ได้ส่งมา หรือค่าว่าง/false → ข้าม ไม่ใส่อะไรเลย
    - bool: ใส่ flag เมื่อค่าเป็น true เท่านั้น
    - value: ใส่เมื่อค่าไม่ว่างและผ่าน whitelist
    - enum: ใส่เมื่อค่าอยู่ใน choices
    """
    spec = TOOL_PARAMS.get(tool)
    if spec is None:
        return "", [], [f"unknown tool: {tool}"]

    params = params or {}
    tokens: list[str] = []
    errors: list[str] = []

    for p in spec:
        name = p["name"]
        present = name in params
        raw = params.get(name)

        if p["type"] == "bool":
            if _is_true(raw):
                tokens.append(p["flag"])
            elif p.get("required"):
                errors.append(f"'{name}' is required")
            continue

        # value / enum
        if not present or raw is None or (isinstance(raw, str) and not raw.strip()):
            if p.get("required"):
                errors.append(f"'{name}' is required")
            # optional ที่ว่าง → ข้ามเงียบๆ (ตามสเปค: ห้ามใส่ flag เปล่า)
            continue

        value = str(raw).strip()

        # gobuster wordlist: แปลง alias -> path จริง
        if tool == "gobuster" and name == "wordlist":
            if value not in _GOBUSTER_WORDLISTS:
                errors.append(f"'{name}' must be one of {list(_GOBUSTER_WORDLISTS)}")
                continue
            value = _GOBUSTER_WORDLISTS[value]

        elif p["type"] == "enum":
            if value not in p.get("choices", []):
                errors.append(f"'{name}' must be one of {p.get('choices')}")
                continue

        if not _value_is_safe(value):
            errors.append(f"'{name}' has invalid characters")
            continue

        tokens.extend(_render(p, value))

    return " ".join(tokens), tokens, errors


def _render(p: dict, value: str) -> list[str]:
    """แปลง (spec, value) เป็น token ตาม style"""
    style = p.get("style", "space")
    flag = p["flag"]
    if style == "attached":
        return [f"{flag}{value}"]
    if style == "equals":
        return [f"{flag}={value}"]
    # default: space
    return [flag, value]


def _is_true(v) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)


# charset ของ flag string ทั้งก้อน — ต้องตรงกับ run_tool.sh
# (ค่าของ param ใช้ _VALUE_ALLOWED ซึ่งไม่มีช่องว่าง)
# ความยาวต้องพอสำหรับทุก param ที่ build_flags ประกอบได้ (ค่าละไม่เกิน 100 ตัวอักษร)
FLAGS_MAX_LEN = 1024
FLAGS_ALLOWED = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,-_:/= "
)


class FlagValidationError(ValueError):
    """flags มี token ที่ไม่ได้อยู่ใน spec ของ tool — ห้ามส่งต่อไป Kali"""


def normalize_flag_string(tool: str, flags: str | None) -> str:
    """ตรวจ flag string แล้วคืนรูปแบบที่ normalize แล้ว

    อนุญาตเฉพาะพารามิเตอร์ใน TOOL_PARAMS ของ tool นั้น
    token ที่ไม่ใช่ flag (เช่น hostname / URL ที่ AI แอบใส่มา) ถูกปฏิเสธ
    เพราะ run_tool.sh ส่ง $FLAGS แบบไม่ใส่ quote — nmap/whatweb จะสแกน
    positional argument เพิ่มโดยไม่ผ่าน guardrail

    flags ว่าง = ใช้ค่า default ของ tool (ไม่ถือว่าผิด)
    """
    if flags is None:
        return ""
    if not isinstance(flags, str):
        raise FlagValidationError("flags ต้องเป็นข้อความ")
    flags = flags.strip()
    if not flags:
        return ""
    if len(flags) > FLAGS_MAX_LEN or any(c not in FLAGS_ALLOWED for c in flags):
        raise FlagValidationError("flags มีตัวอักษรที่ไม่อนุญาตหรือยาวเกินกำหนด")

    spec = TOOL_PARAMS.get(tool)
    if not spec:
        raise FlagValidationError(f"ไม่รู้จัก tool: {tool}")

    tokens = flags.split()
    i = 0
    while i < len(tokens):
        consumed = _consume_flag_token(tool, spec, tokens, i)
        if consumed is None:
            raise FlagValidationError(
                "flags มีพารามิเตอร์ที่ไม่อนุญาต — ใส่ target เพิ่มใน flags ไม่ได้"
            )
        i = consumed
    return " ".join(tokens)


def _consume_flag_token(tool: str, spec: list[dict], tokens: list[str], i: int) -> int | None:
    """คืน index ถัดไปถ้า token นี้เป็น flag ที่รู้จัก ไม่งั้น None"""
    tok = tokens[i]

    for p in spec:
        if p.get("style") == "flag" and tok == p["flag"]:
            return i + 1

    for p in spec:
        if p.get("style") != "attached":
            continue
        flag = p["flag"]
        if tok.startswith(flag):
            rest = tok[len(flag):]
            if rest and rest in p.get("choices", []):
                return i + 1

    for p in spec:
        if p.get("style") != "equals":
            continue
        prefix = p["flag"] + "="
        if tok.startswith(prefix) and _param_value_ok(tool, p, tok[len(prefix):]):
            return i + 1

    for p in spec:
        if p.get("style", "space") != "space" or tok != p["flag"]:
            continue
        if i + 1 >= len(tokens):
            return None
        if not _param_value_ok(tool, p, tokens[i + 1]):
            return None
        return i + 2

    return None


def _param_value_ok(tool: str, spec: dict, value: str) -> bool:
    """ค่าที่ตามหลัง flag ต้องผ่าน whitelist และตรงชนิดของ param"""
    if not value or value.startswith("-"):
        return False
    if not _value_is_safe(value):
        return False
    # gobuster ส่ง path จริงมาแล้ว (ไม่ใช่ alias common/big/small)
    if tool == "gobuster" and spec["name"] == "wordlist":
        return value in _GOBUSTER_WORDLISTS.values()
    if spec["type"] == "enum":
        return value in spec.get("choices", [])
    return True
