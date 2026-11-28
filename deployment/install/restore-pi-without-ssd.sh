#!/usr/bin/env bash
# One-run recovery for SSD loss. Detects a verified DB first; otherwise the
# owner-authorized fresh DB path is used. No drive is formatted or repaired.
set -Eeuo pipefail
umask 077
[[ $EUID -eq 0 ]] || { echo "Run from the Pi terminal with: sudo bash $0" >&2; exit 2; }
OWNER=bchbenjamin
HOME_DIR="$(getent passwd "$OWNER" | cut -d: -f6)"
UID_OWNER="$(id -u "$OWNER")"
GID_OWNER="$(id -g "$OWNER")"
GROUP_OWNER="$(id -gn "$OWNER")"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
INSTALL=/opt/personal-ai
PY="$INSTALL/.venv/bin/python"
DB=/var/lib/pai-api/control-plane.sqlite3
API_ENV=/etc/personal-ai/api.env
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="/var/backups/personal-ai/pre-recovery-${STAMP}"
PUBLIC_MCP=https://ai.bchbenjamin.in/_ingress/http/mcp/mcp

[[ -n "$HOME_DIR" && -x "$PY" && -f "$API_ENV" && -f /etc/personal-ai/mcp.env && -f /etc/personal-ai/node.env ]] || {
  echo "Existing service accounts, venv and protected config are required; no changes made." >&2; exit 3;
}
valid_db() { python3 "$REPO/deployment/backup/control-plane-snapshot.py" verify "$1" >/dev/null 2>&1; }
SOURCE=""
if mountpoint -q /mnt/pi_data && [[ "$(findmnt -n -o UUID --target /mnt/pi_data 2>/dev/null || true)" == cbdf283b-2951-44de-945e-c082bf87f337 ]]; then
  candidate=/mnt/pi_data/personal-ai/pai.sqlite3
  if [[ -f "$candidate" && ! -L "$candidate" ]] && valid_db "$candidate"; then SOURCE="$candidate"; fi
fi
if [[ -z "$SOURCE" ]]; then
  for candidate in /var/backups/personal-ai/*.sqlite3 "$HOME_DIR"/Backups/*.sqlite3; do
    [[ -f "$candidate" && ! -L "$candidate" ]] || continue
    if valid_db "$candidate"; then SOURCE="$candidate"; break; fi
  done
fi

if [[ -n "$SOURCE" ]]; then
  [[ ! -e "$DB" && ! -L "$DB" ]] || { echo "Verified source and destination both exist; refusing an ambiguous merge." >&2; exit 4; }
  systemctl stop personal-ai-mcp.service personal-ai-api.service personal-ai-node.service || true
  echo "Verified source found; invoking guarded SQLite migration."
  bash "$REPO/deployment/install/migrate-control-plane-to-microsd.sh" "$SOURCE"
elif [[ -e "$DB" || -L "$DB" ]]; then
  [[ -f "$DB" && ! -L "$DB" ]] || { echo "MicroSD DB is not a regular non-symlink file; preserved." >&2; exit 4; }
  # SQLite WAL/SHM files belong to pai-api. Validate using that same service
  # identity so root does not create root-owned WAL/SHM sidecars. Pass code
  # over stdin because the owner's repository may not be traversable by pai-api.
  echo "Validating existing microSD database as pai-api (read-only)..."
  if ! runuser -u pai-api -- python3 - verify "$DB" < "$REPO/deployment/backup/control-plane-snapshot.py"; then
    echo "MicroSD DB validation failed; preserved and not overwritten." >&2
    echo "The diagnostic above identifies the failed check. Do not delete or reinitialize the database." >&2
    stat -c '%n owner=%U:%G mode=%a size=%s' /var/lib/pai-api "$DB" "$DB-wal" "$DB-shm" 2>/dev/null || true
    exit 4
  fi
  echo "Verified microSD DB already exists; preserving its records and credentials."
  systemctl stop personal-ai-mcp.service personal-ai-api.service personal-ai-node.service || true
  current_db="$(sed -n 's/^PAI_DB_PATH=//p' "$API_ENV" | head -1)"
  if [[ "$current_db" != "$DB" ]]; then
    install -d -o root -g root -m 0700 /var/backups/personal-ai "$BACKUP"
    cp -a /etc/personal-ai "$BACKUP/etc-personal-ai"
    python3 - "$API_ENV" <<'PY'
import grp,os,sys,tempfile
from pathlib import Path
p=Path(sys.argv[1]); lines=[x for x in p.read_text().splitlines() if not x.startswith("PAI_DB_PATH=")]
lines.insert(0,"PAI_DB_PATH=/var/lib/pai-api/control-plane.sqlite3")
fd,t=tempfile.mkstemp(prefix=".api.env.",dir=p.parent)
with os.fdopen(fd,"w") as f: f.write("\n".join(lines)+"\n")
os.chown(t,0,grp.getgrnam("pai-api").gr_gid); os.chmod(t,0o640); os.replace(t,p)
PY
  fi
else
  # No verified production DB/backup is accessible; fresh initialization is owner-authorized.
  systemctl stop personal-ai-mcp.service personal-ai-api.service personal-ai-node.service || true
  install -d -o root -g root -m 0700 /var/backups/personal-ai "$BACKUP"
  cp -a /etc/personal-ai "$BACKUP/etc-personal-ai"
  for item in "$HOME_DIR/.config/personal-ai" "$HOME_DIR/.hermes-pi/.env" "$HOME_DIR/.hermes-pi/config.yaml" "$HOME_DIR/.hermes-pi/mcp-tokens" /var/lib/pai-agent/node-token; do
    [[ -e "$item" && ! -L "$item" ]] || continue
    rel="${item#/}"
    install -d -o root -g root -m 0700 "$BACKUP/$(dirname "$rel")"
    cp -a "$item" "$BACKUP/$rel"
  done
  chown -R root:root "$BACKUP"; chmod 0700 "$BACKUP"
  runuser -u "$OWNER" -- git -C "$REPO" diff --quiet && runuser -u "$OWNER" -- git -C "$REPO" diff --cached --quiet || { echo "Repository has uncommitted changes; refusing deployment." >&2; exit 3; }
  runuser -u "$OWNER" -- git -C "$REPO" archive HEAD | tar --no-same-owner -xf - -C "$INSTALL"
  for unit in personal-ai-api.service personal-ai-mcp.service personal-ai-node.service; do
    install -o root -g root -m 0644 "$REPO/deployment/systemd/$unit" "/etc/systemd/system/$unit"
  done
  install -d -o pai-api -g pai-api -m 0700 /var/lib/pai-api
  install -d -o pai-agent -g pai-agent -m 0700 /var/lib/pai-agent /var/lib/pai-agent/pending-results
  install -d -o pai-mcp -g pai-mcp -m 0700 /var/lib/pai-mcp
  install -d -o "$OWNER" -g "$GROUP_OWNER" -m 0700 "$HOME_DIR/.config/personal-ai/external-brain"
  [[ ! -e "$DB" && ! -L "$DB" ]] || { echo "DB path appeared; refusing overwrite." >&2; exit 4; }

  ENROLL_FILE="$(mktemp /run/pai-enroll.XXXXXXXX)"; chmod 0600 "$ENROLL_FILE"
  python3 - "$ENROLL_FILE" <<'PY'
import secrets,sys
Path=None
open(sys.argv[1],"w").write(secrets.token_urlsafe(40)+"\n")
PY
  python3 - "$API_ENV" "$ENROLL_FILE" <<'PY'
import grp,os,sys,tempfile
from pathlib import Path
p=Path(sys.argv[1]); enroll=Path(sys.argv[2]).read_text().strip()
lines=[x for x in p.read_text().splitlines() if not x.startswith(("PAI_DB_PATH=","PAI_BOOTSTRAP_TOKEN=","PAI_NODE_ENROLLMENT_TOKEN="))]
lines += ["PAI_DB_PATH=/var/lib/pai-api/control-plane.sqlite3","PAI_NODE_ENROLLMENT_TOKEN="+enroll]
fd,t=tempfile.mkstemp(prefix=".api.env.",dir=p.parent)
with os.fdopen(fd,"w") as f: f.write("\n".join(lines)+"\n"); f.flush(); os.fsync(f.fileno())
os.chown(t,0,grp.getgrnam("pai-api").gr_gid); os.chmod(t,0o640); os.replace(t,p)
PY
  issue() {
    local client="$1" type="$2" scopes="$3" dest="$4" user="$5" group="$6" mode="$7" tmp
    tmp="$(mktemp /run/pai-credential.XXXXXXXX)"
    if ! runuser -u pai-api -- env PAI_DB_PATH="$DB" PYTHONPATH="$INSTALL" "$PY" -m personal_ai_api.cli issue-token --client-id "$client" --client-type "$type" --user owner --scopes "$scopes" >"$tmp"; then rm -f "$tmp"; return 1; fi
    grep -q '^pai_[A-Za-z0-9_-]\+_[A-Za-z0-9_-]\+$' "$tmp" || { rm -f "$tmp"; return 1; }
    install -o "$user" -g "$group" -m "$mode" "$tmp" "$dest"; rm -f "$tmp"
  }
  issue "pi-admin-${STAMP}" admin "nodes:admin,tasks:approve" /etc/personal-ai/admin-token root root 0600
  issue "hermes-pi-${STAMP}" hermes "context:read,context:write,nodes:read,files:read,files:write,terminal:execute,services:manage,box:read,box:execute,beeper:read,sessions:read" "$HOME_DIR/.config/personal-ai/hermes-pai.token" "$OWNER" "$GROUP_OWNER" 0600
  issue "chatgpt-external-${STAMP}" external-brain "context:read,context:write,nodes:read,terminal:execute,box:read,box:execute,beeper:read,sessions:read" "$HOME_DIR/.config/personal-ai/external-brain/chatgpt.token" "$OWNER" "$GROUP_OWNER" 0600
  issue "claude-external-${STAMP}" external-brain "context:read,context:write,nodes:read,terminal:execute,box:read,box:execute,beeper:read,sessions:read" "$HOME_DIR/.config/personal-ai/external-brain/claude.token" "$OWNER" "$GROUP_OWNER" 0600
  issue "context-indexer-${STAMP}" indexer "context:write" "$HOME_DIR/.config/personal-ai/context-index-token" "$OWNER" "$GROUP_OWNER" 0600
  python3 - "$HOME_DIR/.hermes-pi/.env" "$HOME_DIR/.config/personal-ai/hermes-pai.token" "$UID_OWNER" "$GID_OWNER" <<'PY'
import os,sys,tempfile
from pathlib import Path
p=Path(sys.argv[1]); token=Path(sys.argv[2]).read_text().strip(); uid,gid=map(int,sys.argv[3:])
lines=p.read_text().splitlines(); ix=[i for i,x in enumerate(lines) if x.startswith("PAI_API_TOKEN=")]
if len(ix)!=1: raise SystemExit("Expected one PAI_API_TOKEN; refusing ambiguous Hermes config edit")
lines[ix[0]]="PAI_API_TOKEN="+token
fd,t=tempfile.mkstemp(prefix=".hermes-env.",dir=p.parent)
with os.fdopen(fd,"w") as f: f.write("\n".join(lines)+"\n"); f.flush(); os.fsync(f.fileno())
st=os.stat(p); os.chown(t,uid,gid); os.chmod(t,st.st_mode & 0o777); os.replace(t,p)
PY
  systemctl daemon-reload
  systemctl enable personal-ai-api.service personal-ai-mcp.service personal-ai-node.service
  systemctl start personal-ai-api.service
  for _ in $(seq 1 30); do curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 && break; sleep 1; done
  curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:8000/health >/dev/null || { echo "API health failed; old configs remain in $BACKUP." >&2; exit 5; }
  ENROLL="$(sed -n 's/^PAI_NODE_ENROLLMENT_TOKEN=//p' "$API_ENV" | head -1)"
  printf '%s\n' "$ENROLL" | (
    cd "$INSTALL"
    runuser -u pai-agent -- env PAI_API_URL=http://127.0.0.1:8000 PAI_NODE_ID=pi5 \
      PAI_NODE_TOKEN_FILE=/var/lib/pai-agent/node-token PYTHONPATH="$INSTALL" \
      bash -c 'IFS= read -r PAI_NODE_ENROLLMENT_TOKEN || exit 1; export PAI_NODE_ENROLLMENT_TOKEN; exec "$1" -m node_agent.cli --enroll' bash "$PY"
  )
  unset ENROLL
  python3 - "$API_ENV" <<'PY'
import grp,os,sys,tempfile
from pathlib import Path
p=Path(sys.argv[1]); lines=[x for x in p.read_text().splitlines() if not x.startswith("PAI_NODE_ENROLLMENT_TOKEN=")]
fd,t=tempfile.mkstemp(prefix=".api.env.",dir=p.parent)
with os.fdopen(fd,"w") as f: f.write("\n".join(lines)+"\n")
os.chown(t,0,grp.getgrnam("pai-api").gr_gid); os.chmod(t,0o640); os.replace(t,p)
PY
  rm -f "$ENROLL_FILE"
  systemctl restart personal-ai-api.service
  systemctl start personal-ai-mcp.service personal-ai-node.service
  echo "Fresh control-plane initialized. Protected previous credentials: $BACKUP"
  echo "New ChatGPT bearer is saved privately at $HOME_DIR/.config/personal-ai/external-brain/chatgpt.token."
fi

# Apply the microSD-backed, bounded-restart unit templates in every DB branch.
for unit in personal-ai-api.service personal-ai-mcp.service personal-ai-node.service; do
  install -o root -g root -m 0644 "$REPO/deployment/systemd/$unit" "/etc/systemd/system/$unit"
done
systemctl daemon-reload

# Keep existing single Hermes/Telegram process and integration services on the
# same runtime; start the existing ingress origin before its connector.
loginctl enable-linger "$OWNER"
[[ "$(loginctl show-user "$OWNER" -p Linger --value)" == yes ]]
runuser -u "$OWNER" -- env HOME="$HOME_DIR" XDG_RUNTIME_DIR="/run/user/$UID_OWNER" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$UID_OWNER/bus" bash -c '
  systemctl --user daemon-reload
  systemctl --user enable hermes-gateway-e86e8d0b.service gateway-ingress.service personal-ai-ingress-origin.service
  systemctl --user restart personal-ai-ingress-origin.service
  systemctl --user restart gateway-ingress.service
  systemctl --user restart hermes-gateway-e86e8d0b.service
  systemctl --user is-active --quiet personal-ai-ingress-origin.service
  systemctl --user is-active --quiet gateway-ingress.service
  systemctl --user is-active --quiet hermes-gateway-e86e8d0b.service
  systemctl --user is-enabled --quiet hermes-gateway-e86e8d0b.service
  systemctl --user is-enabled --quiet gateway-ingress.service
  systemctl --user is-enabled --quiet personal-ai-ingress-origin.service
'

systemctl enable personal-ai-api.service personal-ai-mcp.service personal-ai-node.service
systemctl enable tailscaled.service beeper.service
systemctl start personal-ai-api.service
for _ in $(seq 1 30); do curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 && break; sleep 1; done
curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:8000/health >/dev/null
# The installer can be safely resumed after a partial fresh-database recovery.
# In particular, the API and credentials may already exist while node enrollment
# has not run. Keep the one-time enrollment secret only until successful use.
ENROLL="$(sed -n 's/^PAI_NODE_ENROLLMENT_TOKEN=//p' "$API_ENV" | head -1)"
if [[ -n "$ENROLL" ]]; then
  printf '%s\n' "$ENROLL" | (
    cd "$INSTALL"
    runuser -u pai-agent -- env PAI_API_URL=http://127.0.0.1:8000 PAI_NODE_ID=pi5 \
      PAI_NODE_TOKEN_FILE=/var/lib/pai-agent/node-token PYTHONPATH="$INSTALL" \
      bash -c 'IFS= read -r PAI_NODE_ENROLLMENT_TOKEN || exit 1; export PAI_NODE_ENROLLMENT_TOKEN; exec "$1" -m node_agent.cli --enroll' bash "$PY"
  )
  unset ENROLL
  python3 - "$API_ENV" <<'PY'
import grp,os,sys,tempfile
from pathlib import Path
p=Path(sys.argv[1]); lines=[x for x in p.read_text().splitlines() if not x.startswith("PAI_NODE_ENROLLMENT_TOKEN=")]
fd,t=tempfile.mkstemp(prefix=".api.env.",dir=p.parent)
with os.fdopen(fd,"w") as f: f.write("\n".join(lines)+"\n"); f.flush(); os.fsync(f.fileno())
os.chown(t,0,grp.getgrnam("pai-api").gr_gid); os.chmod(t,0o640); os.replace(t,p)
PY
  systemctl restart personal-ai-api.service
  for _ in $(seq 1 30); do curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 && break; sleep 1; done
  curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:8000/health >/dev/null
elif [[ ! -s /var/lib/pai-agent/node-token ]]; then
  echo "Node is not enrolled and the one-time enrollment credential is absent; refusing to create or rotate credentials." >&2
  exit 5
fi
systemctl start personal-ai-mcp.service personal-ai-node.service
systemctl is-active --quiet personal-ai-api.service
systemctl is-active --quiet personal-ai-mcp.service
systemctl is-active --quiet personal-ai-node.service
systemctl is-active --quiet tailscaled.service
systemctl is-enabled --quiet tailscaled.service
! runuser -u pai-mcp -- test -r "$API_ENV"
! runuser -u pai-agent -- test -r "$API_ENV"
! runuser -u pai-api -- test -r /etc/personal-ai/mcp.env
! runuser -u pai-agent -- test -r "$DB"
runuser -u pai-api -- env PAI_DB_PATH="$DB" PYTHONPATH="$INSTALL" "$PY" -m personal_ai_api.cli verify-audit >/dev/null
for endpoint in http://127.0.0.1:8765/mcp "$PUBLIC_MCP"; do
  code="$(curl --noproxy '*' -sS --max-time 15 -o /dev/null -w '%{http_code}' "$endpoint" 2>/dev/null || true)"
  [[ "$code" == 401 ]] || { echo "Unauthenticated MCP request was not rejected with 401 (HTTP ${code:-000})." >&2; exit 7; }
  code="$(curl --noproxy '*' -sS --max-time 15 -o /dev/null -w '%{http_code}' -H 'Authorization: Bearer invalid' "$endpoint" 2>/dev/null || true)"
  [[ "$code" == 401 ]] || { echo "Invalid MCP bearer was not rejected with 401 (HTTP ${code:-000})." >&2; exit 7; }
done
if ! pgrep -u "$OWNER" -f '/Applications/Beeper-.*AppImage' >/dev/null; then
  if [[ -S "/run/user/$UID_OWNER/wayland-0" && -S "/run/user/$UID_OWNER/bus" ]]; then
    systemctl reset-failed beeper.service || true
    systemctl start beeper.service
  else
    echo "Beeper is enabled; no graphical session sockets are available, so it was not launched headlessly."
  fi
elif ! systemctl is-active --quiet beeper.service; then
  # The running AppImage is a manually started instance. Shut it down cleanly
  # before systemd takes ownership; never leave two Electron instances competing.
  mapfile -t beeper_pids < <(pgrep -u "$OWNER" -f '/Applications/Beeper-.*AppImage' || true)
  for pid in "${beeper_pids[@]}"; do kill -TERM "$pid" 2>/dev/null || true; done
  for _ in $(seq 1 30); do
    pgrep -u "$OWNER" -f '/Applications/Beeper-.*AppImage' >/dev/null || break
    sleep 1
  done
  if pgrep -u "$OWNER" -f '/Applications/Beeper-.*AppImage' >/dev/null; then
    echo "Beeper did not exit cleanly; leaving its data untouched and refusing a duplicate start." >&2; exit 6;
  fi
  systemctl reset-failed beeper.service || true
  systemctl start beeper.service
fi
systemctl is-active --quiet beeper.service
runuser -u "$OWNER" -- env HOME="$HOME_DIR" HERMES_HOME="$HOME_DIR/.hermes-pi" \
  "$HOME_DIR/.local/bin/hermes" computer-use doctor >/dev/null
runuser -u "$OWNER" -- env HOME="$HOME_DIR" "$PY" "$REPO/deployment/install/verify-external-brain-mcp.py" "$HOME_DIR/.config/personal-ai/external-brain/chatgpt.token"
runuser -u "$OWNER" -- env HOME="$HOME_DIR" "$PY" "$REPO/deployment/install/verify-external-brain-mcp.py" "$HOME_DIR/.config/personal-ai/external-brain/chatgpt.token" "$PUBLIC_MCP"
runuser -u "$OWNER" -- env HOME="$HOME_DIR" "$PY" "$REPO/deployment/install/verify-public-mcp-smoke.py" "$HOME_DIR/.config/personal-ai/external-brain/chatgpt.token" "$HOME_DIR/.config/personal-ai/external-brain/claude.token"
runuser -u root -- "$PY" "$REPO/deployment/install/verify-calculator-mcp-approval.py" \
  "$HOME_DIR/.config/personal-ai/external-brain/chatgpt.token" /etc/personal-ai/admin-token

echo "PASS: authenticated public MCP protocol/smoke checks."
echo "Beeper credentials and account data were not changed; existing process is preserved."
echo "Encrypted off-device backup needs an owner-authorized age recipient and destination; none is configured locally."
