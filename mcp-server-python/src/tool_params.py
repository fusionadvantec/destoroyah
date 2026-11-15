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


# ความยาวรวมของ flag string ที่รับได้ — ต้องพอสำหรับทุก param ที่ spec อนุญาต
# (ค่าละไม่เกิน 100 ตัว) และต้องตรงกับเพดานใน run_tool.sh
_MAX_FLAGS_LEN = 800

# อักขระที่อนุญาตทั้งสตริง flags (ตัวคั่นคือ space) — ไม่มี shell metacharacter
_FLAGS_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,-_:/="
)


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


def flags_are_allowed(tool: str, flags: str) -> tuple[bool, str]:
    """ตรวจ flag string ว่าประกอบจาก spec ของ tool นั้นเท่านั้น

    ใช้กับทั้ง flags ที่ build_flags() สร้าง และ flags ดิบจาก caller เดิม
    (intensity preset / Claude Desktop) — กันตัวเลือกที่ขยายเป้าหมาย เช่น
    nmap -iR (สุ่ม host) หรือ -iL (อ่านรายการ host จากไฟล์)

    คืน (ok, reason). สตริงว่าง = ใช้ค่า default ของ tool ถือว่าผ่าน
    """
    if flags is None:
        return True, ""
    if not isinstance(flags, str):
        return False, "flags must be a string"
    flags = flags.strip()
    if flags == "":
        return True, ""
    if len(flags) > _MAX_FLAGS_LEN:
        return False, "flags too long"
    if any(c not in _FLAGS_CHARS for c in flags):
        return False, "flags contain invalid characters"

    spec = TOOL_PARAMS.get(tool)
    if not spec:
        return False, f"unknown tool: {tool}"

    bools: set[str] = set()
    # flag -> None (ค่าอะไรก็ได้ที่ปลอดภัย) | set (enum) | "wordlist"
    value_flags: dict[str, set[str] | str | None] = {}
    attached: list[tuple[str, set[str]]] = []
    equals: list[tuple[str, set[str] | None]] = []

    for p in spec:
        style = p.get("style", "space")
        flag = p["flag"]
        if style == "flag":
            bools.add(flag)
        elif style == "attached":
            attached.append((flag, set(p.get("choices", []))))
        elif style == "equals":
            choices = set(p["choices"]) if p["type"] == "enum" else None
            equals.append((flag + "=", choices))
        elif tool == "gobuster" and p["name"] == "wordlist":
            value_flags[flag] = "wordlist"
        elif p["type"] == "enum":
            value_flags[flag] = set(p.get("choices", []))
        else:
            value_flags[flag] = None

    tokens = flags.split(" ")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "":
            return False, "invalid spacing"
        if tok in bools:
            i += 1
            continue
        if tok in value_flags:
            if i + 1 >= len(tokens):
                return False, f"missing value for {tok}"
            val = tokens[i + 1]
            # ค่าที่ขึ้นต้นด้วย - จะกลายเป็นอีก flag ตอน shell word-split
            if val.startswith("-") or not _value_is_safe(val):
                return False, f"invalid value for {tok}"
            rule = value_flags[tok]
            if rule == "wordlist":
                if val not in _GOBUSTER_WORDLISTS.values():
                    return False, "wordlist path not allowed"
            elif isinstance(rule, set) and val not in rule:
                return False, f"invalid value for {tok}"
            i += 2
            continue
        matched = False
        for prefix, choices in attached:
            if tok.startswith(prefix) and tok[len(prefix):] in choices:
                matched = True
                break
        if not matched:
            for prefix, choices in equals:
                if tok.startswith(prefix):
                    val = tok[len(prefix):]
                    if not val or not _value_is_safe(val):
                        return False, f"invalid value in {tok}"
                    if choices is not None and val not in choices:
                        return False, f"invalid value in {tok}"
                    matched = True
                    break
        if not matched:
            return False, f"flag not allowed: {tok}"
        i += 1
    return True, ""


def _is_true(v) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)
