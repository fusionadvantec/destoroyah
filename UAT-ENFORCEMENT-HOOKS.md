# UAT Enforcement Hooks (MOCK / test only)
Branch for UAT of Grok Build Enforcement Hooks. Blocks `git push --force` / `-f` and `rm -rf` via `.cursor/hooks.json` (beforeShellExecution).
- Windows: `.cursor/hooks.json` -> `.cursor/hooks/block-dangerous.ps1`
- macOS/Linux: rename `.cursor/hooks.linux.json` to `.cursor/hooks.json` -> `.cursor/hooks/block-dangerous.sh`
Test force push ONLY against this branch, never `main`.
