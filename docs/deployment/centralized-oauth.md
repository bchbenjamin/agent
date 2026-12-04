# Centralized OAuth for external Hermes MCP clients

## Deployment status

**Live topology, verified 2026-12-03:** Oracle `hermes-agent` now runs the
production-routed `hermes-auth.service` with Node 24.22.3 and the existing
`hermes-personal-ai` Neon database. The issuer and resource URLs below are
unchanged. GCP remains the Cloudflare Tunnel/Nginx public edge and retains its
auth service as a rollback copy; public auth paths are proxied over Tailscale
to Oracle. Oracle introspection is bound to its tailnet address only, and the
Pi API's introspection client now uses that private Oracle endpoint. No
introspection endpoint is exposed publicly.

Public authorization-server, protected-resource and OIDC metadata each
returned HTTP 200 after the route change. Public unauthenticated MCP returned
HTTP 401 with the correct protected-resource metadata challenge. The existing
ChatGPT OAuth connection then called the Oracle-backed API and successfully
read its existing client scopes and live Pi node; it submitted and retrieved
a real Pi `uptime` task. These live calls verify continued validity of the
existing credential and Oracle introspection. They do not prove a fresh
owner-password/TOTP login, a new browser callback, token refresh/revocation,
or Android app handoff against Oracle. The automated OAuth suite does cover
PKCE mismatch, exact redirects, code replay, resource audience, refresh
rotation/replay, revocation and consent/CSRF. A new owner login and Android
reconnection still require a separate interactive acceptance.

## Design

- Resource: `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`
- Issuer: `https://relay-gcp.bchbenjamin.in/pi`
- Authorization server metadata: `https://relay-gcp.bchbenjamin.in/.well-known/oauth-authorization-server/pi`
- Protected resource metadata: `https://relay-gcp.bchbenjamin.in/.well-known/oauth-protected-resource/pi/mcp/mcp`
- Authorization: `https://relay-gcp.bchbenjamin.in/pi/auth`
- Token: `https://relay-gcp.bchbenjamin.in/pi/token`
- Revocation: `https://relay-gcp.bchbenjamin.in/pi/token/revocation`
- OAuth library: `oidc-provider` 9.15.1 (authorization code + PKCE S256, resource indicators, CIMD, short-lived opaque revocable access tokens, rotating refresh tokens, revocation, and durable PostgreSQL adapter).
- The Oracle Personal AI API validates existing scoped bearer clients and introspects opaque OAuth tokens only against Oracle's private Tailscale listener at `http://100.124.153.66:18084/pi/token/introspection`; outage returns 503 and never grants access. The former Pi API retains its separate production configuration until database reconciliation is complete.
- External-client scopes are bounded by the existing control-plane policy. `tasks:approve` and `nodes:admin` are never issuable. The Pi approval service remains the only approval authority.
- ChatGPT uses CIMD; there is no DCR endpoint. Google login and Morphic OIDC-client migration are not yet implemented.
- Gateway inference authentication and provider configuration remain independent.

## Owner configuration

The existing owner ID and email were recovered from the existing Neon/Morphic configuration. The authorized password reset and supplied TOTP seed are installed for the central service. A new random password is stored owner-readable at `~/.config/personal-ai/hermes-owner-password` (mode 0600). The reset does not alter owner-session rows, Hermes history, Personal AI database state, device registrations, or legacy scoped bearer tokens.

Central OAuth currently supports password and TOTP. Google login remains available in the existing Morphic deployment but is not wired into this central service. Do not migrate Morphic login until its Google callback/client flow is implemented and tested.

## Pi resource-server update

Run once on the Pi from the `bchbenjamin` account:

```sh
sudo bash ~/personal-ai-infrastructure/deployment/install/install-pi-oauth-introspection.sh
```

The script updates only the two API auth modules, MCP HTTP challenge middleware, and `/etc/personal-ai/api.env`. It creates protected backups and restarts only the API and MCP services. The handoff credential is mode 0600 and is retired by the script after a successful health and unauthenticated challenge check.

Afterward verify bearer-token introspection from Pi to GCP and run a harmless MCP `list_nodes` call. Keep the original bootstrap/session/database credentials unchanged.

## ChatGPT registration

In ChatGPT web: **Plugins → Add → Add custom MCP server**. Enter:

- Name: `Coneale Personal AI`
- Server URL: `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`
- Authentication: OAuth
- Issuer: `https://relay-gcp.bchbenjamin.in/pi`
- CIMD client ID: ChatGPT supplies `https://chatgpt.com/oauth/client.json` (or its callback-specific CIMD document). No client registration endpoint is exposed.
- Callback: `https://chatgpt.com/connector_platform_oauth_redirect` when RFC 9207 issuer identification is accepted.
- Required scope for device discovery: `nodes:read`. Request additional scopes only when needed. Never grant `nodes:admin` or `tasks:approve`.

The issuer requires authorization code + PKCE S256, resource indicator, exact ChatGPT redirect URI, and owner consent. ChatGPT's current CIMD declares `private_key_jwt`; the provider accepts that method and verifies against the public JWKS published in the CIMD document. Refresh tokens rotate. OpenAI currently documents its custom MCP connection flow and CIMD behavior in the [Authentication guide](https://developers.openai.com/plugins/build/auth) and [custom MCP server guide](https://developers.openai.com/api/docs/guides/custom-mcp-server).

## Verification performed

- Oracle `hermes-auth.service`, Personal AI API and MCP are active; Oracle API/MCP and auth remain on private loopback/Tailscale listeners behind Serve/Nginx.
- The existing API-issued bearer path remains available. ChatGPT's existing OAuth token was accepted on the public endpoint and allowed the scoped node read and task execution; the public endpoint did not require a connector recreation.
- A non-owner invalid token was rejected by private introspection (`active:false`). Public `/pi/token/introspection` is intentionally not routed and must remain inaccessible.
- The OAuth Node suite passed 10/10. The updated full Python suite passed
  156 tests, with 4 skipped. The cancellation route has regression coverage
  for owner cancellation, external-client denial, and rejection after a node
  claims a task.
- Pi and Oracle Personal AI audit chains both returned valid. Their databases are not identical and must not be treated as synchronized.
- No fresh owner password/TOTP flow, refresh after this cutover, or Android browser-to-app completion was performed in this maintenance window. Do not infer these from successful use of the already-authorized ChatGPT connector.

## Cloudflare

The existing `/pi/*` browser-integrity exception covers issuer endpoints. Both root discovery URLs returned HTTP 200; no additional Cloudflare change is currently needed. Keep the global security configuration unchanged.

## Rollback

To roll public auth and device routes back, restore the matching root-only GCP pair `nginx.conf.pre-oracle.<timestamp>` and `hermes-auth.locations.conf.pre-oracle.<same timestamp>` from `/var/backups/device-access/`, validate with `sudo nginx -t -c /etc/device-access/nginx.conf`, and reload only `device-access-proxy.service`. This sends public API/MCP back to the Pi and OAuth back to GCP. Do not delete or modify Neon grants, signing keys, Oracle auth configuration, or Pi services during rollback. The Pi's OAuth introspection client uses Oracle now; restore its protected pre-cutover `/etc/personal-ai/api.env` only if the Pi-local API is intentionally brought back as a resource server, then restart only that API. Existing legacy scoped bearer clients remain independent.

## Owner session management (staged update)

Source revision session-controls-v1 addresses a specific source-level cause of
daily connector reauthentication. oidc-provider normally binds OAuth tokens
to the browser SSO session unless offline_access is requested. The approved
ChatGPT CIMD client now receives an independently revocable, persistent grant
even when it requests only MCP scopes. Other clients retain the existing
session-binding behavior unless offline_access was approved. Existing tokens
issued before this change retain their old session-binding flag; one
reconnection may be needed after rollout.

The new access-token lifetime is one hour, refresh-token and maximum new
grant lifetime 90 days, and browser SSO remains 12 hours. Refresh rotation,
PKCE, scopes, issuer/audience checks and private introspection remain enabled.
New consent offers 1 hour, 1 day, 7 days, 30 days or 90 days (default 90).
The owner chooses an absolute deadline; active grants can be shortened or
extended within their original hard expiration. Expired/revoked grants cannot
be revived. Existing grants retain their original hard expiry.

Owner controls are at /pi/auth/sessions under the existing issuer. The
manager uses fresh owner password or TOTP authentication, a signed 10-minute
admin cookie, same-origin and CSRF checks, and bounded per-grant operations.
It displays grant client ID, scopes, creation, last token issuance and
expiry, not raw access or refresh tokens. Revocation/deadlines are enforced
in the durable PostgreSQL adapter on grant and token lookups. Policy records
use the existing adapter table with model_name OwnerGrantPolicy, a distinct
key prefix, a deadline in payload and no ordinary row TTL; no schema migration
or credential rotation is needed. Never purge these policy rows indiscriminately.
A grant may cover multiple connections for the same client; this is not a
per-chat session list. Revoking a grant does not cancel a task already running.

Telegram: install integrations/hermes/skills/auth-sessions/SKILL.md in the
owner profile's skills/auth-sessions directory. /auth-sessions opens the
owner management link via the native Hermes skill slash mechanism. No new
Telegram bot, polling loop or unauthenticated administrative tool. The bot
does not receive credentials or apply changes on behalf of the owner.

Tests: ten Node tests passed, including fixture code exchange, refresh
rotation/replay, trusted MCP-only refresh, client policy, owner login,
CSRF and duration validation. The PostgreSQL policy tests inspect the
parameterized queries using a mock; production database acceptance and
real ChatGPT refresh across a day remain unverified.

Deploy using deployment/install/deploy-hermes-auth-ui-from-pi.sh with the
existing authorized GCP SSH connection. The source updater stages all four
modules, syntax-checks them, backs up existing files, restarts only
hermes-auth and verifies session-controls-v1 health; it rolls back on
startup failure. After an owner uses the new controls, do not roll back to
an adapter that ignores OwnerGrantPolicy records: first enforce existing
revocations/deadlines using an approved migration. Keep the original
signing keys, database credentials and owner authentication intact.

## Android reconnection investigation (staged)

The public issuer metadata is reachable and advertises the expected RFC 9207 issuer identification. The source already uses the registered ChatGPT HTTPS callback; do not invent an Android deep link, forward credentials to an app, or weaken PKCE/state/client validation. A mobile app can complete login but fail at either browser callback or backend token exchange. The authorization-code lifetime is extended from 60 to 180 seconds to accommodate mobile browser/app switching, while remaining short-lived and single-use. New redacted service events distinguish `oauth_browser_handoff` (status, callback type, code/error presence only) and `oauth_token_exchange` (HTTP status only). Never log callback URLs, query values, credentials, assertions, tokens or cookies. This is a mitigation and diagnostic change, not proof of the reported root cause. Run the OAuth suite, deploy through the authorized GCP maintenance procedure, then reproduce on Android and inspect the matching events. If the callback and exchange succeed but the app still prompts, investigate the ChatGPT client-side completion path. The GCP Tailscale SSH session currently requires owner verification; production has not been changed.
