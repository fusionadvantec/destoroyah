#!/bin/bash
# run_tool.sh — secure wrapper สำหรับ MCP server เรียกผ่าน docker exec
set -euo pipefail

TOOL="$1"
ARGS="$2"

# ── Whitelist tools ───────────────────────────────────────
ALLOWED="nmap nikto gobuster sqlmap whatweb dnsrecon"
if ! echo "$ALLOWED" | grep -qw "$TOOL"; then
    echo '{"error":"tool not allowed"}' >&2
    exit 1
fi

# ── Parse target จาก JSON ────────────────────────────────
TARGET=$(echo "$ARGS" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print(d.get('target',''), end='')
except:
    print('', end='')
" 2>/dev/null || echo "")

# ── Validate target — ใช้ Python แทน shell regex ─────────
VALID=$(echo "$TARGET" | python3 -c "
import sys
t = sys.stdin.read().strip()
bad = set(';|&\`\$()<>!\n\r\x27\x22\\\\')
allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@')
clean = t.replace('https://','').replace('http://','')
if t and not any(c in bad for c in t) and all(c in allowed for c in clean) and len(clean) > 0:
    print('ok')
else:
    print('invalid')
" 2>/dev/null || echo "invalid")

if [ "$VALID" != "ok" ]; then
    echo "{\"error\":\"invalid target format\", \"received\":\"$TARGET\"}" >&2
    exit 1
fi

# ── Parse flags — ใช้ character whitelist (ไม่ใช้ regex escaping) ─────────
# charset ต้องตรงกับ kali_executor._FLAGS_ALLOWED (ครอบคลุม -p 80,443 / --level=3 / -w /path)
FLAGS=$(echo "$ARGS" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    f = str(d.get('flags',''))
    allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,-_:/=')
    print(f if len(f) <= 200 and all(c in allowed for c in f) else '', end='')
except:
    print('', end='')
" 2>/dev/null || echo "")

# ── Per-scan output dir ───────────────────────────────────
SCAN_ID=$(echo "$ARGS" | python3 -c "
import sys, json, re
try:
    d = json.load(sys.stdin)
    sid = str(d.get('scanId','default'))
    print(sid if re.match(r'^[a-zA-Z0-9\-]{1,40}$',sid) else 'default', end='')
except:
    print('default', end='')
" 2>/dev/null || echo "default")

OUTDIR="/tmp/scan_${SCAN_ID}"
mkdir -p "$OUTDIR"

echo "[run_tool] tool=$TOOL target=$TARGET flags=${FLAGS:-default}" >&2

# ── Hard time cap ต่อ 1 tool ──────────────────────────────
# ป้องกัน tool (โดยเฉพาะ nikto/gobuster/sqlmap) รันค้างไม่จบ จน agent httpx timeout
# แล้วทำให้ทั้ง agentic loop พัง — ต้องน้อยกว่า httpx timeout ฝั่ง agent (600s) มากๆ
# `timeout` คืน 124 เมื่อครบเวลา
NET_TIMEOUT=180

# รัน command แล้วเก็บ stdout + ไฟล์รายงาน
# ถ้าจบไม่สมบูรณ์หรือไม่มีไฟล์รายงาน ห้ามแต่งผลว่าง
# (เช่น {"vulnerabilities":[]} / [] / "no results") เพราะผู้ใช้จะอ่านว่าสแกนจบแล้วไม่พบอะไร
# บรรทัด INCOMPLETE อยู่ต้น output เพื่อไม่ให้ถูก slice 3000 ตัวอักษรฝั่ง bridge กลบทิ้ง
collect_report() {
    local tool="$1"
    local outfile="$2"
    shift 2
    local status=0
    local tool_out
    tool_out="$(timeout "${NET_TIMEOUT}s" "$@" 2>&1)" || status=$?
    if [ "$status" -ne 0 ]; then
        echo "[run_tool] INCOMPLETE tool=${tool} exit=${status} — การสแกนไม่จบ (124=หมดเวลา ${NET_TIMEOUT}s) ผลด้านล่างอาจไม่ครบ ห้ามตีความว่าไม่พบช่องโหว่"
    elif [ ! -f "$outfile" ]; then
        echo "[run_tool] INCOMPLETE tool=${tool} exit=0 — ไม่มีไฟล์รายงาน ห้ามตีความว่าไม่พบผลลัพธ์"
        status=2
    fi
    if [ -n "$tool_out" ]; then
        printf '%s\n' "$tool_out"
    fi
    if [ -f "$outfile" ]; then
        cat "$outfile"
    fi
    return "$status"
}

# ── Run tools ─────────────────────────────────────────────
# หมายเหตุ: $FLAGS ต้องไม่ครอบด้วย quote — ให้ shell word-split เป็น token แยก
# ปลอดภัยเพราะ FLAGS ผ่าน whitelist มาแล้ว (ไม่มี metacharacter/ช่องว่างในค่า)
# optional param ที่ไม่ได้เลือก → FLAGS ว่าง → รัน command แบบ default ปกติ
run_status=0
case "$TOOL" in
    nmap)
        # ถ้า user/AI ไม่ระบุ flags เลย ใช้ default recon
        FLAGS="${FLAGS:--sV --open -T3}"
        collect_report nmap "$OUTDIR/nmap.xml" \
            nmap $FLAGS "$TARGET" -oX "$OUTDIR/nmap.xml" || run_status=$?
        ;;
    nikto)
        collect_report nikto "$OUTDIR/nikto.json" \
            nikto -h "$TARGET" $FLAGS -Format json -output "$OUTDIR/nikto.json" || run_status=$?
        ;;
    gobuster)
        # gobuster บังคับต้องมี -w — ถ้า FLAGS ไม่มี ให้ใส่ wordlist เริ่มต้น
        if [[ "$FLAGS" != *"-w"* ]]; then
            FLAGS="$FLAGS -w /usr/share/dirb/wordlists/common.txt"
        fi
        collect_report gobuster "$OUTDIR/gobuster.txt" \
            gobuster dir -u "$TARGET" $FLAGS -o "$OUTDIR/gobuster.txt" -q --no-error || run_status=$?
        ;;
    sqlmap)
        # ไม่ hardcode --level/--risk แล้ว — ถ้าไม่ระบุ sqlmap ใช้ค่า default (level 1 risk 1)
        timeout ${NET_TIMEOUT}s sqlmap -u "$TARGET" --batch $FLAGS \
            --output-dir="$OUTDIR/sqlmap" --no-logging 2>&1 | tail -50 || true
        ;;
    whatweb)
        collect_report whatweb "$OUTDIR/whatweb.json" \
            whatweb "$TARGET" $FLAGS --log-json="$OUTDIR/whatweb.json" --quiet || run_status=$?
        ;;
    dnsrecon)
        collect_report dnsrecon "$OUTDIR/dnsrecon.json" \
            dnsrecon -d "$TARGET" $FLAGS -j "$OUTDIR/dnsrecon.json" || run_status=$?
        ;;
esac

rm -rf "$OUTDIR" 2>/dev/null || true
exit "$run_status"