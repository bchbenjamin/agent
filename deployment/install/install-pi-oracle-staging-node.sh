#!/usr/bin/env bash
set -euo pipefail

# Add a second outbound node poller for isolated Oracle staging while keeping
# the production Pi poller and its configuration untouched. Both databases use
# the existing pi5 node identity and token, but maintain independent task queues
# and result spools. Remove this unit after the production relay cutover.

if [[ ${EUID} -ne 0 ]]; then
    echo "Run with sudo: bash $0" >&2
    exit 1
fi

readonly oracle_api="https://hermes-agent.tail7fd6e5.ts.net"
readonly source_env="/etc/personal-ai/node.env"
readonly target_env="/etc/personal-ai/node-oracle-staging.env"
readonly unit_source="$(dirname -- "$0")/../systemd/personal-ai-node-oracle-staging.service"
readonly unit_target="/etc/systemd/system/personal-ai-node-oracle-staging.service"
readonly token_file="/var/lib/pai-agent/node-token"

id pai-agent >/dev/null
systemctl is-active --quiet personal-ai-node.service || {
    echo "The existing production Pi node agent must remain active." >&2
    exit 1
}
[[ -r "$source_env" && -r "$token_file" ]] || {
    echo "Existing production node configuration or token is unavailable." >&2
    exit 1
}
[[ -f "$unit_source" ]] || {
    echo "Missing unit template: $unit_source" >&2
    exit 1
}

if ! command -v tailscale >/dev/null || ! tailscale status --json >/dev/null 2>&1; then
    echo "Tailscale must be authenticated before installing the staging poller." >&2
    exit 1
fi
curl --fail --silent --show-error --max-time 10 \
    "$oracle_api/health" >/dev/null || {
    echo "Oracle staging API is not reachable over the tailnet." >&2
    exit 1
}

install -d -o pai-agent -g pai-agent -m 0700 \
    /var/lib/pai-agent/oracle-staging-pending
install -o root -g pai-agent -m 0640 /dev/null "$target_env"
cat >"$target_env" <<EOF
PAI_API_URL=$oracle_api
PAI_NODE_ID=pi5
PAI_TAILSCALE_IP=100.73.46.31
PAI_NODE_TOKEN_FILE=$token_file
PAI_NODE_PENDING_DIR=/var/lib/pai-agent/oracle-staging-pending
EOF
chown root:pai-agent "$target_env"
chmod 0640 "$target_env"
install -o root -g root -m 0644 "$unit_source" "$unit_target"
systemd-analyze verify "$unit_target"
systemctl daemon-reload
systemctl enable --now personal-ai-node-oracle-staging.service

echo "Oracle staging node poller enabled. Production personal-ai-node.service was not changed."
