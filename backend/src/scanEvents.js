// แจ้งความคืบหน้าของ scan ผ่าน Redis pub/sub
// ใช้สำหรับ UI realtime เท่านั้น — ผลลัพธ์จริงอยู่ใน PostgreSQL
// publish ที่ล้มเหลว (Redis หลุดระหว่างสแกน) ต้องไม่ทำให้ pipeline หยุด
// และต้องไม่เปลี่ยน status ที่บันทึกไว้แล้วจาก done กลับเป็น error

export function publishScanEvent(client, scanId, event, data) {
  const payload = JSON.stringify({ event, ...data });
  return Promise.resolve()
    .then(() => client.publish(`scan:${scanId}`, payload))
    .catch((err) => {
      console.error(
        `[redis] publish failed scan=${scanId} event=${event}: ${err?.message || err}`
      );
    });
}
