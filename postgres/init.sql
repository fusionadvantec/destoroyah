CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS users (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  name TEXT,
  token TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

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
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ผลลัพธ์ดิบจากแต่ละ tool ที่รันใน Kali — ไม่มี severity/CVSS
CREATE TABLE IF NOT EXISTS scan_outputs (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  scan_id UUID REFERENCES scans(id) ON DELETE CASCADE,
  tool TEXT NOT NULL,
  target TEXT NOT NULL,
  raw_output TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reports (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  scan_id UUID UNIQUE REFERENCES scans(id) ON DELETE CASCADE,
  content JSONB,
  generated_at TIMESTAMPTZ DEFAULT NOW()
);

-- default admin (password: admin1234)
INSERT INTO users (email, password_hash, name)
VALUES (
  'admin@pentestai.local',
  encode(sha256('admin1234'::bytea), 'hex'),
  'Admin'
) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS idx_scan_outputs_scan ON scan_outputs(scan_id);
CREATE INDEX IF NOT EXISTS idx_scans_status      ON scans(status);
