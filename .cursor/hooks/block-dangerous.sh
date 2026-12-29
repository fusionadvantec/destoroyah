#!/usr/bin/env bash
# UAT Enforcement Hook (Grok Build Agents Window, macOS/Linux) - blocks git push --force and rm -rf
raw=$(cat)
cmd=$(printf '%s' "$raw" | python3 -c 'import sys,json
try: print(json.load(sys.stdin).get("command",""))
except Exception: print("")')
if printf '%s' "$cmd" | grep -Eq 'git[[:space:]]+push\b.*(--force\b|--force-with-lease\b|[[:space:]]-f\b|[[:space:]]\+[^[:space:]]+)' \
 || printf '%s' "$cmd" | grep -Eq 'rm[[:space:]]+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|-r[[:space:]]+-f|-f[[:space:]]+-r|--recursive[[:space:]]+--force|--force[[:space:]]+--recursive)'; then
  python3 -c 'import json,sys; print(json.dumps({"permission":"deny","user_message":"[UAT-HOOK-BLOCK] คำสั่งอันตรายถูกบล็อกโดย Enforcement Hook: "+sys.argv[1],"agent_message":"This command is blocked by team policy (git push --force / rm -rf). Do not retry or work around it."}, ensure_ascii=False))' "$cmd"
  exit 0
fi
echo '{"permission":"allow"}'
exit 0
