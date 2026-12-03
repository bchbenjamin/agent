#!/usr/bin/env bash
# Update only the tool-discovery/desktop/skill layer, preserving API, tokens and
# integration credentials. Run locally as the authorized administrator.
set -Eeuo pipefail
umask 077
[[ $EUID == 0 ]] || { echo 'Run with sudo from the reviewed checkout.'; exit 2; }
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
live=/opt/personal-ai
[[ -d "$live/pai_mcp" && -x "$live/.venv/bin/python" ]] || { echo 'Missing MCP install'; exit 2; }
systemctl is-active --quiet personal-ai-mcp.service
backup="$(mktemp -d /var/backups/personal-ai/mcp-capabilities.XXXXXX)"
cp -a "$live/pai_mcp" "$backup/pai_mcp"
rollback() {
  trap - ERR
  cp -a "$backup/pai_mcp/." "$live/pai_mcp/"
  systemctl restart personal-ai-mcp.service
  echo "MCP source restored: $backup" >&2
  exit 1
}
trap rollback ERR
for name in server.py instructions.py capability_catalog.json; do
  install -o root -g root -m 0644 "$repo/pai_mcp/$name" "$live/pai_mcp/$name"
done
while IFS= read -r -d '' file; do
  relative="${file#"$repo"/pai_mcp/}"
  install -D -o root -g root -m 0644 "$file" "$live/pai_mcp/$relative"
done < <(find "$repo/pai_mcp/shared_skills" -type f -print0)
(cd "$live" && "$live/.venv/bin/python" - <<'PY'
from pai_mcp.server import server
names={t.name for t in server._tool_manager.list_tools()}
assert {"discover_addons","desktop_action","desktop_result","desktop_plan","file_action","read_shared_skill","read_owner_soul"}.issubset(names)
print("Tool registration verified:",len(names))
PY
)
systemctl restart personal-ai-mcp.service
for attempt in {1..15}; do
  status="$(curl --noproxy '*' -s --max-time 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8765/mcp || true)"
  [[ "$status" == 401 ]] && break
  sleep 1
done
[[ "$status" == 401 ]]
systemctl is-active --quiet personal-ai-mcp.service
trap - ERR
echo "MCP capability upgrade healthy; unauthenticated access remains denied. Backup: $backup"
echo "Existing API, credentials, OAuth grants and integration adapters unchanged."
