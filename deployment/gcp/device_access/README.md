# GCP device access relay

This is Project B, independent of `/opt/ai-gateway`. Tailscale remains the private network and identity layer. The Pi initiates an SSH reverse forward to the VPS; GCP listens on loopback for that forward, so the VPS does not need a public route into the Pi. Nginx listens only on the VPS Tailscale address at port 18080 and allows tailnet source ranges. The Nginx service runs as the unprivileged `device-access` account and has its own configuration, logs, and systemd lifecycle.

The initial route set is deliberately limited:

| Relay URL | Pi origin | Authentication boundary |
| --- | --- | --- |
| `http://ai-gateway-hermes:18080/pi/api/<approved-path>` | Caddy `api.hermes.bchbenjamin.in`, port 18080 | Caddy path allowlist and Hermes/Personal AI bearer authentication |
| `http://ai-gateway-hermes:18080/pi/mcp/mcp` | Caddy `mcp.hermes.bchbenjamin.in`, port 18080 | Caddy path allowlist and Personal AI scoped bearer token |

Hermes and Personal AI remain on the Pi. Beeper stays private on the Pi and is not directly mapped by this relay. To add a device, add a separately scoped reverse-forward service and a specific Nginx location. Never use an unrestricted path proxy or bind this listener to `0.0.0.0`, `[::]`, the VPC address, or the external IPv6 address. The Tailscale overlay encrypts transport; individual application credentials remain required at the origin.

## Optional public HTTPS ingress

The optional `device-access-cloudflared.service` is separate from both the Gateway and the private Nginx proxy. It uses a remotely managed Cloudflare Tunnel token from `/etc/device-access/cloudflared.token` (root-owned, group `device-access`, mode `0640`) and forces HTTP/2 transport because UDP/QUIC is unavailable from this VM. It is installed but not enabled until the token exists. The Cloudflare public-hostname origin should be `http://100.86.220.83:18080`; the origin proxy still permits only the Tailscale source ranges and the `/pi/api/` and `/pi/mcp/` paths. The Pi API/MCP bearers remain mandatory.

Use a new staging hostname first. Map the staging hostname to this origin in the Cloudflare Tunnel dashboard, then test unauthenticated and invalid credentials, valid scoped MCP initialization/tool calls, and the node-task path. Do not point production DNS at this relay until the replacement has passed tests. A named Tunnel needs a Cloudflare account, a domain in that account, and a connector token; no public IPv4, inbound firewall rule, router port-forward, or paid Access policy is required for the published app. If Cloudflare account authorization is unavailable, keep this service disabled and use the private Tailscale path. Cloudflare Quick Tunnels are temporary and unsuitable for production; they also do not support SSE.

The GCP-hosted deployment was smoke-tested with a temporary Quick Tunnel: missing/invalid Personal AI bearer requests received 401, valid scoped access received 200, and the actual MCP protocol discovered all 13 tools and completed a read-only `uptime` task on the Pi. The temporary tunnel was stopped, and no DNS record was changed. This does not validate named-tunnel persistence or SSE.

## Install

On GCP, transfer this directory from the Pi's checked-out `bchbenjamin/agent` repository and run `sudo bash install-gcp.sh`. The script installs Nginx, nftables, vnStat and cloudflared only if absent, prevents package post-install from starting Nginx's default public listener, installs the independent device-access units, and starts the egress guard timer. It does not create cloud resources or alter Google firewall rules. The Cloudflare Tunnel unit remains disabled unless its token file is present.

On the Pi, run `bash install-pi-tunnel-user.sh` as `bchbenjamin`. The user unit uses the existing Tailscale SSH identity and pinned MagicDNS host key; it stores no new private key or token. User lingering must be enabled. The only forwarded GCP listener is `127.0.0.1:18081`, forwarding to the Pi's loopback Caddy origin at `127.0.0.1:18080`.

## Egress guard

vnStat persistently monitors `ens4`. The independent systemd timer checks usage each minute. At 500 MiB it records a warning. At 700 MiB it drops other outbound packets on `ens4` using a dedicated nftables output chain. Tailscale-marked transport, GCP metadata, private VPC destinations, link-local IPv6 and replies to IAP SSH from `35.235.240.0/20` are exempt so the owner can recover. Missing or malformed vnStat data fails closed for ordinary Internet egress and logs the reason. A new UTC month clears the restriction after valid fresh counters are read.

This is a conservative local safeguard, not a cloud billing cap. It cannot count egress before vnStat was installed, traffic may cross a threshold between checks, traffic through exempt management paths is not limited, and traffic on other project resources shares account-level allowances. Google documents separate Compute Engine free egress and Standard Tier prices; the actual subnet/VM IPv6 network tier and current billing-account usage require authenticated Cloud Console/API access. Verify those before relying on a free allowance. Do not infer a universal free 200 GiB limit.

Test the kernel restriction without Internet traffic using `sudo /usr/local/sbin/device-access-egress-guard --self-test`. The self-test drops one datagram addressed only to RFC 5737 TEST-NET and removes its temporary nftables table.

## Operations and rollback

- Proxy: `sudo systemctl status device-access-proxy`; `sudo systemctl restart device-access-proxy`.
- Public tunnel: `sudo systemctl status device-access-cloudflared`; `sudo systemctl restart device-access-cloudflared`. It is independent of the AI Gateway and remains disabled without its protected token file.
- Egress monitor: `sudo systemctl status device-access-egress-guard.timer`; `sudo journalctl -u device-access-egress-guard.service`.
- Pi tunnel: `systemctl --user status device-access-pi-tunnel`; stop/disable it on the Pi to close the GCP loopback forward.
- Remove the relay by stopping/disabling `device-access-proxy.service`, removing its unit and `/etc/device-access/nginx.conf`; do not stop Tailscale.
- To recover after an accidental egress restriction, use Tailscale SSH or IAP SSH, run `sudo systemctl disable --now device-access-egress-guard.timer`, then `sudo nft delete table inet device_access_guard`. Inspect the counter and pricing before re-enabling.
- No AI Gateway unit is part of this relay. Stopping either service does not stop the other.
