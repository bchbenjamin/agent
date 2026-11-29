# Hermes centralized OAuth service

This is a prepared GCP-hosted OAuth 2.1 authorization server for the existing Pi MCP resource. It uses `oidc-provider` (authorization code, mandatory PKCE S256, OAuth resource indicators, CIMD, JWT access tokens, refresh rotation, revocation and discovery) and is designed to reuse the existing Morphic owner identity tables/credentials. It does not replace Personal AI bearer tokens or the AI Gateway. Google login is not yet wired into this service; the existing Morphic Google login remains unchanged until the central Google callback is implemented and tested.

## Public identifiers

- Issuer: `https://relay-gcp.bchbenjamin.in/pi`
- Resource: `https://relay-gcp.bchbenjamin.in/pi/mcp/mcp`
- Protected resource metadata: `https://relay-gcp.bchbenjamin.in/.well-known/oauth-protected-resource/pi/mcp/mcp`
- Authorization server metadata: `https://relay-gcp.bchbenjamin.in/.well-known/oauth-authorization-server/pi`
- OIDC discovery: `https://relay-gcp.bchbenjamin.in/pi/.well-known/openid-configuration`
- Authorization: `https://relay-gcp.bchbenjamin.in/pi/auth`
- Token: `https://relay-gcp.bchbenjamin.in/pi/token`
- JWKS: `https://relay-gcp.bchbenjamin.in/pi/jwks`
- Revocation: `https://relay-gcp.bchbenjamin.in/pi/token/revocation`
- ChatGPT registration: CIMD (`https://chatgpt.com/oauth/client.json` or callback-specific document); no DCR endpoint is exposed.

Token metadata advertises `none`, `private_key_jwt`, and `client_secret_basic` (the latter is used solely for the private resource-server introspection client). ChatGPT CIMD currently declares `private_key_jwt` as its preferred method; the provider validates its published JWKS. ChatGPT uses public-client PKCE. The issuer returns RFC 9207 `iss` for stable callback validation. Only ChatGPT client documents and exact ChatGPT redirect URI patterns pass the provider allow-client policy. Scopes are bounded by `src/policy.js`; `tasks:approve` and `nodes:admin` are never issuable.

## Deployment state and prerequisites

`install-hermes-auth.sh` installs the unprivileged service and its dependencies but deliberately does not start it if `/etc/hermes-auth/hermes-auth.env` is absent. This service has not been deployed or enabled yet because the existing Neon URL and owner-auth values are not available to this session. Do not populate that file with newly generated owner identity values. Retrieve the existing Neon URL, owner ID/email, scrypt hash, TOTP seed, Google OAuth credentials, and existing allowlisted Google subjects from an authorized secret source. If those write-only Vercel values are unavailable, stop and use the owner recovery procedure in `docs/deployment/centralized-oauth.md`; do not silently reset password/TOTP or replace the owner identity.

Generate the OIDC signing JWKS securely on GCP only after the owner-auth/database configuration is available; keep the private key file root-owned, group-readable by `hermes-auth`, mode 0640. The separate introspection credential is also required and belongs only in the GCP service and Pi API environment. The Pi's introspection URL must be `http://100.86.220.83:18084/pi/token/introspection`, issuer `https://relay-gcp.bchbenjamin.in/pi`, and audience exactly the resource above. The GCP private listener is Tailscale-bound and exposes only that route.

Apply `migrations/001_oauth.sql` to the existing `hermes-personal-ai` database, never the unrelated `hermes-db` project. Back up the DB and verify owner sessions before/after. Install the Nginx route additions in `nginx-oauth.locations.conf` only after secrets are configured. Keep the existing relay and gateway configuration active.

## Cloudflare

Existing `/pi/*` rule covers the OAuth issuer endpoints. Root discovery paths require an additional narrowly scoped Browser Integrity exception for exactly:

- `/.well-known/oauth-authorization-server/pi`
- `/.well-known/oauth-protected-resource/pi/mcp/mcp`

Do not disable WAF/browser integrity globally. Verify the `WWW-Authenticate` response metadata URL and all routes from an external network after the rule applies.

## Verification and rollback

Run `npm ci --ignore-scripts && npm test`. Unit/integration tests use synthetic credentials and a test provider, not Neon. Production startup should be validated via `systemctl status hermes-auth`, authenticated metadata, token issuance/revocation, private introspection from Pi and actual public MCP initialization/list-tools/task calls. Never log request bodies, authorization headers, codes, tokens, owner credentials, or database URLs.

To roll back, stop/disable `hermes-auth.service`, remove only its Nginx route include, and restore the previous Nginx config. Legacy Personal AI scoped bearer clients remain valid independently. Do not drop OAuth tables until the owner confirms no outstanding grants; an OAuth rollback does not require deleting identity/session tables.
