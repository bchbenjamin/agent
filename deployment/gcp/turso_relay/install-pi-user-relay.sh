#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tailscale_ip=$(ip -4 -o addr show dev tailscale0 2>/dev/null | awk '{sub(/\/.*/, "", $4); print $4; exit}')
if [[ "$tailscale_ip" != "100.73.46.31" ]]; then
  echo "Refusing install: expected Pi Tailscale address 100.73.46.31" >&2
  exit 3
fi

install -d -m 0700 "$HOME/.local/lib/ai-gateway-turso-relay" "$HOME/.config/systemd/user"
install -m 0700 "$repo_dir/turso-tls-relay.py" "$HOME/.local/lib/ai-gateway-turso-relay/turso-tls-relay.py"
install -m 0600 "$repo_dir/turso-tls-relay.service" "$HOME/.config/systemd/user/ai-gateway-turso-relay.service"
systemctl --user daemon-reload
systemctl --user enable --now ai-gateway-turso-relay.service
systemctl --user --quiet is-active ai-gateway-turso-relay.service
echo "Restricted Turso TLS relay is active in the Pi user service manager."
