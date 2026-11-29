#!/usr/bin/env bash
set -Eeuo pipefail

[[ $EUID -ne 0 ]] || { echo "Run as the ordinary Pi user, without sudo." >&2; exit 2; }
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
install -d -m 0700 "$unit_dir"
install -d -m 0700 "$HOME/.local/state"
install -m 0644 "$(dirname "$0")/pi-reverse-tunnel.service" "$unit_dir/device-access-pi-tunnel.service"

linger="$(loginctl show-user "$USER" -p Linger --value 2>/dev/null || true)"
[[ "$linger" == yes ]] || { echo "User lingering must be enabled for the Pi account before this tunnel can start at boot." >&2; exit 3; }
systemctl --user daemon-reload
systemctl --user enable --now device-access-pi-tunnel.service
systemctl --user is-active --quiet device-access-pi-tunnel.service
echo "Pi reverse tunnel is enabled in the existing lingering user manager."
