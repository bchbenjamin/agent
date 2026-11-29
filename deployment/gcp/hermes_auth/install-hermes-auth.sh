#!/usr/bin/env bash
set -euo pipefail

# Install code and service definition only. Deliberately do not create owner
# identity, Neon credentials, signing keys, or enable a service with empty env.
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source_dir="$repo_root/deployment/gcp/hermes_auth"
[[ "$(id -u)" -eq 0 ]] || { echo 'Run as root.' >&2; exit 1; }
command -v node >/dev/null || { echo 'Node.js 20-24 is required.' >&2; exit 1; }
node -e 'if (Number(process.versions.node.split(".")[0]) < 20 || Number(process.versions.node.split(".")[0]) >= 25) process.exit(1)' || { echo 'Unsupported Node.js version.' >&2; exit 1; }

getent passwd hermes-auth >/dev/null || useradd --system --home-dir /var/lib/hermes-auth --create-home --shell /usr/sbin/nologin hermes-auth
install -d -o root -g hermes-auth -m 0750 /opt/hermes-auth /etc/hermes-auth
install -d -o hermes-auth -g hermes-auth -m 0750 /var/lib/hermes-auth
install -d -o root -g root -m 0755 /opt/hermes-auth/src /opt/hermes-auth/migrations
install -m 0644 "$source_dir/package.json" "$source_dir/package-lock.json" /opt/hermes-auth/
install -m 0644 "$source_dir"/src/*.js /opt/hermes-auth/src/
install -m 0644 "$source_dir"/migrations/*.sql /opt/hermes-auth/migrations/
chown -R root:hermes-auth /opt/hermes-auth
(cd /opt/hermes-auth && npm ci --omit=dev --ignore-scripts)
install -m 0644 "$source_dir/hermes-auth.service" /etc/systemd/system/hermes-auth.service
systemctl daemon-reload
if [[ ! -e /etc/hermes-auth/hermes-auth.env ]]; then
  echo 'Installed code and unit. Service remains disabled until owner auth and database settings are configured in /etc/hermes-auth/hermes-auth.env.'
  exit 0
fi
chmod 0640 /etc/hermes-auth/hermes-auth.env
chown root:hermes-auth /etc/hermes-auth/hermes-auth.env
python3 - /etc/hermes-auth/hermes-auth.env <<'PYENV'
import sys
from pathlib import Path
required = {'OIDC_ISSUER','OIDC_RESOURCE','OIDC_COOKIE_KEY','PAI_OAUTH_INTROSPECTION_ID','PAI_OAUTH_INTROSPECTION_SECRET','HERMES_AUTH_DATABASE_URL','HERMES_OWNER_USER_ID','HERMES_OWNER_EMAIL','HERMES_PASSWORD_HASH','HERMES_TOTP_SECRET'}
keys = set()
for line in Path(sys.argv[1]).read_text().splitlines():
    line = line.strip()
    if line and not line.startswith('#') and '=' in line:
        key, value = line.split('=', 1)
        if value and not value.startswith('<'):
            keys.add(key)
missing = sorted(required - keys)
if missing:
    print('Missing required settings: ' + ', '.join(missing), file=sys.stderr)
    raise SystemExit(1)
PYENV
[[ -s /etc/hermes-auth/oidc-jwks.json ]] || { echo 'Missing OIDC signing keyset; not enabling service.' >&2; exit 1; }
chown root:hermes-auth /etc/hermes-auth/oidc-jwks.json
chmod 0640 /etc/hermes-auth/oidc-jwks.json
systemctl enable --now hermes-auth.service
