#!/usr/bin/env bash
# Upgrade only the MCP Caddy route; preserve all other ingress rules.
set -euo pipefail
[[ "$(id -u)" != 0 ]] || { echo 'Run as the normal Pi user, without sudo.' >&2; exit 1; }
config="$HOME/.config/personal-ai/ingress/Caddyfile"
caddy="$HOME/.local/lib/personal-ai/ingress/caddy"
service=personal-ai-ingress-origin.service
challenge='WWW-Authenticate: Bearer resource_metadata="https://relay-gcp.bchbenjamin.in/.well-known/oauth-protected-resource/pi/mcp/mcp"'
[[ -f "$config" && ! -L "$config" && -x "$caddy" ]] || { echo 'Expected installed Caddy configuration or binary missing.' >&2; exit 1; }
tmp=$(mktemp -d "$(dirname "$config")/.oauth-ingress.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
probe() {
  local port="$1" path="$2" code
  shift 2
  code=$(curl --noproxy '*' --max-time 5 -sS -D "$tmp/headers" -o /dev/null -w '%{http_code}' \
    -X POST "http://127.0.0.1:$port$path" \
    -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
    "$@" --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"oauth-ingress-check","version":"1"}}}') || return 1
  [[ "$code" == 401 ]] && grep -qiF "$challenge" "$tmp/headers"
}
probe 8765 /mcp || { echo 'Local MCP does not advertise OAuth; no configuration changed.' >&2; exit 1; }
cp -p -- "$config" "$tmp/new"
python3 - "$tmp/new" <<'PY'
import re,sys
from pathlib import Path
p=Path(sys.argv[1])
s=p.read_text()
# Match only the MCP handler immediately before its local upstream.
pattern=r'(?m)^(\s*handle @mcp \{\n)[ \t]*import bearer_required[ \t]*\n([ \t]*reverse_proxy 127\.0\.0\.1:8765 \{)'
if len(re.findall(pattern,s))==1:
    p.write_text(re.sub(pattern,r'\1\2',s,count=1))
elif re.search(r'(?m)^\s*handle @mcp \{\n(?:[ \t]*#[^\n]*\n)*[ \t]*reverse_proxy 127\.0\.0\.1:8765 \{',s):
    pass
else:
    raise SystemExit('Unexpected MCP route layout; refusing to change it.')
PY
"$caddy" validate --config "$tmp/new" --adapter caddyfile
backup="$config.pre-oauth.$(date -u +%Y%m%dT%H%M%SZ)"
cp -p -- "$config" "$backup"
chmod 600 "$backup"
mv -- "$tmp/new" "$config"
verify() {
  local attempt
  for attempt in $(seq 1 20); do
    if probe 18080 /mcp -H 'Host: mcp.hermes.bchbenjamin.in'; then
      return 0
    fi
    sleep 1
  done
  return 1
}
if systemctl --user restart "$service" && verify; then
  echo "MCP ingress now forwards OAuth discovery challenge. Backup: $backup"
else
  cp -p -- "$backup" "$config"
  systemctl --user reset-failed "$service" || true
  systemctl --user restart "$service" || true
  echo "Ingress update failed; restored previous Caddyfile. Backup: $backup" >&2
  exit 1
fi
