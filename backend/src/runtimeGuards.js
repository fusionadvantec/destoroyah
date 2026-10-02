// กัน process ล้มเพราะ Redis หลุด และกัน scan ที่ค้างสถานะ running/queued หลัง backend รีสตาร์ท

// node-redis ส่ง event "error" เมื่อซ็อกเก็ตหลุด
// ถ้าไม่มี listener Node จะโยน Unhandled 'error' event แล้วปิด process
export function attachRedisErrorHandler(client, name) {
  client.on("error", (err) => {
    console.error(`[redis] ${name} error:`, err?.message || err);
  });
}

// pipeline รันใน process นี้เท่านั้น — ถ้า process ตายกลางทาง ไม่มีใครมาอัปเดตแถวนี้ต่อ
// queued/running ที่ยังเหลือตอนบูตจึงเป็นงานที่ถูกทิ้ง ไม่ใช่งานที่กำลังรันอยู่
export const ABANDONED_SCAN_SQL =
  "UPDATE scans SET status='error' WHERE status IN ('queued', 'running')";

export async function markAbandonedScans(db) {
  const result = await db.query(ABANDONED_SCAN_SQL);
  const count = result.rowCount || 0;
  if (count > 0) {
    console.log(`[db] scans UPDATE status=error count=${count} (abandoned queued/running after restart)`);
  }
  return count;
}
