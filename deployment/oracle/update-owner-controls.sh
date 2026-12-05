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
maintenance_exec=/usr/local/lib/coneale/execute-approved-maintenance.py
maintenance_stage=/usr/local/lib/coneale/stage-maintenance-release.py
maintenance_timer=/etc/systemd/system/coneale-maintenance.timer
maintenance_service=/etc/systemd/system/coneale-maintenance.service
maintenance_was_active=$(systemctl is-active coneale-maintenance.timer || true)
maintenance_was_enabled=$(systemctl is-enabled coneale-maintenance.timer || true)
install -d -o root -g root -m 0700 /var/lib/coneale-maintenance /var/lib/coneale-maintenance/releases
exec 9>/var/lib/coneale-maintenance/executor.lock
flock -xn 9 || { echo 'An approved maintenance job is executing.' >&2; exit 1; }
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
 control-plane/config.py
 control-plane/approval_policy.py
 control-plane/authorization/scopes.py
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
auth_files=(approval-bridge.js same-bot-relay.js interaction-ui.js policy.js server.js)
for f in "${api_files[@]}"; do [[ -f "$stage/$f" && ! -L "$stage/$f" ]]; done
for f in "$maintenance_exec" "$maintenance_stage" "$maintenance_timer" "$maintenance_service"; do
 [[ -f "$stage/deployment/oracle/${f##*/}" && ! -L "$stage/deployment/oracle/${f##*/}" ]]
done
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
 # Reuse the already-authenticated Hermes bot configuration without printing
 # or copying its token through terminal output. Only root reads this 0600 file.
 bot_token=$(python3 - /home/opc/.hermes-pi/.env <<'PY'
import pathlib,re,shlex,stat,sys
p=pathlib.Path(sys.argv[1])
try:
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=1000 or stat.S_IMODE(st.st_mode)&0o077:
        raise ValueError()
    found=[]
    for line in p.read_text().splitlines():
        key,sep,value=line.partition('=')
        if sep and key.strip()=='TELEGRAM_BOT_TOKEN':
            value=value.strip()
            if value.startswith(('"',"'")):
                parsed=shlex.split(value,comments=False,posix=True)
                if len(parsed)!=1: raise ValueError()
                value=parsed[0]
            found.append(value)
    if len(found)!=1 or not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+',found[0]):
        raise ValueError()
    print(found[0])
except Exception:
    raise SystemExit(1)
PY
  ) || bot_token=''
 if [[ ! "$bot_token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
  read -r -s -p 'Existing Hermes Telegram bot token (hidden): ' bot_token
  printf '\n'
 fi
 [[ "$bot_token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || { echo 'Invalid token format.' >&2; exit 1; }
fi
read -r -p 'Your verified private Telegram chat ID (positive numeric ID): ' chat
[[ "$chat" =~ ^[1-9][0-9]{0,19}$ ]] || { echo 'A private owner chat ID is required.' >&2; exit 1; }
backup=$(mktemp -d /var/backups/hermes-owner-controls.XXXXXX)
chmod 700 "$backup"
# tailscale0 has no explicit firewalld zone on current Oracle Linux hosts, so
# packets fall through the default public zone. Permit only the GCP Tailscale
# peer to reach the public-issuer upstream port. Introspection (18084) remains
# private to the Oracle resource server and is deliberately not opened here.
firewall-cmd --state >/dev/null
fw_zone=$(firewall-cmd --get-zone-of-interface=tailscale0 2>/dev/null || true)
if [[ ! "$fw_zone" =~ ^[A-Za-z0-9_-]+$ ]]; then fw_zone=$(firewall-cmd --get-default-zone); fi
[[ "$fw_zone" =~ ^[A-Za-z0-9_-]+$ ]] || { echo 'Could not determine the active firewalld zone for Tailscale.' >&2; exit 1; }
fw_rule='rule family="ipv4" source address="100.86.220.83/32" port port="18083" protocol="tcp" accept'
firewall-cmd --list-all-zones > "$backup/firewall-before.txt"
chmod 0600 "$backup/firewall-before.txt"
if [[ -f "/etc/firewalld/zones/$fw_zone.xml" ]]; then
 cp -a "/etc/firewalld/zones/$fw_zone.xml" "$backup/firewalld-zone-before.xml"
fi
if ! firewall-cmd --permanent --zone="$fw_zone" --query-rich-rule="$fw_rule" >/dev/null; then
 firewall-cmd --permanent --zone="$fw_zone" --add-rich-rule="$fw_rule" >/dev/null
fi
if ! firewall-cmd --zone="$fw_zone" --query-rich-rule="$fw_rule" >/dev/null; then
 firewall-cmd --zone="$fw_zone" --add-rich-rule="$fw_rule" >/dev/null
fi
echo "Firewalld permits TCP/18083 only from GCP Tailscale peer 100.86.220.83 in zone $fw_zone."
paths=("$authenv" "$apienv" "$approvalfile" "$botfile"
 /var/lib/hermes-auth/same-bot-approvals.json "$maintenance_exec" "$maintenance_stage" "$maintenance_timer" "$maintenance_service")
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
phase=configuration
# Probes consume the entire response into a protected file. In particular,
# curl | grep -q can close its pipe early and make pipefail reject a valid page.
probe_dir="$backup/probes"
mkdir -m 700 "$probe_dir"
probe_services() {
 local unit
 for unit in personal-ai-api personal-ai-mcp hermes-auth; do
  if ! systemctl is-active --quiet "$unit.service"; then echo "Service $unit is not active" >&2; return 1; fi
 done
}
probe_mcp() {
 local status
 status=$(curl -q --noproxy '*' -sS --max-time 4 -o /dev/null -w '%{http_code}' http://127.0.0.1:8765/mcp) || { echo 'MCP connection failed' >&2; return 1; }
 [[ "$status" == 401 ]] || { echo "MCP unauthorized probe: HTTP $status (expected 401)" >&2; return 1; }
}
probe_auth_health() {
 local expected="${1:-}" status
 status=$(curl -q --noproxy '*' -sS --max-time 4 -o "$probe_dir/health.json" -w '%{http_code}' http://100.124.153.66:18083/health) || { echo 'Private OAuth health connection failed' >&2; return 1; }
 [[ "$status" == 200 ]] || { echo "Private OAuth health: HTTP $status" >&2; return 1; }
 python3 - "$probe_dir/health.json" "$expected" <<'PY'
import json,sys
try:
    with open(sys.argv[1]) as f: data=json.load(f)
    assert data.get("status")=="ok"
    assert not sys.argv[2] or data.get("revision")==sys.argv[2]
except Exception:
    raise SystemExit("OAuth health response has wrong status or revision")
PY
}
probe_portal() {
 local kind="$1" status
 local args=()
 if [[ "$kind" == private ]]; then
  args=(--noproxy '*' -H 'Host: relay-gcp.bchbenjamin.in' -H 'X-Forwarded-Host: relay-gcp.bchbenjamin.in' -H 'X-Forwarded-Proto: https' http://100.124.153.66:18083/pi/auth/approvals)
 else
  args=(https://relay-gcp.bchbenjamin.in/pi/auth/approvals)
 fi
 status=$(curl -q -sS --max-time 8 -o "$probe_dir/portal-$kind.html" -w '%{http_code}' "${args[@]}") || { echo "$kind approval portal connection failed" >&2; return 1; }
 [[ "$status" == 200 ]] || { echo "$kind approval portal: HTTP $status" >&2; return 1; }
 if ! grep -Fq 'Task approvals' "$probe_dir/portal-$kind.html" || ! grep -Fq 'Verify your identity' "$probe_dir/portal-$kind.html"; then
  echo "$kind approval portal: HTTP 200 but owner login page not recognized" >&2; return 1
 fi
}
wait_api() {
 for _ in $(seq 1 30); do
  if curl -q --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 && systemctl is-active --quiet personal-ai-api; then return 0; fi
  sleep 1
 done
 echo 'API health check failed' >&2
 return 1
}
rollback() {
  trap - ERR INT TERM
  set +e
  echo "Installation failed in phase $phase; restoring files from $backup" >&2
  if [[ "$maintenance_was_enabled" != enabled ]]; then
   systemctl disable --now coneale-maintenance.timer >/dev/null 2>&1
  fi
  for p in "${paths[@]}"; do
   if [[ -f "$backup$p" ]]; then cp -a "$backup$p" "$p"; else rm -f -- "$p"; fi
  done
  if [[ "$issued" == 1 ]]; then
   runuser -u pai-api -- env PAI_DB_PATH="$db" PYTHONPATH="$api" "$api/.venv/bin/python" -m personal_ai_api.cli revoke-client --client-id "$client" >/dev/null
  fi
  local restore_ok=1
  systemctl daemon-reload || restore_ok=0
  if [[ "$maintenance_was_active" == active ]]; then
   systemctl start coneale-maintenance.timer || restore_ok=0
  fi
  for unit in personal-ai-api personal-ai-mcp hermes-auth; do
    systemctl reset-failed "$unit.service" || restore_ok=0
  done
  systemctl restart personal-ai-api.service || restore_ok=0
  wait_api || restore_ok=0
  systemctl reset-failed personal-ai-mcp.service || restore_ok=0
  systemctl restart personal-ai-mcp.service || restore_ok=0
  systemctl reset-failed hermes-auth.service || restore_ok=0
  systemctl restart hermes-auth.service || restore_ok=0
  local ready=0
  for _ in $(seq 1 30); do
    if probe_services && probe_mcp && probe_auth_health; then ready=1; break; fi
    sleep 2
  done
  if [[ "$restore_ok" == 1 && "$ready" == 1 ]]; then
    echo "Rollback restored previous files and verified API/MCP/OAuth health. Recovery files: $backup" >&2
  else
    echo "Rollback health NOT verified. Recovery files: $backup" >&2
    systemctl show personal-ai-api personal-ai-mcp hermes-auth -p Id -p ActiveState -p Result >&2
  fi
  exit 1
}
trap rollback ERR INT TERM
if [[ "$maintenance_was_active" == active ]]; then systemctl stop coneale-maintenance.timer; fi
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
# Preserve the active approval credential when it already has the exact
# private service identity and one required scope. Rotating it on every
# upgrade would invalidate persisted Telegram callback state and could
# duplicate a still-pending notification.
reuse_approval=0
if [[ -e "$approvalfile" ]]; then
 [[ -f "$approvalfile" && ! -L "$approvalfile" && $(stat -c '%u:%g:%a' "$approvalfile") == "0:$(getent group hermes-auth | cut -d: -f3):640" ]] || { echo 'Existing approval credential file has unsafe ownership or permissions; stop for owner review.' >&2; false; }
 if python3 - "$approvalfile" <<'PY'
import json,pathlib,sys,urllib.request
try:
    token=pathlib.Path(sys.argv[1]).read_text().strip()
    req=urllib.request.Request("http://127.0.0.1:8000/v1/auth/me",headers={"Authorization":"Bearer "+token})
    with urllib.request.urlopen(req,timeout=6) as r: data=json.load(r)
    if not str(data.get("client_id","")).startswith("owner-approval-bridge-") or data.get("client_type")=="external-brain" or set(data.get("scopes",[]))!={"tasks:approve"}:
        raise ValueError()
except Exception:
    raise SystemExit(1)
PY
 then reuse_approval=1; fi
fi
if [[ "$reuse_approval" == 0 ]]; then
 # Dedicated non-external identity, scoped only to owner task decisions.
 # Never send this credential to a chatbot or put it in environment output.
 issued=1
 runuser -u pai-api -- env PAI_DB_PATH="$db" PYTHONPATH="$api" "$api/.venv/bin/python" -m personal_ai_api.cli issue-token \
  --client-id "$client" --client-type admin --user owner --scopes tasks:approve > "$backup/new-api-token"
 [[ -s "$backup/new-api-token" ]]
 install -o root -g hermes-auth -m 0640 "$backup/new-api-token" "$approvalfile"
 rm -f "$backup/new-api-token"
fi
for f in "${api_files[@]}"; do
 install -o root -g root -m 0644 "$stage/$f" "$api/$f"
done
for f in "${auth_files[@]}"; do
 install -o root -g hermes-auth -m 0644 "$stage/deployment/gcp/hermes_auth/src/$f" "$auth/src/$f"
done
install -d -o root -g root -m 0755 /usr/local/lib/coneale
for entry in "$maintenance_exec" "$maintenance_stage"; do
 install -o root -g root -m 0755 "$stage/deployment/oracle/${entry##*/}" "$entry"
done
for unit in "$maintenance_timer" "$maintenance_service"; do
 install -o root -g root -m 0644 "$stage/deployment/oracle/${unit##*/}" "$unit"
done
systemctl daemon-reload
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
 "PAI_APPROVAL_STATE_FILE":"",
 "PAI_ROUTINE_APPROVAL_BOT_TOKEN_FILE":"",
 "PAI_SAME_BOT_APPROVALS":"1",
})
update(sys.argv[2],{"PAI_OWNER_APPROVAL_URL":"https://relay-gcp.bchbenjamin.in/pi/auth/approvals", "PAI_TELEGRAM_APPROVALS":"1", "PAI_MAINTENANCE_EXECUTOR":"1"})
PY
# Sequential production restarts; no build or test workload on Oracle.
phase=api-restart
systemctl reset-failed personal-ai-api.service personal-ai-mcp.service hermes-auth.service
systemctl restart personal-ai-api.service
wait_api
phase=approval-identity
python3 - "$approvalfile" <<'PY'
import json,pathlib,sys,urllib.request
token=pathlib.Path(sys.argv[1]).read_text().strip()
req=urllib.request.Request("http://127.0.0.1:8000/v1/auth/me",headers={"Authorization":"Bearer "+token})
with urllib.request.urlopen(req,timeout=8) as r: identity=json.load(r)
if set(identity.get("scopes",[]))!={"tasks:approve"} or identity.get("client_type")=="external-brain":
    raise SystemExit("Unexpected approval-service permissions.")
print("Approval service identity verified.")
PY
phase=mcp-restart
systemctl reset-failed personal-ai-mcp.service
systemctl restart personal-ai-mcp.service
phase=oauth-restart
systemctl reset-failed hermes-auth.service
systemctl restart hermes-auth.service
phase=readiness
healthy=0
for _ in $(seq 1 30); do
 if probe_services && probe_mcp && probe_auth_health owner-controls-v7 && probe_portal private && probe_portal public; then
  healthy=1; break
 fi
 sleep 2
done
if [[ "$healthy" != 1 ]]; then
  echo "Final readiness check failed; individual probe results:" >&2
  probe_services || true
  probe_mcp || true
  probe_auth_health owner-controls-v7 || true
  probe_portal private || true
  probe_portal public || true
  false
fi
phase=maintenance-timer
systemctl enable --now coneale-maintenance.timer
systemctl is-active --quiet coneale-maintenance.timer
trap - ERR INT TERM
echo "Installed owner controls release $release. Backup: $backup"
echo "API, MCP unauthorized rejection, OAuth revision and private/public approval portals verified."
echo "The Coneale maintenance timer is active. Use the existing Telegram bot to review eligible requests."
# Core web controls are installed, independent of native gateway integration.
# The native transport helper has its own rollback and only changes Telegram polling.
if bash "$stage/deployment/oracle/install-same-bot-transport.sh" "$stage" "$backup"; then
 echo 'Existing Hermes Telegram bot polling relay verified. Test a real owner button before declaring approvals complete.'
else
 echo 'Native Telegram transport was not enabled. Existing web approval links remain available; inspect the native transport diagnostics.' >&2
fi
