#!/usr/bin/env bash
set -euo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo 'Run as root.' >&2; exit 1; }
systemctl is-active --quiet hermes-auth.service || { echo 'hermes-auth.service must be active before enabling its public routes.' >&2; exit 1; }
config=/etc/device-access/nginx.conf
snippet=/etc/device-access/hermes-auth.locations.conf
[[ -f "$config" && -f "$snippet" ]] || { echo 'Device-access Nginx config or OAuth route snippet is missing.' >&2; exit 1; }
grep -qF 'include /etc/device-access/hermes-auth.locations.conf;' "$config" && { echo 'OAuth Nginx routes are already installed.'; exit 0; }
backup="/var/backups/device-access/nginx.conf.$(date -u +%Y%m%dT%H%M%SZ)"
install -d -o root -g root -m 0700 /var/backups/device-access
install -o root -g root -m 0600 "$config" "$backup"
python3 - "$config" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
anchor = '        location ^~ /pi/api/ {'
if s.count(anchor) != 1:
    raise SystemExit('Expected exactly one API location anchor; no changes applied.')
s = s.replace(anchor, '        include /etc/device-access/hermes-auth.locations.conf;\n\n' + anchor)
p.write_text(s)
PY
if ! nginx -t -c "$config"; then
  install -o root -g device-access -m 0640 "$backup" "$config"
  exit 1
fi
systemctl restart device-access-proxy.service
systemctl is-active --quiet device-access-proxy.service
echo "OAuth Nginx routes enabled; backup: $backup"
