# SKILL: Kali Linux Container

Trigger: แก้ไฟล์ใน `kali-tools/` หรืองาน tool execution script

## ไฟล์ในนี้

```
kali-tools/
├── Dockerfile      ติดตั้ง nmap, nikto, gobuster, sqlmap, whatweb, dnsrecon, dirb
└── run_tool.sh     entry point ที่ mcp-python เรียกผ่าน docker exec
```

## Dockerfile — ทำไมตัด seclists ออก

`seclists` package ใหญ่เกิน 1GB ไม่จำเป็นสำหรับ demo — ใช้ wordlist ที่มากับ `dirb` แทน:
```
/usr/share/dirb/wordlists/common.txt
```
ถ้าต้องการ wordlist ใหญ่กว่าสำหรับ production ค่อยเพิ่ม `seclists` กลับมาทีหลัง

## run_tool.sh — รับ args ยังไง

เรียกผ่าน `docker exec` แบบ array form (ไม่ผ่าน shell โดยตรง — ป้องกัน injection):
```python
container.exec_run(
    cmd=["bash", "/usr/local/bin/run_tool", tool_name, json_args_string],
    demux=True,
)
```

`json_args_string` เป็น JSON string: `{"target": "...", "flags": "...", "scanId": "..."}`

## ⚠️ Validation ต้องใช้ Python ไม่ใช่ shell regex

เคยเจอ bug `invalid target format` เพราะ `grep -E` บน Kali bash parse character class ผิด
**แก้ทุกครั้งที่แตะ validation logic ใน run_tool.sh ให้ใช้ Python inline เสมอ**:

```bash
VALID=$(echo "$TARGET" | python3 -c "
import sys
t = sys.stdin.read().strip()
bad = set(';|&\`\$()<>!\n\r' + chr(39) + chr(34) + chr(92))
allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@')
clean = t.replace('https://','').replace('http://','')
print('ok' if t and not any(c in bad for c in t) and all(c in allowed for c in clean) else 'invalid')
")
```

## Target format ต่างกันตาม tool

| Tool | ต้องการ format | ตัวอย่าง |
|---|---|---|
| nmap | hostname/IP ล้วน | `scanme.nmap.org` |
| dnsrecon | domain ล้วน | `scanme.nmap.org` |
| nikto | URL เต็ม | `http://scanme.nmap.org` |
| gobuster | URL เต็ม | `http://scanme.nmap.org` |
| sqlmap | URL เต็ม (มี parameter) | `http://example.com/page?id=1` |
| whatweb | URL เต็ม | `http://scanme.nmap.org` |

`run_tool.sh` แปลง target ให้อัตโนมัติด้วยตัวแปร `CLEAN_TARGET` (ไม่มี http) และ `URL_TARGET` (มี http เสมอ)

## Per-scan output isolation

ทุก scan ใช้ output dir แยกกัน ป้องกัน race condition เวลามีหลาย scan รันพร้อมกัน:
```bash
OUTDIR="/tmp/scan_${SCAN_ID}"
mkdir -p "$OUTDIR"
# ... รัน tool เขียนไป $OUTDIR ...
rm -rf "$OUTDIR"  # cleanup หลังจบ
```

## วิธียืนยันว่า tool รันจริง (ใช้ debug บ่อย)

```bash
docker exec -it pentestai-kali bash
watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"
```
ถ้าเห็น process จริง = ระบบทำงานถูกต้อง สังเกตว่า nmap/nikto ใช้เวลานาน (3-15 นาที) ต้องรอ

## Security

- `cap_add: NET_ADMIN, NET_RAW` — จำเป็นสำหรับ nmap raw socket scan
- `security_opt: no-new-privileges:true`
- network `scan-net` เป็น `internal: true` — Kali ออก internet ตรงไม่ได้ผ่าน network นี้ (แต่ต้องเช็คว่า scanme.nmap.org ยังเข้าถึงได้ผ่าน `pentestai-net` ที่ไม่ internal)
- ห้าม mount `/var/run/docker.sock` เข้า Kali container เด็ดขาด (mount เฉพาะที่ mcp-python เท่านั้น)
