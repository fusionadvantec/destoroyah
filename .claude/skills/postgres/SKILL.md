# SKILL: PostgreSQL

Trigger: แก้ `postgres/init.sql` หรืองาน schema/migration

## Schema ปัจจุบัน (ไม่มี severity แล้ว)

```sql
users          (id, email, password_hash, name, token)
scans          (id, project_name, targets[], scan_type, tools[], intensity,
                 in_scope, out_scope, status, agent_summary, started_at, completed_at)
scan_outputs   (id, scan_id, tool, target, raw_output, created_at)   ← เก็บ raw output ตรงๆ
reports        (id, scan_id UNIQUE, content JSONB, generated_at)
```

**ไม่มี `findings` table แล้ว** — ถ้าเห็น migration หรือ query เก่าอ้างถึง `findings`, `severity`, `cvss` ให้รู้ว่าเป็นโค้ดเก่าก่อนตัด severity logic ออก ต้องลบทิ้ง

## ⚠️ กฎเหล็ก — ต้อง `down -v` ทุกครั้งที่แก้ schema

Postgres volume (`postgres_data`) เก็บ schema และ password เดิมไว้ข้าม restart
ถ้าแก้ `init.sql` หรือเปลี่ยน `DB_PASSWORD` ใน `.env` แล้ว **แค่ restart container ไม่พอ**

```bash
# ต้องทำแบบนี้เสมอเมื่อแก้ schema/password
docker compose down -v
docker compose up --build
```

ถ้าลืม `-v` จะเจอ error แบบนี้:
- `password authentication failed for user "pentestai"` (password ไม่ตรง)
- `relation "scan_outputs" does not exist` (schema เก่ายังอยู่)

## sha256 syntax สำหรับ default admin user

PostgreSQL 16 ต้อง cast เป็น `bytea` ก่อนใช้ `sha256()`:
```sql
-- ✅ ถูก
encode(sha256('admin1234'::bytea), 'hex')

-- ❌ ผิด — error ทันที
encode(sha256('admin1234'), 'hex')
```

Default admin: `admin@pentestai.local` / `admin1234`

## Connection string pattern

```
postgresql://pentestai:${DB_PASSWORD}@postgres:5432/pentestai
```
ใช้ `${DB_PASSWORD:-pentestai_secret}` เป็น fallback ใน docker-compose.yml — ถ้าไม่มี `.env` จะยังรันได้ด้วยค่า default

## Index ที่มีอยู่

```sql
idx_scan_outputs_scan  ON scan_outputs(scan_id)
idx_scans_status       ON scans(status)
```
ถ้า query ช้าตอน scan เยอะ พิจารณาเพิ่ม index บน `scan_outputs(tool)` หรือ `scans(created_at)`
