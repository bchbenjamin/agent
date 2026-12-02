# Centralized OAuth for external Hermes MCP clients

## Deployment status

The central OAuth service is deployed and enabled on `ai-gateway-hermes` as `hermes-auth.service`, using Node.js 24.22.3, the existing `hermes-personal-ai` Neon database, and the existing `relay-gcp.bchbenjamin.in` tunnel. The OAuth migration was applied after backup copies of the three owner-auth tables were made. Public authorization-server, protected-resource, and OIDC discovery endpoints return HTTP 200. The public introspection route is blocked by Nginx (HTTP 404); introspection listens only on the VM's Tailscale address. Owner TOTP authentication reached the consent step in a live public flow.

The Pi still needs the reviewed privileged update in `deployment/install/install-pi-oauth-introspection.sh`. Until that one command is run, the API/MCP deployment does not validate new OAuth tokens and its 401 challenge may be absent. Legacy scoped bearer authentication and existing Pi services remain active.

## Design

- Resource: `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`
- Issuer: `https://relay-gcp.bchbenjamin.in/pi`
- Authorization server metadata: `https://relay-gcp.bchbenjamin.in/.well-known/oauth-authorization-server/pi`
- Protected resource metadata: `https://relay-gcp.bchbenjamin.in/.well-known/oauth-protected-resource/pi/mcp/mcp`
- Authorization: `https://relay-gcp.bchbenjamin.in/pi/auth`
- Token: `https://relay-gcp.bchbenjamin.in/pi/token`
- Revocation: `https://relay-gcp.bchbenjamin.in/pi/token/revocation`
- OAuth library: `oidc-provider` 9.15.1 (authorization code + PKCE S256, resource indicators, CIMD, short-lived opaque revocable access tokens, rotating refresh tokens, revocation, and durable PostgreSQL adapter).
- Pi validates existing scoped Personal AI bearer credentials first. OAuth opaque access tokens are introspected only against GCP's private Tailscale listener at `http://100.86.220.83:18084/pi/token/introspection`; outage returns 503 and never grants access.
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

- Name: `Hermes Personal AI`
- Server URL: `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`
- Authentication: OAuth
- Issuer: `https://relay-gcp.bchbenjamin.in/pi`
- CIMD client ID: ChatGPT supplies `https://chatgpt.com/oauth/client.json` (or its callback-specific CIMD document). No client registration endpoint is exposed.
- Callback: `https://chatgpt.com/connector_platform_oauth_redirect` when RFC 9207 issuer identification is accepted.
- Required scope for device discovery: `nodes:read`. Request additional scopes only when needed. Never grant `nodes:admin` or `tasks:approve`.

The issuer requires authorization code + PKCE S256, resource indicator, exact ChatGPT redirect URI, and owner consent. ChatGPT's current CIMD declares `private_key_jwt`; the provider accepts that method and verifies against the public JWKS published in the CIMD document. Refresh tokens rotate. OpenAI currently documents its custom MCP connection flow and CIMD behavior in the [Authentication guide](https://developers.openai.com/plugins/build/auth) and [custom MCP server guide](https://developers.openai.com/api/docs/guides/custom-mcp-server).

## Verification performed

- OAuth service is active/enabled; systemd runs it as the dedicated `hermes-auth` account.
- The service listens on GCP loopback port 18083 and Tailscale port 18084; no public VM port was added.
- Public authorization-server, protected-resource, and OIDC discovery metadata returned HTTP 200 through Cloudflare.
- Public POST to `/pi/token/introspection` returned HTTP 404.
- Public MCP initialization without a bearer returned HTTP 401; it did not yet include `WWW-Authenticate` because Pi middleware is pending.
- Live owner TOTP sign-in succeeded and reached the owner-consent page. Production authorization-code completion and exchange have not been verified.
- OAuth automated tests on GCP: 6 passed, 0 failed, covering PKCE mismatch, code exchange, resource audience, refresh rotation/replay rejection, and access-token revocation. Pi Python introspection tests: 4 passed. Node dependency audit: 0 vulnerabilities.
- Latest GCP service measurement: about 95 MiB RSS; host had about 408 MiB available RAM and 481 MiB swap used.
- Legacy public MCP bearer behavior was not changed by the GCP deployment. Production OAuth introspection and the MCP challenge remain pending the Pi script.

## Cloudflare

The existing `/pi/*` browser-integrity exception covers issuer endpoints. Both root discovery URLs returned HTTP 200; no additional Cloudflare change is currently needed. Keep the global security configuration unchanged.

## Rollback

On GCP, disable `hermes-auth.service`, restore the latest `/var/backups/device-access/nginx.conf.*`, remove the OAuth include, and restart only `device-access-proxy.service`. On the Pi, restore files from `/var/backups/personal-ai/oauth-introspection-*` and restart only `personal-ai-api.service` and `personal-ai-mcp.service`. Legacy scoped bearer clients remain independent. Keep OAuth PostgreSQL tables for audit/grant recovery unless cleanup is separately authorized.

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
