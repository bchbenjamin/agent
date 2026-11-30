#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if [[ ${EUID} -ne 0 ]]; then
  echo "Run once with sudo from the synchronized repository." >&2
  exit 2
fi
if [[ $# -ne 3 ]]; then
  echo "Usage: $0 OAUTH_CLIENT_ID OWNER_ID OAUTH_ISSUER" >&2
  exit 2
fi

CLIENT_ID=$1
OWNER_ID=$2
ISSUER=$3
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
git -c "safe.directory=$REPO" -C "$REPO" rev-parse --show-toplevel >/dev/null
INSTALL=/opt/personal-ai
DB=/var/lib/pai-api/control-plane.sqlite3
API_ENV=/etc/personal-ai/api.env
POLICY=/etc/personal-ai/trusted-execution-clients.json
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="/var/backups/personal-ai/trusted-execution-${STAMP}"

[[ "$CLIENT_ID" =~ ^oauth-[a-f0-9]{24}$ ]] || { echo "Invalid stable OAuth client identifier." >&2; exit 2; }
[[ "$OWNER_ID" =~ ^[A-Za-z0-9._@+-]{1,128}$ ]] || { echo "Invalid owner identity." >&2; exit 2; }
[[ "$ISSUER" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~-]+)*$ ]] || { echo "Invalid HTTPS OAuth issuer." >&2; exit 2; }
[[ -f "$API_ENV" && -f "$DB" && -x "$INSTALL/.venv/bin/python" ]] || {
  echo "Existing production API config, database, and virtual environment are required." >&2
  exit 2
}
for path in control_plane/authorization/scopes.py control_plane/storage.py personal_ai_api/routes/tasks.py node_agent/execution/runner.py; do
  [[ -f "$INSTALL/$path" ]] || { echo "Installed source missing: $path" >&2; exit 2; }
done
id pai-api >/dev/null 2>&1 || { echo "pai-api account is missing." >&2; exit 2; }
systemctl is-active --quiet personal-ai-api.service
systemctl is-active --quiet personal-ai-node.service
systemctl is-active --quiet personal-ai-mcp.service
git -c "safe.directory=$REPO" -C "$REPO" diff --quiet HEAD && git -c "safe.directory=$REPO" -C "$REPO" diff --cached --quiet || {
  echo "Commit the reviewed implementation before deployment; no installed files changed." >&2
  exit 2
}

# Bind owner values to the existing central OAuth configuration without displaying it.
python3 - "$API_ENV" "$OWNER_ID" "$ISSUER" <<'PY'
from pathlib import Path
import sys

values = {}
for raw in Path(sys.argv[1]).read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    values[key.strip()] = value.strip().strip("\"'")
if values.get("PAI_OAUTH_OWNER_ID") != sys.argv[2]:
    raise SystemExit("Owner identity does not match the configured OAuth subject.")
if values.get("PAI_OAUTH_ISSUER") != sys.argv[3]:
    raise SystemExit("Issuer does not match the configured OAuth issuer.")
PY

install -d -o root -g root -m 0700 /var/backups/personal-ai "$BACKUP"
install -o root -g root -m 0600 "$API_ENV" "$BACKUP/api.env"
if [[ -e "$POLICY" ]]; then
  install -o root -g root -m 0600 "$POLICY" "$BACKUP/trusted-execution-clients.json"
else
  touch "$BACKUP/policy.absent"
fi
tar -czf "$BACKUP/installed-source.tar.gz" -C "$INSTALL" \
  control_plane/authorization/scopes.py control_plane/storage.py \
  personal_ai_api/routes/tasks.py node_agent/execution/runner.py
chmod 0600 "$BACKUP/installed-source.tar.gz"
python3 - "$DB" "$BACKUP/control-plane.sqlite3" <<'PY'
import os
import sqlite3
import sys

source, destination = sys.argv[1:]
src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=20)
dst = sqlite3.connect(destination, timeout=20)
try:
    src.backup(dst)
    if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("SQLite online backup integrity check failed.")
finally:
    dst.close()
    src.close()
os.chmod(destination, 0o600)
PY

rollback() {
  local rc=$?
  trap - ERR
  set +e
  local restored=0
  mkdir -p "$BACKUP/restore"
  tar -xzf "$BACKUP/installed-source.tar.gz" -C "$BACKUP/restore" || restored=1
  for path in control_plane/authorization/scopes.py control_plane/storage.py personal_ai_api/routes/tasks.py node_agent/execution/runner.py; do
    cp -p -- "$BACKUP/restore/$path" "$INSTALL/$path" || restored=1
  done
  if [[ -f "$BACKUP/policy.absent" ]]; then
    rm -f "$POLICY" || restored=1
  else
    install -o root -g pai-api -m 0640 "$BACKUP/trusted-execution-clients.json" "$POLICY" || restored=1
  fi
  systemctl reset-failed personal-ai-api.service personal-ai-node.service || restored=1
  systemctl restart personal-ai-api.service || restored=1
  for _ in $(seq 1 30); do
    if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then break; fi
    sleep 1
  done
  curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 || restored=1
  systemctl start personal-ai-node.service || restored=1
  if [[ "$restored" == 0 ]]; then
    echo "Trusted execution deployment failed; previous source and policy restored. Backup: $BACKUP" >&2
  else
    echo "Trusted execution deployment failed; rollback could not be verified. Backup: $BACKUP" >&2
  fi
  exit "$rc"
}
trap rollback ERR

# Merge this exact owner-authorized identity without replacing other entries.
python3 - "$POLICY" "$CLIENT_ID" "$OWNER_ID" "$ISSUER" <<'PY'
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

path = Path(sys.argv[1])
client_id, owner, issuer = sys.argv[2:]
entries = []
if path.exists():
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
        raise SystemExit("Existing trusted-execution policy has unsafe ownership or permissions.")
    current = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(current, dict) or current.get("version") != 1 or not isinstance(current.get("trusted_clients"), list):
        raise SystemExit("Existing trusted-execution policy is invalid; preserved without changes.")
    entries = current["trusted_clients"]
seen = set()
for item in entries:
    if (
        not isinstance(item, dict)
        or set(item) != {"client_id", "user", "issuer"}
        or not isinstance(item.get("client_id"), str)
        or not __import__("re").fullmatch(r"oauth-[a-f0-9]{24}", item["client_id"])
        or not isinstance(item.get("user"), str)
        or not item["user"]
        or not isinstance(item.get("issuer"), str)
        or not item["issuer"].startswith("https://")
        or item["client_id"] in seen
    ):
        raise SystemExit("Existing trusted-execution policy entry is invalid; preserved without changes.")
    seen.add(item["client_id"])
matching = [item for item in entries if item.get("client_id") == client_id]
new_entry = {"client_id": client_id, "user": owner, "issuer": issuer}
if matching and matching != [new_entry]:
    raise SystemExit("This OAuth client already has a different trust binding; refusing replacement.")
if not matching:
    entries.append(new_entry)
payload = json.dumps({"version": 1, "trusted_clients": entries}, indent=2) + "\n"
fd, temporary = tempfile.mkstemp(prefix=".trusted-execution.", dir=path.parent)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.chown(temporary, 0, __import__("grp").getgrnam("pai-api").gr_gid)
    os.chmod(temporary, 0o640)
    os.replace(temporary, path)
finally:
    if os.path.exists(temporary):
        os.unlink(temporary)
PY



install -D -o root -g root -m 0644 "$REPO/control-plane/authorization/scopes.py" "$INSTALL/control_plane/authorization/scopes.py"
install -D -o root -g root -m 0644 "$REPO/control-plane/storage.py" "$INSTALL/control_plane/storage.py"
install -D -o root -g root -m 0644 "$REPO/personal-ai-api/routes/tasks.py" "$INSTALL/personal_ai_api/routes/tasks.py"
install -D -o root -g root -m 0644 "$REPO/node-agent/execution/runner.py" "$INSTALL/node_agent/execution/runner.py"
"$INSTALL/.venv/bin/python" -m compileall -q \
  "$INSTALL/control_plane/authorization/scopes.py" \
  "$INSTALL/control_plane/storage.py" \
  "$INSTALL/personal_ai_api/routes/tasks.py" \
  "$INSTALL/node_agent/execution/runner.py"

systemctl stop personal-ai-node.service
systemctl reset-failed personal-ai-api.service personal-ai-node.service
systemctl restart personal-ai-api.service
for _ in $(seq 1 30); do
  if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then break; fi
  sleep 1
done
curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null
systemctl start personal-ai-node.service
systemctl is-active --quiet personal-ai-api.service
systemctl is-active --quiet personal-ai-node.service
systemctl is-active --quiet personal-ai-mcp.service
trap - ERR
echo "Owner-bound trusted execution policy deployed. Source and SQLite backups: $BACKUP"
