#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID -eq 0 ]] || { echo "Run this installer with sudo on the GCP VM." >&2; exit 2; }
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TAILSCALE_IP="$(tailscale ip -4 | head -n1)"
[[ "$TAILSCALE_IP" == 100.* ]] || { echo "Tailscale IPv4 address is unavailable; refusing to bind the proxy." >&2; exit 3; }
[[ -d /sys/class/net/ens4 ]] || { echo "Expected GCP NIC ens4 is absent; refusing egress accounting on the wrong interface." >&2; exit 3; }
systemctl is-active --quiet tailscaled || { echo "Tailscale must be active before installing the private listener." >&2; exit 3; }

if ! command -v nginx >/dev/null 2>&1; then
  systemctl mask --runtime nginx.service
  trap 'systemctl unmask --runtime nginx.service >/dev/null 2>&1 || true' EXIT
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y nginx nftables
  systemctl stop nginx.service >/dev/null 2>&1 || true
  systemctl unmask --runtime nginx.service
  trap - EXIT
fi
if ! command -v nft >/dev/null 2>&1; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y nftables
fi
if ! command -v cloudflared >/dev/null 2>&1; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl
  install -d -m 0755 /usr/share/keyrings
  curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg
  chmod 0644 /usr/share/keyrings/cloudflare-main.gpg
  printf '%s\n' 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' > /etc/apt/sources.list.d/cloudflared.list
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y cloudflared
fi

if ! getent passwd device-access >/dev/null; then
  useradd --system --home-dir /var/lib/device-access --no-create-home --shell /usr/sbin/nologin device-access
fi
install -d -o root -g device-access -m 0750 /etc/device-access
install -d -o device-access -g device-access -m 0750 /var/log/device-access /var/lib/device-access
install -o root -g device-access -m 0640 "$SCRIPT_DIR/nginx.conf" /etc/device-access/nginx.conf
if [[ -f "$SCRIPT_DIR/../ai_gateway/gateway-staging.nginx.conf" ]]; then
  install -o root -g device-access -m 0640 "$SCRIPT_DIR/../ai_gateway/gateway-staging.nginx.conf" /etc/device-access/ai-gateway-staging.conf
elif [[ ! -e /etc/device-access/ai-gateway-staging.conf ]]; then
  # Keep the standalone device relay installable when its optional Gateway
  # staging snippet was not included in the transferred bundle.
  install -o root -g device-access -m 0640 /dev/null /etc/device-access/ai-gateway-staging.conf
fi
python3 - "$TAILSCALE_IP" /etc/device-access/nginx.conf <<'PY'
from pathlib import Path
import sys
ip, path = sys.argv[1:]
p = Path(path)
s = p.read_text()
s = s.replace("listen 100.86.220.83:18080;", f"listen {ip}:18080;")
p.write_text(s)
PY
install -o root -g root -m 0644 "$SCRIPT_DIR/device-access-proxy.service" /etc/systemd/system/device-access-proxy.service
install -o root -g root -m 0755 "$SCRIPT_DIR/egress_guard.py" /usr/local/sbin/device-access-egress-guard
install -o root -g root -m 0644 "$SCRIPT_DIR/device-access-egress-guard.service" /etc/systemd/system/device-access-egress-guard.service
install -o root -g root -m 0644 "$SCRIPT_DIR/device-access-egress-guard.timer" /etc/systemd/system/device-access-egress-guard.timer
install -o root -g root -m 0644 "$SCRIPT_DIR/device-access-cloudflared.service" /etc/systemd/system/device-access-cloudflared.service
install -o root -g root -m 0644 "$SCRIPT_DIR/logrotate-device-access" /etc/logrotate.d/device-access
systemctl daemon-reload
nginx -t -c /etc/device-access/nginx.conf
chown -R device-access:device-access /var/lib/device-access /var/log/device-access
chmod 0750 /var/lib/device-access /var/log/device-access
systemctl stop device-access-proxy.service >/dev/null 2>&1 || true
systemctl reset-failed device-access-proxy.service >/dev/null 2>&1 || true
systemctl enable --now device-access-proxy.service
systemctl enable --now vnstat.service device-access-egress-guard.timer
systemctl start device-access-egress-guard.service
if [[ -s /etc/device-access/cloudflared.token ]]; then
  chown root:device-access /etc/device-access/cloudflared.token
  chmod 0640 /etc/device-access/cloudflared.token
  systemctl enable --now device-access-cloudflared.service
else
  echo "Cloudflare named tunnel is staged but not enabled: /etc/device-access/cloudflared.token is absent."
fi
systemctl is-active --quiet device-access-proxy.service
systemctl is-active --quiet device-access-egress-guard.timer
echo "Private device proxy listens only on ${TAILSCALE_IP}:18080. No public DNS, port or forwarding was created."
