CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ไม่มีตาราง users แล้ว — แอปรันแบบ local เครื่องเดียวผ่าน Docker Desktop จึงไม่มีระบบ auth

CREATE TABLE IF NOT EXISTS scans (
  id UUID PRIMARY KEY,
  project_name TEXT NOT NULL,
  targets TEXT[] NOT NULL,
  scan_type TEXT NOT NULL,
  tools TEXT[],
  intensity TEXT DEFAULT 'normal',
  in_scope TEXT,
  out_scope TEXT,
  status TEXT DEFAULT 'queued',
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  agent_summary TEXT,
  -- AI provider/model + token usage ของ agentic scan (NULL สำหรับ classic scan)
  ai_provider TEXT,
  ai_model TEXT,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  total_tokens INTEGER,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ผลลัพธ์ดิบจากแต่ละ tool ที่รันใน Kali — ไม่มี severity/CVSS
CREATE TABLE IF NOT EXISTS scan_outputs (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  scan_id UUID REFERENCES scans(id) ON DELETE CASCADE,
  tool TEXT NOT NULL,
  target TEXT NOT NULL,
  raw_output TEXT,
  -- flags/parameters ที่ใช้จริงตอนรัน tool นี้ (ให้ประวัติ scan แสดงได้)
  flags TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ค่าตั้งค่าระดับแอป (single-row) — เก็บ AI provider/model ที่ user เลือกในหน้า Settings
-- แอปรันเครื่องเดียวจึงใช้ table แถวเดียวพอ ไม่ต้องผูกกับ user
CREATE TABLE IF NOT EXISTS app_settings (
  id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),
  ai_provider TEXT NOT NULL DEFAULT 'ollama',
  ai_model TEXT,
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- seed แถวเริ่มต้น
INSERT INTO app_settings (id, ai_provider, ai_model)
VALUES (TRUE, 'ollama', 'qwen2.5:3b')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS reports (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  scan_id UUID UNIQUE REFERENCES scans(id) ON DELETE CASCADE,
  content JSONB,
  generated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scan_outputs_scan ON scan_outputs(scan_id);
CREATE INDEX IF NOT EXISTS idx_scans_status      ON scans(status);
