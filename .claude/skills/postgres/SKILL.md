# SKILL: PostgreSQL

**Trigger:** Modifying `postgres/init.sql`, changing the database schema, or working on migrations.

---

# Current Schema

The project intentionally stores only raw scan results.

Severity-related functionality has been completely removed.

```sql id="7tkqzv"
users
(
    id,
    email,
    password_hash,
    name,
    token
)

scans
(
    id,
    project_name,
    targets[],
    scan_type,
    tools[],
    intensity,
    in_scope,
    out_scope,
    status,
    agent_summary,
    started_at,
    completed_at
)

scan_outputs
(
    id,
    scan_id,
    tool,
    target,
    raw_output,
    created_at
)

reports
(
    id,
    scan_id UNIQUE,
    content JSONB,
    generated_at
)
```

---

# Removed Tables

The project no longer contains:

- `findings`

The following concepts have also been removed:

- severity
- CVSS
- risk ratings

If legacy SQL, migrations, or queries reference any of these, remove them instead of restoring the old schema.

---

# Schema Changes (Critical)

PostgreSQL stores both schema and credentials inside the persistent Docker volume.

Whenever either of the following changes:

- `postgres/init.sql`
- `DB_PASSWORD`

a container restart is **not sufficient**.

Always recreate the PostgreSQL volume.

```bash id="eh7vot"
docker compose down -v

docker compose up --build
```

---

## Common Symptoms

If the volume is not recreated after a schema or password change, common errors include:

```text id="9u0fbe"
password authentication failed for user "pentestai"
```

or

```text id="bywk6o"
relation "scan_outputs" does not exist
```

These usually indicate that the old PostgreSQL volume is still being used.

---

# Default Administrator

Default credentials:

| Field | Value |
|------|-------|
| Email | `admin@pentestai.local` |
| Password | `admin1234` |

---

# SHA-256 Password Hash

PostgreSQL 16 requires the input to be explicitly cast to `bytea`.

Correct:

```sql id="sm7vnp"
encode(
    sha256('admin1234'::bytea),
    'hex'
)
```

Incorrect:

```sql id="xz1ue4"
encode(
    sha256('admin1234'),
    'hex'
)
```

The second form generates an error.

---

# Connection String

The standard connection string is:

```text id="wvwg3b"
postgresql://pentestai:${DB_PASSWORD}@postgres:5432/pentestai
```

In `docker-compose.yml`, use a fallback value:

```text id="e15wod"
${DB_PASSWORD:-pentestai_secret}
```

This allows the project to start successfully even when a `.env` file has not yet been created.

---

# Existing Indexes

Current indexes:

```sql id="f4pcji"
CREATE INDEX idx_scan_outputs_scan
ON scan_outputs(scan_id);

CREATE INDEX idx_scans_status
ON scans(status);
```

---

# Performance Recommendations

If performance begins to degrade with large numbers of scans, consider adding indexes such as:

```sql id="hzjoxv"
CREATE INDEX idx_scan_outputs_tool
ON scan_outputs(tool);

CREATE INDEX idx_scans_created_at
ON scans(created_at);
```

Only introduce additional indexes after verifying that they improve the workload.

Avoid adding unnecessary indexes, as they increase storage usage and write overhead.

---

# Do Not

- Do not recreate the `findings` table.
- Do not add severity, CVSS, or risk-rating columns.
- Do not modify the schema without recreating the PostgreSQL volume.
- Do not change `DB_PASSWORD` without running `docker compose down -v`.
- Do not remove the existing indexes without verifying the impact on query performance.
```