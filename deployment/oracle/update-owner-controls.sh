#!/usr/bin/env bash
# Owner-local bootstrap only. Never invoke through an external MCP worker.
# Reviewed release source and existing production dependencies are required.
set -Eeuo pipefail
umask 077
[[ $(id -u) == 0 ]] || { echo 'Run this installer in your own administrator session on Oracle.' >&2; exit 1; }
[[ $(hostname -s) == hermes-network-vnic ]] || { echo 'Wrong production host.' >&2; exit 1; }
[[ $(tailscale ip -4) == 100.124.153.66 ]] || { echo 'Unexpected Oracle tailnet address.' >&2; exit 1; }
stage=$(realpath -- "${1:?Supply the extracted reviewed release directory}")
[[ -d "$stage" && -f "$stage/RELEASE" ]] || { echo 'Missing release manifest.' >&2; exit 1; }
release=$(cat "$stage/RELEASE")
[[ "$release" =~ ^[0-9a-f]{40}$ ]] || { echo 'Invalid release identifier.' >&2; exit 1; }
[[ -t 0 ]] || { echo 'Interactive owner session required.' >&2; exit 1; }
echo "Oracle owner-controls bootstrap: $release"
echo 'Updates API, MCP and OAuth source only; preserves the existing databases, credentials and service units.'
read -r -p 'Type the full reviewed release SHA to authorize installation: ' confirmation
[[ "$confirmation" == "$release" ]] || { echo 'Not authorized.' >&2; exit 1; }

api=/opt/personal-ai
auth=/opt/hermes-auth
authenv=/etc/hermes-auth/hermes-auth.env
apienv=/etc/personal-ai/api.env
approvalfile=/etc/hermes-auth/approval-api-token
botfile=/etc/hermes-auth/approval-telegram-token
node=/opt/node-v24.22.3-linux-x64/bin/node
[[ -x "$node" && -x "$api/.venv/bin/python" && -f "$authenv" && -f "$apienv" ]]
for unit in personal-ai-api personal-ai-mcp hermes-auth; do systemctl is-active --quiet "$unit"; done
# No production dependency installation or changes to package versions.
cmp -s "$stage/deployment/gcp/hermes_auth/package-lock.json" "$auth/package-lock.json" || {
  echo 'OAuth dependency lockfile differs. Stop and review the release dependency changes.' >&2; exit 1;
}
api_files=(
 control-plane/execution_placement.py
 control-plane/owner_maintenance.py
 control-plane/storage.py
 control-plane/task-router/router.py
 personal-ai-api/routes/nodes.py
 personal-ai-api/routes/tasks.py
 pai_mcp/server.py
 pai_mcp/adapter.py
 pai_mcp/instructions.py
 pai_mcp/capability_catalog.json
)
auth_files=(approval-bridge.js interaction-ui.js policy.js server.js)
for f in "${api_files[@]}"; do [[ -f "$stage/$f" && ! -L "$stage/$f" ]]; done
for f in "${auth_files[@]}"; do
 [[ -f "$stage/deployment/gcp/hermes_auth/src/$f" && ! -L "$stage/deployment/gcp/hermes_auth/src/$f" ]]
 "$node" --check "$stage/deployment/gcp/hermes_auth/src/$f"
done
# Read only the database location; never source or display the environment file.
db=$(python3 - "$apienv" <<'PY'
import pathlib,shlex,sys
values=[]
for line in pathlib.Path(sys.argv[1]).read_text().splitlines():
    if line.startswith("PAI_DB_PATH="):
        values.extend(shlex.split(line.split("=",1)[1]))
if len(values)!=1 or not values[0].startswith("/") or not pathlib.Path(values[0]).is_file():
    raise SystemExit("Expected existing absolute PAI_DB_PATH in API environment")
print(values[0])
PY
)
# Existing bot token file is reused, otherwise owner enters it privately.
if [[ -f "$botfile" ]]; then
 [[ ! -L "$botfile" && $(stat -c %u "$botfile") == 0 ]] || exit 1
else
 read -r -s -p 'Existing Hermes Telegram bot token (hidden): ' bot_token
 printf '\n'
 [[ "$bot_token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || { echo 'Invalid token format.' >&2; exit 1; }
fi
read -r -p 'Your verified private Telegram chat ID (positive numeric ID): ' chat
[[ "$chat" =~ ^[1-9][0-9]{0,19}$ ]] || { echo 'A private owner chat ID is required.' >&2; exit 1; }
backup=$(mktemp -d /var/backups/hermes-owner-controls.XXXXXX)
chmod 700 "$backup"
paths=("$authenv" "$apienv" "$approvalfile" "$botfile")
for f in "${api_files[@]}"; do paths+=("$api/$f"); done
for f in "${auth_files[@]}"; do paths+=("$auth/src/$f"); done
for p in "${paths[@]}"; do
 if [[ -e "$p" ]]; then
  [[ -f "$p" && ! -L "$p" ]] || { echo "Unexpected destination type: $p" >&2; exit 1; }
  cp -a --parents "$p" "$backup"
 fi
done
printf '%s\n' "$release" > "$backup/RELEASE"
client="owner-approval-bridge-$(date -u +%Y%m%dT%H%M%S)-$$"
issued=0
rollback() {
  trap - ERR INT TERM
  set +e
  echo "Installation interrupted; restoring files from $backup" >&2
  for p in "${paths[@]}"; do
   if [[ -f "$backup$p" ]]; then cp -a "$backup$p" "$p"; else rm -f -- "$p"; fi
  done
  if [[ "$issued" == 1 ]]; then
   runuser -u pai-api -- env PAI_DB_PATH="$db" PYTHONPATH="$api" "$api/.venv/bin/python" -m personal_ai_api.cli revoke-client --client-id "$client" >/dev/null
  fi
  systemctl restart personal-ai-api.service
  systemctl restart personal-ai-mcp.service
  systemctl restart hermes-auth.service
  echo "Rollback attempted; verify service health. Recovery files: $backup" >&2
  exit 1
}
trap rollback ERR INT TERM
if [[ ! -f "$botfile" ]]; then
 printf '%s\n' "$bot_token" > "$backup/new-bot-token"
 unset bot_token
 install -o root -g hermes-auth -m 0640 "$backup/new-bot-token" "$botfile"
 rm -f "$backup/new-bot-token"
fi
# Verify the existing bot can address exactly the selected private chat.
# No token or remote response body is printed.
python3 - "$botfile" "$chat" <<'PY'
import json,pathlib,sys,urllib.parse,urllib.request
token=pathlib.Path(sys.argv[1]).read_text().strip()
chat=sys.argv[2]
try:
    url="https://api.telegram.org/bot"+token+"/getChat"
    with urllib.request.urlopen(url, data=urllib.parse.urlencode({"chat_id":chat}).encode(), timeout=12) as r:
        response=json.load(r)
    if not response.get("ok") or response["result"]["type"]!="private" or str(response["result"]["id"])!=chat:
        raise ValueError()
except Exception:
    raise SystemExit("Could not verify that private Telegram chat. Open the existing bot and verify the ID.")
print("Owner private Telegram chat verified.")
PY
# Dedicated non-external identity, scoped only to owner task decisions.
# Never send this credential to a chatbot or put it in environment output.
issued=1
runuser -u pai-api -- env PAI_DB_PATH="$db" PYTHONPATH="$api" "$api/.venv/bin/python" -m personal_ai_api.cli issue-token \
 --client-id "$client" --client-type admin --user owner --scopes tasks:approve > "$backup/new-api-token"
[[ -s "$backup/new-api-token" ]]
install -o root -g hermes-auth -m 0640 "$backup/new-api-token" "$approvalfile"
rm -f "$backup/new-api-token"
for f in "${api_files[@]}"; do
 install -o root -g root -m 0644 "$stage/$f" "$api/$f"
done
for f in "${auth_files[@]}"; do
 install -o root -g hermes-auth -m 0644 "$stage/deployment/gcp/hermes_auth/src/$f" "$auth/src/$f"
done
# Keep unrelated environment settings and permissions; atomically replace just
# the relevant approval configuration keys.
python3 - "$authenv" "$apienv" "$chat" <<'PY'
import os,pathlib,sys,tempfile
def update(name,values):
    p=pathlib.Path(name)
    st=p.stat()
    lines=[line for line in p.read_text().splitlines() if line.split("=",1)[0] not in values]
    lines.extend(k+"="+v for k,v in values.items())
    fd,tmp=tempfile.mkstemp(prefix=".owner-controls-",dir=p.parent)
    try:
        os.fchmod(fd,st.st_mode & 0o777)
        os.fchown(fd,st.st_uid,st.st_gid)
        with os.fdopen(fd,"w") as f:
            f.write("\n".join(lines)+"\n")
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
update(sys.argv[1],{
 "PAI_APPROVAL_TOKEN_FILE":"/etc/hermes-auth/approval-api-token",
 "PAI_APPROVAL_TELEGRAM_BOT_TOKEN_FILE":"/etc/hermes-auth/approval-telegram-token",
 "PAI_APPROVAL_TELEGRAM_OWNER_CHAT":sys.argv[3],
 "PAI_APPROVAL_STATE_FILE":"/var/lib/hermes-auth/approval-notifications.json",
})
update(sys.argv[2],{"PAI_OWNER_APPROVAL_URL":"https://relay-gcp.bchbenjamin.in/pi/auth/approvals"})
PY
# Sequential production restarts; no build or test workload on Oracle.
systemctl restart personal-ai-api.service
wait_api() {
 for _ in $(seq 1 30); do
  if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 && systemctl is-active --quiet personal-ai-api; then return 0; fi
  sleep 1
 done
 return 1
}
wait_api
python3 - "$approvalfile" <<'PY'
import json,pathlib,sys,urllib.request
token=pathlib.Path(sys.argv[1]).read_text().strip()
req=urllib.request.Request("http://127.0.0.1:8000/v1/auth/me",headers={"Authorization":"Bearer "+token})
with urllib.request.urlopen(req,timeout=8) as r: identity=json.load(r)
if set(identity.get("scopes",[]))!={"tasks:approve"} or identity.get("client_type")=="external-brain":
    raise SystemExit("Unexpected approval-service permissions.")
print("Approval service identity verified.")
PY
systemctl restart personal-ai-mcp.service
systemctl restart hermes-auth.service
healthy=0
for _ in $(seq 1 40); do
 if systemctl is-active --quiet hermes-auth && systemctl is-active --quiet personal-ai-mcp &&
 [[ $(curl --noproxy '*' -s --max-time 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8765/mcp) == 401 ]] &&
 curl --noproxy '*' -fsS --max-time 3 http://100.124.153.66:18083/health 2>/dev/null | grep -q 'owner-controls-v2' &&
 curl -fsS --max-time 8 https://relay-gcp.bchbenjamin.in/pi/auth/approvals 2>/dev/null | grep -q 'Task approvals'; then
  healthy=1; break
 fi
 sleep 1
done
[[ "$healthy" == 1 ]]
trap - ERR INT TERM
echo "Installed owner controls release $release. Backup: $backup"
echo "API, MCP unauthorized rejection, OAuth revision and public approval portal verified."
echo "Review pending tasks: https://relay-gcp.bchbenjamin.in/pi/auth/approvals"
echo "Verify actual Telegram notifications and an owner-controlled OAuth flow before declaring complete."
