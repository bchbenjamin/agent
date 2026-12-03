# Oracle Hermes host

`hermes-agent` (`100.124.153.66`, Oracle Linux 10.2, x86-64) is the current
public-routed Hermes host. It runs the Personal AI API, MCP adapter, native
Hermes gateway, and centralized OAuth service. The independent inference-only
AI Gateway remains on GCP/Render. Oracle does not run Hermes device workloads
locally; the registered Raspberry Pi remains the execution node.

The GCP Cloudflare Tunnel/Nginx relay connects to Oracle's Tailscale Serve
HTTPS origin `https://hermes-agent.tail7fd6e5.ts.net`. API and MCP keep their
application authentication. OAuth introspection binds to Oracle's tailnet IP
only. Funnel is disabled. Use the GCP relay runbook for route rollback.

## Live services

- `personal-ai-api.service`: API and control plane, persistent SQLite under
  `/var/lib/pai-api`.
- `personal-ai-mcp.service`: authenticated Streamable HTTP adapter.
- `hermes-auth.service`: dedicated `hermes-auth` account, Node 24, Neon-backed
  OAuth provider; port 18083 is tailnet-only for public relay, port 18084 is
  private token introspection only.
- `hermes-gateway-oracle.service` (user unit, `opc`, lingering enabled): native
  Hermes Agent v0.23.3. Telegram polling is enabled after the controlled
  stop-then-start handoff; the Pi gateway is stopped and disabled from
  autostart while its files are retained for rollback. Oracle logs show a
  successful polling connection. Owner-initiated reply acceptance remains
  pending.
- Tailscale Serve exposes the API and MCP through Caddy on tailnet HTTPS only.

There is intentionally no Oracle-local `pai-agent` execution account or node
poller while work is delegated to the Pi. The Pi's Oracle-targeted node agent
connects outbound to this control plane. Do not register another identity.

## Latest verified checks (2026-12-03)

- Oracle API, MCP, OAuth and Hermes user gateway were active. A native Hermes
  run through Personal AI MCP completed a real read-only Pi uptime task.
- Public OAuth metadata returned HTTP 200. Missing public MCP bearer returned
  HTTP 401 with the correct metadata challenge.
- The existing ChatGPT OAuth client read its current scopes, discovered the
  online Pi, and completed a public-relay `uptime` task on that node. The task
  result was retrieved through MCP.
- Oracle and Pi SQLite `quick_check` and audit-chain verification passed.
  Their task/audit histories diverged after the staging snapshot. Pi retains
  two approval-required tasks after two stale probes were canceled through
  the owner-only API. Oracle includes canceled staging probes and public
  production tasks. Do not overwrite/merge either copy until task disposition
  and audited state reconciliation are complete.
- Oracle has about 945 MiB usable RAM, 1.5 GiB swap, and under 600 MiB
  available in the latest measurement. Never run development, tests or builds
  on this VM. Use the Pi/CI; see [execution placement](../../docs/deployment/execution-placement.md).

## Migration and rollback

The chronology and protected backup locations are recorded in
[`docs/deployment/oracle-migration.md`](../../docs/deployment/oracle-migration.md).
Keep the source Pi installation intact until the production DB is reconciled,
Telegram has been transferred without a competing poller, and Beeper's
replacement is authenticated and read-tested. The current public route can be
returned to Pi/GCP using the matched Nginx backups described in
[`deployment/gcp/device_access/README.md`](../../deployment/gcp/device_access/README.md).
