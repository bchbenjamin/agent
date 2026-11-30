# GCP device access relay

This is Project B, independent of `/opt/ai-gateway`. Tailscale remains the private network and identity layer. The Pi initiates an SSH reverse forward to the VPS; GCP listens on loopback for that forward, so the VPS does not need a public route into the Pi. Nginx listens only on the VPS Tailscale address at port 18080 and allows tailnet source ranges. The Nginx service runs as the unprivileged `device-access` account and has its own configuration, logs, and systemd lifecycle.

The initial route set is deliberately limited:

| Relay URL | Pi origin | Authentication boundary |
| --- | --- | --- |
| `http://ai-gateway-hermes:18080/pi/api/<approved-path>` | Caddy `api.hermes.bchbenjamin.in`, port 18080 | Caddy path allowlist and Hermes/Personal AI bearer authentication |
| `http://ai-gateway-hermes:18080/pi/mcp/mcp` | Caddy `mcp.hermes.bchbenjamin.in`, port 18080 | Caddy path allowlist and Personal AI scoped bearer token |

The existing staging hostname also supports the separately allowlisted AI Gateway routes at `https://relay-gcp.bchbenjamin.in/gateway/`. This edge mapping is only a shared Cloudflare/Nginx entry point: the Gateway is a separate unprivileged systemd service bound to loopback `127.0.0.1:18082`, with its own environment, state, logs, and lifecycle. `/gateway/` accepts only Claude Messages/model/capabilities, Codex Responses/Chat Completions/model/capabilities, unified model discovery, and health; other paths (including admin and device ingress routes) return 404. The inference client bearer is still validated by the Gateway. The Nginx staging snippet disables proxy buffering for SSE. Do not add AI Gateway paths to production DNS until staging acceptance passes.

Hermes and Personal AI remain on the Pi. Beeper stays private on the Pi and is not directly mapped by this relay. To add a device, add a separately scoped reverse-forward service and a specific Nginx location. Never use an unrestricted path proxy or bind this listener to `0.0.0.0`, `[::]`, the VPC address, or the external IPv6 address. The Tailscale overlay encrypts transport; individual application credentials remain required at the origin.

## Optional public HTTPS ingress

The `device-access-cloudflared.service` is separate from both the Gateway and private Nginx proxy. It uses the remotely managed `gcp-device-relay` token from `/etc/device-access/cloudflared.token` (root-owned, group `device-access`, mode `0640`) and forces HTTP/2 transport. UDP/QUIC prechecks fail on this VM, while four HTTP/2 tunnel connections register successfully over IPv6. The Cloudflare public-hostname origin is `http://100.86.220.83:18080`; Nginx itself listens only on the Tailscale address. Pi API/MCP bearer authentication remains mandatory.

Use a new staging hostname first. Map the staging hostname to this origin in the Cloudflare Tunnel dashboard, then test unauthenticated and invalid credentials, valid scoped MCP initialization/tool calls, and the node-task path. Do not point production DNS at this relay until the replacement has passed tests. A named Tunnel needs a Cloudflare account, a domain in that account, and a connector token; no public IPv4, inbound firewall rule, router port-forward, or paid Access policy is required for the published app. If Cloudflare account authorization is unavailable, keep this service disabled and use the private Tailscale path. Cloudflare Quick Tunnels are temporary and unsuitable for production; they also do not support SSE.

The named staging tunnel `relay-gcp.bchbenjamin.in` is active. Through its HTTPS `/pi/mcp/mcp` route, missing and invalid bearers returned 401; an existing scoped credential initialized MCP, discovered all 13 tools, found the Pi online, and completed an actual read-only `uptime` task. Production DNS was not changed. Cloudflare currently issues a managed challenge (HTTP 403, `cf-mitigated: challenge`) on `/gateway/*` before reaching Nginx; it has not been bypassed. Public inference testing is therefore blocked at the Cloudflare edge, while private Tailscale Gateway tests work.

## Install

On GCP, transfer this directory from the Pi's checked-out `bchbenjamin/agent` repository and run `sudo bash install-gcp.sh`. The script installs Nginx, nftables, vnStat and cloudflared only if absent, prevents package post-install from starting Nginx's default public listener, installs the independent device-access units, and starts the egress guard timer. It does not create cloud resources or alter Google firewall rules. If `/etc/device-access/cloudflared.token` exists, the installer sets root:device-access ownership and mode `0640`, then enables the named tunnel; otherwise the unit remains inactive.

On the Pi, run `bash install-pi-tunnel-user.sh` as `bchbenjamin`. The user unit uses the existing Tailscale SSH identity and pinned MagicDNS host key; it stores no new private key or token. User lingering must be enabled. The only forwarded GCP listener is `127.0.0.1:18081`, forwarding to the Pi's loopback Caddy origin at `127.0.0.1:18080`.

If Tailscale SSH reports that an additional check is required, the tunnel cannot authenticate until the tailnet owner completes the browser check. Do not weaken SSH host verification or replace the Tailscale identity. The unit retries automatically with a 30-second initial delay and bounded exponential backoff (maximum 5 minutes); after owner reauthentication, `systemctl --user restart device-access-pi-tunnel.service` forces an immediate reconnect. Check the unit journal and `~/.local/state/device-access-pi-tunnel.log` without sharing their contents publicly.

## Tailscale Serve migration status (2026-11-30)

The owner has reauthenticated both tailnet devices, disabled device-key expiry, and enabled Tailscale Serve plus HTTPS at the tailnet level. Ordinary Tailscale SSH check mode remains enabled. The existing reverse tunnel is still active; do not disable SSH check mode to keep it alive.

Direct GCP-to-Pi tailnet reachability is verified (`tailscale ping` succeeds through DERP, about 300 ms). Direct port `100.73.46.31:8765` refuses connections because MCP correctly binds only to loopback. The Pi's Caddy allowlist on `127.0.0.1:18080` returns `401` for unauthenticated requests to both the MCP `/mcp` path and API `/v1/nodes` path, and returns `404` for an unapproved API-host path. No Serve route has been installed yet: the local Tailscale CLI requires sudo authorization for `tailscale set --operator=bchbenjamin`; `sudo -n` confirms that a password is required. This is a local privilege boundary, not a request for further Tailscale admin authorization.

Required one-time local operation, performed on the Pi by the owner at a terminal with sudo access: `sudo tailscale set --operator=bchbenjamin`. Then, as `bchbenjamin`, expose only the existing Caddy allowlist with `tailscale serve --bg 18080` and verify `tailscale serve status`. This is private tailnet Serve; do not use Funnel. Tailscale documents that `--bg` Serve configuration persists across daemon restarts and reboots ([Serve docs](https://tailscale.com/docs/features/tailscale-serve), [CLI reference](https://tailscale.com/docs/reference/tailscale-cli/serve)).

Keep the existing reverse tunnel and Nginx route unchanged until the Pi Serve hostname passes TLS verification, unauthenticated and invalid-token `401` tests, authenticated MCP initialization/tool tests, SSE streaming, and the harmless node-task test from GCP. Then change only the `/pi/mcp/` and required `/pi/api/` Nginx upstreams to the verified Pi tailnet Serve hostname, run `nginx -t`, reload Nginx, and repeat the public authenticated acceptance tests. Preserve a copy of the current Nginx configuration and keep the reverse-tunnel unit available for immediate rollback until those tests pass. Tailscale Serve is tailnet-only; it does not replace the Cloudflare public ingress.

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
