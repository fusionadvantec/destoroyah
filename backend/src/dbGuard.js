// กัน process ล้มเมื่อ PostgreSQL ตัด connection ของ client ที่ว่างอยู่ใน pool

// node-pg ส่ง event "error" บน Pool เมื่อ client ที่ idle หลุด
// (container postgres restart, Docker network ขาด, backend ถูก terminate)
// ถ้าไม่มี listener Node จะโยน Unhandled 'error' event แล้วปิด process
// pipeline ที่กำลังเขียน scan_outputs ตายไปด้วย และแถว scans ค้างสถานะ running
export function attachPoolErrorHandler(pool) {
  pool.on("error", (err) => {
    console.error("[db] idle client error:", err?.message || err);
  });
}
