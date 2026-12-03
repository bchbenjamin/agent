# GCP device access relay

This is Project B, independent of `/opt/ai-gateway`. Tailscale remains the private network and identity layer. The Pi publishes only its existing Caddy allowlist through persistent, tailnet-only Tailscale Serve. GCP Nginx connects directly to the Pi's Serve HTTPS endpoint over Tailscale and verifies its certificate; there is no reverse SSH dependency. Nginx listens only on the VPS Tailscale address at port 18080 and allows tailnet source ranges. The Nginx service runs as the unprivileged `device-access` account and has its own configuration, logs, and systemd lifecycle.

The initial route set is deliberately limited:

| Relay URL | Pi origin | Authentication boundary |
| --- | --- | --- |
| `http://ai-gateway-hermes:18080/pi/api/<approved-path>` | `https://raspberrypi.tail7fd6e5.ts.net:443/`, Host `api.hermes.bchbenjamin.in` | Tailscale Serve TLS, Caddy path allowlist, and Hermes/Personal AI bearer authentication |
| `http://ai-gateway-hermes:18080/pi/mcp/mcp` | `https://raspberrypi.tail7fd6e5.ts.net:443/`, Host `mcp.hermes.bchbenjamin.in` | Tailscale Serve TLS, Caddy path allowlist, and Personal AI OAuth/scoped bearer authentication |

The existing staging hostname also supports the separately allowlisted AI Gateway routes at `https://relay-gcp.bchbenjamin.in/gateway/`. This edge mapping is only a shared Cloudflare/Nginx entry point: the Gateway is a separate unprivileged systemd service bound to loopback `127.0.0.1:18082`, with its own environment, state, logs, and lifecycle. `/gateway/` accepts only Claude Messages/model/capabilities, Codex Responses/Chat Completions/model/capabilities, unified model discovery, and health; other paths (including admin and device ingress routes) return 404. The inference client bearer is still validated by the Gateway. The Nginx staging snippet disables proxy buffering for SSE. Do not add AI Gateway paths to production DNS until staging acceptance passes.

Hermes and Personal AI remain on the Pi. Beeper stays private on the Pi and is not directly mapped by this relay. To add a device, add a separately scoped Tailscale Serve route and a specific Nginx location. Never use an unrestricted path proxy or bind this listener to `0.0.0.0`, `[::]`, the VPC address, or the external IPv6 address. The Tailscale overlay encrypts transport; individual application credentials remain required at the origin.

## Optional public HTTPS ingress

The `device-access-cloudflared.service` is separate from both the Gateway and private Nginx proxy. It uses the remotely managed `gcp-device-relay` token from `/etc/device-access/cloudflared.token` (root-owned, group `device-access`, mode `0640`) and forces HTTP/2 transport. UDP/QUIC prechecks fail on this VM, while four HTTP/2 tunnel connections register successfully over IPv6. The Cloudflare public-hostname origin is `http://100.86.220.83:18080`; Nginx itself listens only on the Tailscale address. Pi API/MCP bearer authentication remains mandatory.

Use a new staging hostname first. Map the staging hostname to this origin in the Cloudflare Tunnel dashboard, then test unauthenticated and invalid credentials, valid scoped MCP initialization/tool calls, and the node-task path. Do not point production DNS at this relay until the replacement has passed tests. A named Tunnel needs a Cloudflare account, a domain in that account, and a connector token; no public IPv4, inbound firewall rule, router port-forward, or paid Access policy is required for the published app. If Cloudflare account authorization is unavailable, keep this service disabled and use the private Tailscale path. Cloudflare Quick Tunnels are temporary and unsuitable for production; they also do not support SSE.

The named staging tunnel `relay-gcp.bchbenjamin.in` is active. Through its HTTPS `/pi/mcp/mcp` route, missing and invalid bearers returned 401; an existing scoped credential initialized MCP, discovered all 13 tools, found the Pi online, and completed an actual read-only `uptime` task. Production DNS was not changed. Cloudflare currently issues a managed challenge (HTTP 403, `cf-mitigated: challenge`) on `/gateway/*` before reaching Nginx; it has not been bypassed. Public inference testing is therefore blocked at the Cloudflare edge, while private Tailscale Gateway tests work.

## Install

On GCP, transfer this directory from the Pi's checked-out `bchbenjamin/agent` repository and run `sudo env PI_SERVE_IP=100.73.46.31 PI_SERVE_DNS_NAME=raspberrypi.tail7fd6e5.ts.net bash install-gcp.sh`. The script installs Nginx, nftables, vnStat and cloudflared only if absent, prevents package post-install from starting Nginx's default public listener, installs the independent device-access units, and starts the egress guard timer. It validates that the Pi address is in Tailscale's CGNAT range, verifies the configured `.ts.net` TLS name, and backs up the existing Nginx configuration before replacing it. Reinstallation preserves an already active Hermes OAuth route include. It does not create cloud resources or alter Google firewall rules. If `/etc/device-access/cloudflared.token` exists, the installer sets root:device-access ownership and mode `0640`, then enables the named tunnel; otherwise the unit remains inactive.

The Pi Serve configuration is installed once by an operator-authorized command and persists in `tailscaled`; the active route is `https://raspberrypi.tail7fd6e5.ts.net/` forwarding only to `127.0.0.1:18080`. Keep Funnel disabled. `tailscale serve status` must show “tailnet only”. Caddy still decides which Host/path combinations reach the API, Hermes, and MCP; Serve does not expose port 8000, 8642, 8765, or Beeper directly. Nginx uses the stable Pi Tailscale IP as the transport destination and the `.ts.net` name for SNI and certificate verification. If the Pi is re-enrolled and its Tailscale IP changes, update `PI_SERVE_IP` and reinstall or update the Nginx config.

The legacy `install-pi-tunnel-user.sh` and `pi-reverse-tunnel.service` are rollback-only. Do not enable them while Serve is active. The old Pi user service can be restored by re-running the legacy installer and reverting the Nginx config to the saved pre-Serve backup.

The SSH reverse-tunnel installer is retained only for rollback. It is disabled in the deployed configuration; do not re-enable it alongside Serve. If rollback is required, retain SSH host verification, restore the saved Nginx backup, then enable the old user unit. Do not disable Tailscale SSH check mode globally.

## Tailscale Serve migration status (2026-11-30)

The migration is active. On the Pi, `tailscale serve status` reports the tailnet-only `raspberrypi.tail7fd6e5.ts.net:443` listener forwarding to Caddy on `127.0.0.1:18080`; Funnel remains disabled. GCP reaches the Pi directly over Tailscale and validates the Serve certificate. The GCP Nginx routes for `/pi/api/` and `/pi/mcp/` now use HTTPS to the Pi's Tailscale IP with SNI `raspberrypi.tail7fd6e5.ts.net`, CA verification, and explicit forwarding of Authorization, Origin, content negotiation, Hermes session, MCP session/version, and Last-Event-ID headers. Streaming and request buffering remain disabled for these routes. The Nginx config was backed up before the cutover at `/var/backups/device-access/nginx.conf.pre-tailscale-serve.<UTC timestamp>`.

Verification: from GCP, TLS-verified MCP initialization, `tools/list` (13 tools), and an authenticated `list_nodes` call succeeded. After Nginx switched to Serve, public API node discovery returned HTTP 200; public MCP initialization and tool listing returned HTTP 200/SSE with all 13 tools; missing authentication returned HTTP 401 with the OAuth protected-resource metadata challenge. The existing ChatGPT OAuth connection also called `list_nodes`, `get_node_status`, and `client_capabilities` successfully after the cutover. The Pi's old `device-access-pi-tunnel.service` is now disabled and inactive; its unit and the pre-cutover Nginx backup are retained for rollback. The Nginx proxy was restarted once after `nginx -t` passed; both the proxy and Cloudflare connector remain active. The old reverse tunnel can be restored without changing Tailscale SSH check mode.

## Beeper automatic startup on the Pi

Use one system-level `beeper.service` only. Its `ExecStart` must target the stable `~/Applications/Beeper.AppImage` symlink, not a version-specific AppImage path. The graphical unit waits for the existing Wayland and D-Bus sockets and uses bounded `Restart=on-failure` with a start limit. Do not add a second user service or desktop autostart entry. The installed stable symlink currently resolves to `Beeper-4.3.366-arm64.AppImage`; the running process reports 4.3.366 and owns the local OAuth MCP listener. The system unit is enabled and its effective `ExecStart` points to that stable path. The unit still records its earlier 203/EXEC failure until a successful start. It was not restarted while that graphical instance was active. No separate Beeper user unit or desktop autostart entry was found, so systemd is the sole configured boot launcher; startup after reboot has not been exercised in this maintenance window.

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

## Inactive Oracle upstream candidate

`nginx.oracle-candidate.conf` is a **loopback-only test candidate**, not an
active configuration. It preserves the externally registered `/pi/api/` and
`/pi/mcp/mcp` paths, Authorization, Origin, session/protocol headers, TLS
verification and streaming behavior, but proxies to Oracle's private
Tailscale Serve address. Its listener is only `127.0.0.1:18081`; it cannot
serve Cloudflare or tailnet clients. The active `/etc/device-access/nginx.conf`
continues to proxy to the Pi.

After the GCP Tailscale SSH owner check has been satisfied, copy this candidate
to GCP and run `nginx -t -c /path/to/nginx.oracle-candidate.conf`. Test it from
GCP over loopback using the existing dedicated Hermes MCP credential: missing
and invalid bearer rejection, OAuth initialization, tools/list, `list_nodes`,
a harmless task and OAuth challenge/resource metadata. Confirm that Tailscale
TLS validation succeeds and that all pending approval-required tasks in both
production and staging databases have an explicit owner disposition before
any public cutover. Do not approve tasks through an external client. Do not
alter Cloudflare, the OAuth issuer, or the ChatGPT connector for this test.
The Oracle candidate has not yet been tested on GCP or activated.

For production cutover, first save `/etc/device-access/nginx.conf` to a new
root-only timestamped backup under `/var/backups/device-access/`. Review the
candidate diff, install it atomically, run `nginx -t`, then restart only
`device-access-proxy.service`. Re-test the existing public MCP URL and OAuth
flow. Roll back immediately on any critical failure by restoring that exact
backup, validating with `nginx -t`, and restarting `device-access-proxy`.
Keep the Pi route, Pi services and reverse/Serve fallback intact until public
ChatGPT tool calls pass. Do not enable Tailscale Funnel or change the OAuth
issuer/resource URI.
