# Centralized OAuth for external Hermes MCP clients

## Status

The implementation is prepared in `deployment/gcp/hermes_auth/`; it is not deployed. The GCP VM and public Pi relay remain unchanged. Existing API-issued bearer credentials continue to work. The new API/MCP code supports fail-closed OAuth introspection over Tailscale and advertises the protected-resource metadata URL on missing/invalid bearer requests.

## Design

- Resource: `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`
- Issuer: `https://relay-gcp.bchbenjamin.in/pi`
- OAuth library: `oidc-provider` 9.15.1 (authorization code + PKCE S256, resource indicators, CIMD, short JWT access token lifetime, rotating refresh tokens, revocation and durable PostgreSQL adapter).
- Owner credentials and owner-session/TOTP replay tables: existing Morphic `hermes-personal-ai` Neon project. The unrelated `hermes-db` project is out of scope.
- Pi validates old opaque Personal AI bearer credentials as before. New OAuth JWTs are introspected only against GCP's private Tailscale listener, fixed to `/pi/token/introspection`; outage returns 503 and never grants access.
- All external-brain tokens are mapped to `external-brain`; approval and node-admin scopes are not issuable. The Pi approval service remains the only authority for approvals.
- ChatGPT uses CIMD and exact callback allowlists; no DCR endpoint is provided.
- Gateway inference auth/database/provider configuration is independent.

## Missing prerequisites

The existing Vercel deployment environment does not expose the write-only database URL, scrypt hash, TOTP seed, or Google OAuth client secret to this deployment session. Read-only checks on the Pi and GCP found no copies in the examined configuration directories. They must be placed into root-controlled GCP configuration by the owner from the authorized source; do not reset identity values. The central service currently supports password/TOTP only; Google login compatibility requires implementing and testing the central Google callback before moving Morphic login to it. Morphic has not yet been refactored as an OIDC client.

## Deployment order

1. Back up the existing Neon project and verify the `hermes_owner_sessions`, `hermes_auth_limits`, and `hermes_totp_replay` tables.
2. Provide existing owner identity values and connection string in `/etc/hermes-auth/hermes-auth.env`, mode 0640 `root:hermes-auth`; include a dedicated private introspection client credential. Do not use browser cookies or inference keys as MCP tokens.
3. Generate private OIDC signing keys under `/etc/hermes-auth/oidc-jwks.json`, mode 0640 `root:hermes-auth`; protect backups.
4. Apply `deployment/gcp/hermes_auth/migrations/001_oauth.sql` to `hermes-personal-ai` only.
5. Install source with `sudo deployment/gcp/hermes_auth/install-hermes-auth.sh`, validate config, then enable/start service.
6. Add `nginx-oauth.locations.conf` to the private device-access Nginx server and test `nginx -t`. Do not expose private introspection via public Nginx.
7. Add Cloudflare Browser Integrity exception for only `/.well-known/oauth-authorization-server/pi` and `/.well-known/oauth-protected-resource/pi/mcp/mcp`; current `/pi/*` exception already covers issuer endpoints.
8. Configure the Pi API to introspect at `http://100.86.220.83:18084/pi/token/introspection` with the dedicated client secret, issuer `https://relay-gcp.bchbenjamin.in/pi`, and exact audience above.
9. Verify discovery, registration/CIMD, OAuth code+PKCE exchange/replay, scope/audience/expiry/revocation, public MCP initialization and tool calls before ChatGPT custom MCP registration.

## Rollback

Disable `hermes-auth.service`, remove only the OAuth Nginx locations and Pi introspection environment values, then restart the existing proxy/API/MCP services only if their configuration changed. Legacy scoped bearer tokens remain independent. Keep the OAuth PostgreSQL tables for audit/grant recovery unless explicitly approved for cleanup.
