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
allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@?=%+')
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
# เพดานความยาวต้องไม่ต่ำกว่า tool_params._MAX_FLAGS_LEN
# flag ที่ไม่ผ่านต้องไม่ถูกทำให้ว่างแล้วไปรันต่อ (nmap จะตกไปใช้ default คนละชุด)
# และต้องปฏิเสธ flag ที่ขยายเป้าหมาย (-iR สุ่ม host, -iL อ่านไฟล์รายชื่อ)
FLAGS=$(echo "$ARGS" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    f = str(d.get('flags') or '')
except Exception:
    print('__INVALID_FLAGS__', end='')
    sys.exit(0)
allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,-_:/=')
banned = {'-iR', '-iL', '--random-targets', '--input-filename', '--script'}
if not f:
    print('', end='')
elif len(f) > 800 or any(c not in allowed for c in f):
    print('__INVALID_FLAGS__', end='')
else:
    bad = False
    for t in f.split(' '):
        if t == '' or t in banned or t.startswith('--script='):
            bad = True
            break
    print('__INVALID_FLAGS__' if bad else f, end='')
" 2>/dev/null || echo "__INVALID_FLAGS__")

if [ "$FLAGS" = "__INVALID_FLAGS__" ]; then
    echo '{"error":"invalid flags"}' >&2
    exit 1
fi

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
# `timeout` คืน 124 เมื่อครบเวลา; ทุก tool มี `|| true` อยู่แล้วจึง cat ผลบางส่วนที่ได้ออกมา
NET_TIMEOUT=180

# ── Run tools ─────────────────────────────────────────────
# หมายเหตุ: $FLAGS ต้องไม่ครอบด้วย quote — ให้ shell word-split เป็น token แยก
# ปลอดภัยเพราะ FLAGS ผ่าน whitelist มาแล้ว (ไม่มี metacharacter/ช่องว่างในค่า)
# optional param ที่ไม่ได้เลือก → FLAGS ว่าง → รัน command แบบ default ปกติ
case "$TOOL" in
    nmap)
        # host/prefixlen (example.com/0) คือการสแกนทั้งวง — normalize ฝั่ง guardrail
        # ตัด /prefix ทิ้งก่อนเทียบ จึงต้องกันซ้ำที่นี่ก่อนส่งให้ nmap
        NMAP_SCOPE=$(printf '%s' "$TARGET" | python3 -c "
import sys
t = sys.stdin.read().strip()
if '://' in t or '/' not in t:
    print('ok')
else:
    left, right = t.split('/', 1)
    print('bad' if left and right.isdigit() else 'ok')
" 2>/dev/null || echo "bad")
        if [ "$NMAP_SCOPE" != "ok" ]; then
            echo '{"error":"nmap network range is not allowed"}' >&2
            exit 1
        fi
        # ถ้า user/AI ไม่ระบุ flags เลย ใช้ default recon
        FLAGS="${FLAGS:--sV --open -T3}"
        timeout ${NET_TIMEOUT}s nmap $FLAGS "$TARGET" -oX "$OUTDIR/nmap.xml" 2>&1 || true
        cat "$OUTDIR/nmap.xml" 2>/dev/null || echo ""
        ;;
    nikto)
        timeout ${NET_TIMEOUT}s nikto -h "$TARGET" $FLAGS -Format json -output "$OUTDIR/nikto.json" 2>&1 || true
        cat "$OUTDIR/nikto.json" 2>/dev/null || echo '{"vulnerabilities":[]}'
        ;;
    gobuster)
        # gobuster บังคับต้องมี -w — ถ้า FLAGS ไม่มี ให้ใส่ wordlist เริ่มต้น
        if [[ "$FLAGS" != *"-w"* ]]; then
            FLAGS="$FLAGS -w /usr/share/dirb/wordlists/common.txt"
        fi
        timeout ${NET_TIMEOUT}s gobuster dir -u "$TARGET" $FLAGS -o "$OUTDIR/gobuster.txt" -q --no-error 2>&1 || true
        cat "$OUTDIR/gobuster.txt" 2>/dev/null || echo "no results"
        ;;
    sqlmap)
        # ไม่ hardcode --level/--risk แล้ว — ถ้าไม่ระบุ sqlmap ใช้ค่า default (level 1 risk 1)
        timeout ${NET_TIMEOUT}s sqlmap -u "$TARGET" --batch $FLAGS \
            --output-dir="$OUTDIR/sqlmap" --no-logging 2>&1 | tail -50 || true
        ;;
    whatweb)
        timeout ${NET_TIMEOUT}s whatweb "$TARGET" $FLAGS --log-json="$OUTDIR/whatweb.json" --quiet 2>&1 || true
        cat "$OUTDIR/whatweb.json" 2>/dev/null || echo '[]'
        ;;
    dnsrecon)
        timeout ${NET_TIMEOUT}s dnsrecon -d "$TARGET" $FLAGS -j "$OUTDIR/dnsrecon.json" 2>&1 || true
        cat "$OUTDIR/dnsrecon.json" 2>/dev/null || echo '[]'
        ;;
esac

rm -rf "$OUTDIR" 2>/dev/null || true