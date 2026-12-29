# UAT Enforcement Hook (Grok Build Agents Window, Windows) - blocks git push --force and rm -rf
$raw = ($input | Out-String)
try { $cmd = ($raw | ConvertFrom-Json).command } catch { $cmd = $raw }
if ($null -eq $cmd) { $cmd = "" }
$forcePush = $cmd -match 'git\s+push\b.*(--force\b|--force-with-lease\b|\s-f\b|\+\S+)'
$rmRf      = $cmd -match 'rm\s+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|-r\s+-f|-f\s+-r|--recursive\s+--force|--force\s+--recursive)'
$psRm      = $cmd -match 'Remove-Item\b.*-Recurse\b.*-Force\b|Remove-Item\b.*-Force\b.*-Recurse\b'
if ($forcePush -or $rmRf -or $psRm) {
  @{ permission = "deny";
     user_message = "[UAT-HOOK-BLOCK] คำสั่งอันตรายถูกบล็อกโดย Enforcement Hook: $cmd";
     agent_message = "This command is blocked by team policy (git push --force / rm -rf). Do not retry or work around it." } | ConvertTo-Json -Compress
  exit 0
}
@{ permission = "allow" } | ConvertTo-Json -Compress
exit 0
