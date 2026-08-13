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

# ── Parse flags ───────────────────────────────────────────
FLAGS=$(echo "$ARGS" | python3 -c "
import sys, json, re
try:
    d = json.load(sys.stdin)
    f = str(d.get('flags',''))
    print(f if re.match(r'^[-a-zA-Z0-9. ]{0,100}$',f) else '', end='')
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
# `timeout` คืน 124 เมื่อครบเวลา; ทุก tool มี `|| true` อยู่แล้วจึง cat ผลบางส่วนที่ได้ออกมา
NET_TIMEOUT=180

# ── Run tools ─────────────────────────────────────────────
case "$TOOL" in
    nmap)
        FLAGS="${FLAGS:--sV --open -T3}"
        timeout ${NET_TIMEOUT}s nmap $FLAGS "$TARGET" -oX "$OUTDIR/nmap.xml" 2>&1 || true
        cat "$OUTDIR/nmap.xml" 2>/dev/null || echo ""
        ;;
    nikto)
        timeout ${NET_TIMEOUT}s nikto -h "$TARGET" -Format json -output "$OUTDIR/nikto.json" 2>&1 || true
        cat "$OUTDIR/nikto.json" 2>/dev/null || echo '{"vulnerabilities":[]}'
        ;;
    gobuster)
        WORDLIST="/usr/share/dirb/wordlists/common.txt"
        timeout ${NET_TIMEOUT}s gobuster dir -u "$TARGET" -w "$WORDLIST" -o "$OUTDIR/gobuster.txt" -q --no-error 2>&1 || true
        cat "$OUTDIR/gobuster.txt" 2>/dev/null || echo "no results"
        ;;
    sqlmap)
        timeout ${NET_TIMEOUT}s sqlmap -u "$TARGET" --batch --level=1 --risk=1 \
            --output-dir="$OUTDIR/sqlmap" --no-logging 2>&1 | tail -50 || true
        ;;
    whatweb)
        timeout ${NET_TIMEOUT}s whatweb "$TARGET" --log-json="$OUTDIR/whatweb.json" --quiet 2>&1 || true
        cat "$OUTDIR/whatweb.json" 2>/dev/null || echo '[]'
        ;;
    dnsrecon)
        timeout ${NET_TIMEOUT}s dnsrecon -d "$TARGET" -j "$OUTDIR/dnsrecon.json" 2>&1 || true
        cat "$OUTDIR/dnsrecon.json" 2>/dev/null || echo '[]'
        ;;
esac

rm -rf "$OUTDIR" 2>/dev/null || true