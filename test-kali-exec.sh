#!/bin/bash
# test-kali-exec.sh — ทดสอบว่า MCP สามารถ exec ใน Kali ได้จริง
# รันหลัง docker compose up แล้ว

echo "=== PentestAI — Kali Exec Test ==="
echo ""

# 1. ตรวจว่า kali container รันอยู่
echo "1. ตรวจ Kali container..."
if docker exec pentestai-kali echo "OK" 2>/dev/null; then
  echo "   ✅ Kali container พร้อมใช้งาน"
else
  echo "   ❌ ไม่สามารถเข้าถึง Kali container"
  exit 1
fi

# 2. ตรวจว่า tools มีอยู่จริง
echo ""
echo "2. ตรวจ tools ใน Kali..."
for tool in nmap nikto gobuster sqlmap whatweb dnsrecon; do
  if docker exec pentestai-kali which $tool > /dev/null 2>&1; then
    echo "   ✅ $tool"
  else
    echo "   ❌ $tool — not found"
  fi
done

# 3. ทดสอบ nmap จริงๆ บน scanme.nmap.org (target ที่อนุญาตสำหรับทดสอบ)
echo ""
echo "3. ทดสอบ nmap บน scanme.nmap.org (official test target)..."
docker exec pentestai-kali nmap -sV --open -T4 scanme.nmap.org -oX /tmp/test_nmap.xml 2>&1 | tail -5
echo "   (ถ้าเห็น open ports = nmap ทำงานได้จริง)"

# 4. ทดสอบ MCP /run endpoint โดยตรง
echo ""
echo "4. ทดสอบ MCP Server /run endpoint..."
MCP_SECRET="${MCP_SECRET:-internal-secret-change-me}"
RESPONSE=$(curl -sf -X POST http://localhost:3001/run \
  -H "Content-Type: application/json" \
  -H "x-mcp-secret: $MCP_SECRET" \
  -d '{"tool":"nmap","args":{"target":"127.0.0.1","flags":"-sV --open -T4"},"scanId":"test-123","jobId":"job-456"}' \
  2>/dev/null)

if echo "$RESPONSE" | grep -q "parsed"; then
  echo "   ✅ MCP รัน tool และส่งผลกลับสำเร็จ"
  echo "   Result: $(echo $RESPONSE | python3 -c 'import sys,json; d=json.load(sys.stdin); print(f\"port_count={d[\"parsed\"][\"port_count\"]}\")'  2>/dev/null)"
else
  echo "   ⚠️  Response: $RESPONSE"
fi

# 5. ดู logs จริง
echo ""
echo "5. MCP Server logs (5 บรรทัดล่าสุด):"
docker logs pentestai-mcp --tail 5

echo ""
echo "=== ทดสอบเสร็จ ==="
echo "เปิด http://localhost:3000 เพื่อใช้งาน"
