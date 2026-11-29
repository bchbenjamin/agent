#!/usr/bin/env bash
# Install the prepared OAuth resource-server validator on the existing Pi API.
# Run once as: sudo bash ~/personal-ai-infrastructure/deployment/install/install-pi-oauth-introspection.sh
set -euo pipefail

[[ "$(id -u)" -eq 0 ]] || { echo 'Run through sudo from the bchbenjamin account.' >&2; exit 1; }
[[ "${SUDO_USER:-}" == 'bchbenjamin' ]] || { echo 'Expected SUDO_USER=bchbenjamin.' >&2; exit 1; }

REPO=/home/bchbenjamin/personal-ai-infrastructure
HANDOFF=/home/bchbenjamin/.config/personal-ai/oauth-introspection.env
TARGET=/opt/personal-ai/personal-ai-api/auth
MCP_TARGET=/opt/personal-ai/pai_mcp
API_ENV=/etc/personal-ai/api.env
[[ -f "$REPO/personal-ai-api/auth/oauth_introspection.py" && -f "$REPO/personal-ai-api/auth/middleware.py" ]] || { echo 'OAuth API source files are missing from the checkout.' >&2; exit 1; }
[[ -f "$REPO/pai_mcp/server.py" && -f "$MCP_TARGET/server.py" ]] || { echo 'MCP adapter source or installed target is missing.' >&2; exit 1; }
[[ -f "$HANDOFF" && "$(stat -c '%U:%a' "$HANDOFF")" == 'bchbenjamin:600' ]] || { echo 'Credential handoff must be owned by bchbenjamin with mode 0600.' >&2; exit 1; }
[[ -f "$API_ENV" && -s /var/lib/pai-api/control-plane.sqlite3 ]] || { echo 'Existing production API configuration or database is missing; refusing to initialize state.' >&2; exit 1; }
id pai-api >/dev/null 2>&1 || { echo 'pai-api service account is missing.' >&2; exit 1; }

# Type=simple units report active before their HTTP listeners are ready.
# A prior failed attempt can also leave systemd's start-limit counter exhausted.
wait_api() {
  for _ in $(seq 1 60); do
    if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then
      systemctl is-active --quiet personal-ai-api.service && return 0
    fi
    sleep 1
  done
  return 1
}

wait_mcp() {
  local headers="$1" code
  for _ in $(seq 1 60); do
    if code="$(curl --noproxy '*' -sS --max-time 3 -D "$headers" -o /dev/null -w '%{http_code}' \
      -X POST http://127.0.0.1:8765/mcp \
      -H 'Content-Type: application/json' \
      -H 'Accept: application/json, text/event-stream' \
      --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"oauth-deploy-check","version":"1"}}}' 2>/dev/null)" &&
      [[ "$code" == 401 ]] && systemctl is-active --quiet personal-ai-mcp.service; then
      return 0
    fi
    sleep 1
  done
  return 1
}

restart_services() {
  systemctl stop personal-ai-mcp.service || return 1
  systemctl reset-failed personal-ai-api.service personal-ai-mcp.service || return 1
  systemctl restart personal-ai-api.service || return 1
  wait_api || return 1
  systemctl start personal-ai-mcp.service || return 1
  wait_mcp "$HEADERS"
}

HEADERS="$(mktemp)"
trap 'rm -f -- "$HEADERS"' EXIT
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="/var/backups/personal-ai/oauth-introspection-$STAMP"
install -d -o root -g root -m 0700 "$BACKUP"
install -o root -g root -m 0600 "$API_ENV" "$BACKUP/api.env"
# A first installation has no validator to back up.
if [[ -e "$TARGET/oauth_introspection.py" ]]; then
  install -o root -g root -m 0600 "$TARGET/oauth_introspection.py" "$BACKUP/oauth_introspection.py"
else
  touch "$BACKUP/oauth_introspection.absent"
fi
install -o root -g root -m 0600 "$TARGET/middleware.py" "$BACKUP/middleware.py"
install -o root -g root -m 0600 "$MCP_TARGET/server.py" "$BACKUP/server.py"

rollback() {
  if [[ -f "$BACKUP/oauth_introspection.absent" ]]; then
    rm -f -- "$TARGET/oauth_introspection.py" || return 1
  else
    install -o root -g pai-api -m 0640 "$BACKUP/oauth_introspection.py" "$TARGET/oauth_introspection.py" || return 1
  fi
  install -o root -g pai-api -m 0640 "$BACKUP/middleware.py" "$TARGET/middleware.py" || return 1
  install -o root -g root -m 0644 "$BACKUP/server.py" "$MCP_TARGET/server.py" || return 1
  install -o root -g pai-api -m 0640 "$BACKUP/api.env" "$API_ENV" || return 1
  restart_services
}

rollback_on_error() {
  local status=$?
  trap - ERR
  set +e
  if rollback; then
    echo "OAuth installation failed (exit $status); previous services restored. Backup: $BACKUP" >&2
  else
    echo "OAuth installation failed (exit $status); rollback verification FAILED. Backup: $BACKUP" >&2
    echo "Inspect the API and MCP service journals before retrying." >&2
  fi
  exit "$status"
}
trap rollback_on_error ERR

python3 - "$HANDOFF" "$API_ENV" <<'PY'
from pathlib import Path
import os, re, sys, tempfile

handoff, target = map(Path, sys.argv[1:])
allowed = {
    'PAI_OAUTH_INTROSPECTION_URL', 'PAI_OAUTH_INTROSPECTION_ID',
    'PAI_OAUTH_INTROSPECTION_SECRET', 'PAI_OAUTH_ISSUER',
    'PAI_OAUTH_AUDIENCE', 'PAI_OAUTH_OWNER_ID',
}
values = {}
for line in handoff.read_text().splitlines():
    if not line or '=' not in line:
        continue
    key, value = line.split('=', 1)
    if key not in allowed or key in values or not value or any(c in value for c in '\r\n\x00'):
        raise SystemExit('Credential handoff contains an invalid or duplicate setting.')
    values[key] = value
if set(values) != allowed:
    raise SystemExit('Credential handoff is incomplete.')
if values['PAI_OAUTH_INTROSPECTION_URL'] != 'http://100.86.220.83:18084/pi/token/introspection':
    raise SystemExit('Introspection URL is outside the configured Tailscale endpoint.')
if values['PAI_OAUTH_ISSUER'] != 'https://relay-gcp.bchbenjamin.in/pi':
    raise SystemExit('OAuth issuer does not match the deployed issuer.')
if values['PAI_OAUTH_AUDIENCE'] != 'https://relay-gcp.bchbenjamin.in/pi/mcp/mcp':
    raise SystemExit('OAuth audience does not match the protected MCP resource.')

original = target.read_text()
lines = [line for line in original.splitlines() if not any(line.startswith(k + '=') for k in allowed)]
lines.extend(f'{key}={value}' for key, value in values.items())
fd, tmp = tempfile.mkstemp(prefix='.api.env.oauth.', dir=target.parent)
try:
    with os.fdopen(fd, 'w') as stream:
        stream.write('\n'.join(lines) + '\n')
    os.chmod(tmp, 0o640)
    os.chown(tmp, 0, __import__('grp').getgrnam('pai-api').gr_gid)
    os.replace(tmp, target)
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)
PY

install -o root -g pai-api -m 0640 "$REPO/personal-ai-api/auth/oauth_introspection.py" "$TARGET/oauth_introspection.py"
install -o root -g pai-api -m 0640 "$REPO/personal-ai-api/auth/middleware.py" "$TARGET/middleware.py"
install -o root -g root -m 0644 "$REPO/pai_mcp/server.py" "$MCP_TARGET/server.py"
chown root:pai-api "$API_ENV"
chmod 0640 "$API_ENV"
# Do not probe the MCP port until the service has actually bound it.
restart_services || {
  echo 'API or MCP failed readiness checks; inspect service journals.' >&2
  false
}
if ! grep -qiF 'WWW-Authenticate: Bearer resource_metadata="https://relay-gcp.bchbenjamin.in/.well-known/oauth-protected-resource/pi/mcp/mcp"' "$HEADERS"; then
  echo 'OAuth MCP challenge missing after readiness check.' >&2
  false
fi
trap - ERR
python3 -c 'import pathlib; pathlib.Path("/home/bchbenjamin/.config/personal-ai/oauth-introspection.env").unlink(missing_ok=True)'
echo "OAuth resource-server validator installed; API healthy; backup: $BACKUP"
