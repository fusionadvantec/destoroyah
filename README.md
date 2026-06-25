# PentestAI 🛡️ — Local AI Edition (Ollama CPU)

รัน AI บน PC ตัวเองฟรี 100% ไม่ต้องมี GPU ก็ได้

## Requirements

- Docker Desktop สำหรับ Windows (WSL2 backend)
- RAM 8GB+ (Ollama ใช้ ~3GB, เหลือให้ระบบ)
- Storage 5GB+ (สำหรับ model + containers)

---

## ติดตั้ง (2 ขั้นตอน)

```bash
# 1. เข้าโฟลเดอร์
cd pentestai-ollama

# 2. รัน (CPU mode — ทุกเครื่องรันได้)
docker compose up --build
```

ครั้งแรกใช้เวลา ~15-20 นาที (build Kali + download model ~2GB)

เปิดเว็บ: http://localhost:3000
Login: admin@pentestai.local / admin1234

---

## ถ้ามี Nvidia GPU และ nvidia-container-toolkit พร้อมแล้ว

```bash
# รันแบบ GPU (เร็วกว่า CPU ~5-10x)
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

---

## คำสั่งที่ใช้บ่อย

```bash
# หยุด
docker compose down

# reset ทุกอย่าง + ลบ model (ต้อง download ใหม่)
docker compose down -v

# ดู logs
docker compose logs -f backend
docker compose logs -f ollama

# ทดสอบ Ollama โดยตรง
curl http://localhost:11434/api/generate -d '{"model":"qwen2.5:3b","prompt":"Hello","stream":false}'

# เข้า Kali
docker exec -it pentestai-kali bash
```

---

## ⚠️ Legal Warning

ใช้กับ target ที่ได้รับอนุญาตเท่านั้น
ทดสอบได้กับ: scanme.nmap.org, localhost, เครื่องใน lab ตัวเอง
