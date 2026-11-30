#!/usr/bin/env bash
# Targeted administrator-authorized migration; preserve all credentials.
set -euo pipefail
umask 077
[[ $EUID == 0 ]] || { echo 'Run with sudo from reviewed checkout'; exit 2; }
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
target=/opt/personal-ai
backup="/var/backups/personal-ai/beeper-mcp-$(date -u +%Y%m%dT%H%M%SZ)"
install -d -m 0700 "$backup"
cp -a "$target/pai_mcp/integrations.py" "$backup/integrations.py"
for u in personal-ai-beeper.socket personal-ai-beeper@.service; do
  if [[ -e /etc/systemd/system/$u ]]; then
    echo "Bridge unit already installed; review existing deployment first."; exit 2
  fi
done
rollback() {
  cp -a "$backup/integrations.py" "$target/pai_mcp/integrations.py"
  systemctl disable --now personal-ai-beeper.socket || true
  rm -f /etc/systemd/system/personal-ai-beeper.socket /etc/systemd/system/personal-ai-beeper@.service
  systemctl daemon-reload
  systemctl restart personal-ai-mcp.service
}
trap 'rollback' ERR
install -D -o root -g root -m 0644 "$repo/integrations/beeper/socket_bridge.py" "$target/integrations/beeper/socket_bridge.py"
for u in personal-ai-beeper.socket personal-ai-beeper@.service; do
  install -o root -g root -m 0644 "$repo/deployment/systemd/$u" "/etc/systemd/system/$u"
done
systemctl daemon-reload
systemctl enable --now personal-ai-beeper.socket
# Verify as the actual MCP account, without printing private account details.
runuser -u pai-mcp -- /usr/bin/python3 - <<'PY2'
import json,socket
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
    s.settimeout(30);s.connect('/run/personal-ai-beeper.sock')
    s.sendall(b'{"tool":"get_accounts","arguments":{}}\n')
    r=json.loads(s.makefile('rb').readline(100001))
    assert r['ok'] and isinstance(r['result'],list)
    print('Beeper bridge account count:',len(r['result']))
PY2
install -o root -g root -m 0644 "$repo/pai_mcp/integrations.py" "$target/pai_mcp/integrations.py"
systemctl restart personal-ai-mcp.service
systemctl is-active --quiet personal-ai-mcp.service
trap - ERR
echo "Migration installed. Backup: $backup"
