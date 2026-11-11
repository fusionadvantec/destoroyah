# SKILL: Kali Linux Container

**Trigger:** Modifying files under `kali-tools/` or working on tool execution, container configuration, or scan execution scripts.

---

# Directory Structure

```
kali-tools/
├── Dockerfile
│   Installs:
│     - nmap
│     - nikto
│     - gobuster
│     - sqlmap
│     - whatweb
│     - dnsrecon
│     - dirb
│
└── run_tool.sh
    Entry point executed by mcp-server-python through Docker SDK.
```

---

# Dockerfile

## Why SecLists Was Removed

The `SecLists` package exceeds **1 GB** and is unnecessary for the demo environment.

Instead, the project uses the built-in DirB wordlist:

```text
/usr/share/dirb/wordlists/common.txt
```

If a larger wordlist is needed for a production deployment, `SecLists` can be added back later.

Do not restore it unless explicitly requested.

---

# Tool Execution

`run_tool.sh` is executed through Docker SDK using the array form of `docker exec`.

This intentionally avoids invoking a shell directly and significantly reduces command injection risks.

Example:

```python
container.exec_run(
    cmd=[
        "bash",
        "/usr/local/bin/run_tool",
        tool_name,
        json_args_string,
    ],
    demux=True,
)
```

The second argument is a JSON string similar to:

```json
{
  "target": "...",
  "flags": "...",
  "scanId": "..."
}
```

---

# Validation (Critical)

Do **not** use shell regular expressions for target validation.

Previous implementations using `grep -E` produced inconsistent behavior on Kali Bash and resulted in errors such as:

```text
invalid target format
```

Validation must always be performed using inline Python.

Example:

```bash
VALID=$(echo "$TARGET" | python3 -c "
import sys
t = sys.stdin.read().strip()

bad = set(';|`\$()<>!\n\r' + chr(39) + chr(34) + chr(92))
allowed = set(
'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_:/[]@?=&%+'
)

clean = (
    t.replace('https://','')
     .replace('http://','')
)

print(
    'ok'
    if t
    and not any(c in bad for c in t)
    and all(c in allowed for c in clean)
    else 'invalid'
)
")
```

Whenever modifying validation logic, preserve this approach.

---

# Target Formats

Each tool expects a different target format.

| Tool | Expected Target | Example |
|------|-----------------|---------|
| nmap | Hostname or IP | `scanme.nmap.org` |
| dnsrecon | Domain name | `scanme.nmap.org` |
| nikto | Full URL | `http://scanme.nmap.org` |
| gobuster | Full URL | `http://scanme.nmap.org` |
| sqlmap | URL including query parameters | `http://example.com/page?id=1` |
| whatweb | Full URL | `http://scanme.nmap.org` |

`run_tool.sh` automatically prepares two variables:

| Variable | Description |
|----------|-------------|
| `CLEAN_TARGET` | Target without `http://` or `https://` |
| `URL_TARGET` | Target guaranteed to include a protocol |

Always use the appropriate variable for each tool.

---

# Per-Scan Output Isolation

Each scan must use its own temporary working directory.

This prevents race conditions when multiple scans execute simultaneously.

Example:

```bash
OUTDIR="/tmp/scan_${SCAN_ID}"

mkdir -p "$OUTDIR"

# Execute tools using files inside $OUTDIR

rm -rf "$OUTDIR"
```

Always clean up temporary directories after the scan completes.

---

# Verifying Tool Execution

To confirm that tools are actually running inside the Kali container:

```bash
docker exec -it pentestai-kali bash
```

Then:

```bash
watch -n 1 "ps aux | grep -E 'nmap|nikto|sqlmap|gobuster|whatweb' | grep -v grep"
```

If the processes appear, the execution pipeline is functioning correctly.

Keep in mind that tools such as **nmap** and **nikto** may require **3–15 minutes** to finish.

---

# Security

The Kali container requires the following capabilities:

```yaml
cap_add:
  - NET_ADMIN
  - NET_RAW
```

These are necessary for raw socket scanning performed by **nmap**.

Additional security configuration:

```yaml
security_opt:
  - no-new-privileges:true
```

Networking:

- `scan-net` is configured as an **internal** network.
- The Kali container cannot directly access the Internet through this network.
- Verify that external targets (for example `scanme.nmap.org`) remain reachable through `pentestai-net`, which is **not** configured as internal.

---

# Docker Socket

Never mount:

```text
/var/run/docker.sock
```

inside the Kali container.

Only `mcp-server-python` is allowed to access the Docker socket.

This isolation is a critical security requirement and must not be bypassed.

---

# Do Not

- Do not use shell regex (`grep -E`) for input validation.
- Do not invoke `docker exec` through a shell command string.
- Do not remove `demux=True` from Docker SDK calls.
- Do not share temporary output directories between scans.
- Do not restore the `SecLists` package unless explicitly requested.
- Do not mount `/var/run/docker.sock` into the Kali container.
- Do not remove the required `NET_ADMIN` or `NET_RAW` capabilities without verifying scan functionality.
```