# GCP AI Gateway validation record

This records the staging checks performed against source commit
`dcd75745948dab40ae669889cf11e1175ba9422f`. Render remains production and
is the rollback target. No production DNS was changed.

## Deployment and isolation

- `ai-gateway.service` is enabled and active on the GCP e2-micro.
- It runs as the unprivileged `ai-gateway` user and listens only on
  `127.0.0.1:18082`.
- Runtime configuration is in `/etc/ai-gateway/gateway.env`; the untouched
  Render export is in root-only `/etc/ai-gateway/render-production.env`.
- The Gateway environment does not contain the Pi/Redmi ingress tokens or
  Box worker configuration. Personal AI, Hermes, Beeper, node, and device
  credentials are not deployed to this service.
- Read-only startup preflight authenticated to the existing Turso database,
  found 11 active providers, and decrypted 12 encrypted values with the
  original master key before the service started.
- Since the GCP VPS currently lacks usable IPv6 resolution for the Turso
  endpoint, a separate Pi user service provides TLS passthrough over the
  existing Tailscale link. It only accepts the GCP Tailscale peer and connects
  to the fixed Turso hostname; TLS terminates at Turso.

## Verified

Tests were run sequentially with existing credentials held out of command
output.

| Check | Result |
|---|---|
| Gateway health, local/private staging | HTTP 200 |
| Missing and invalid client bearer | HTTP 401 |
| Authenticated Claude and OpenAI model discovery | HTTP 200 |
| Anthropic Messages non-stream inference | HTTP 200, 85.97 s |
| Chat Completions non-stream inference | HTTP 200, 43.69 s |
| Responses non-stream inference | HTTP 200, 43.29 s |
| Chat Completions SSE | HTTP 200, `[DONE]`, 31.1 s |
| Responses SSE | HTTP 200, `response.completed`, 26.2 s |
| Private staging admin path | HTTP 404 |
| Public device MCP via named tunnel | Authenticated initialization, 13 tools, Pi node discovery, read-only `uptime` task all succeeded |

The AI Gateway Nginx staging path is restricted to documented inference
routes, rejects unspecified paths, and disables proxy buffering for SSE.
The Gateway itself remains loopback-only. The public staging request
`https://relay-gcp.bchbenjamin.in/gateway/health` received Cloudflare HTTP 403
with `cf-mitigated: challenge` before reaching Nginx. This is an edge policy
block, not an origin response; no challenge bypass was attempted.

## Incomplete provider acceptance

- Anthropic Messages streaming ended with HTTP 504 after 95.8 s; correlation
  ID `74b04637450a4cad889c891e2f788416`.
- Chat Completions streaming through the private Nginx staging path ended
  with HTTP 504 after 97.4 s; correlation ID
  `a0aac5e7cb9b4d3fa6a206b67b2f40ac`.
- Responses function-call creation succeeded (HTTP 200) with correlation ID
  `6fa928b7e79b4fc1bab2761c1a744066`. A corrected continuation including the
  function declaration and a completed benign tool result returned HTTP 504
  after 85.62 s; correlation ID `f9be3af80a624326bf41cb44b8a69d5f`.
- The Gateway trace shows successive provider connection timeouts, immediate
  upstream rejection for a Gemini request, and fallback exhaustion. The
  OpenRouter free route was unavailable under the account's ZDR policy, a
  configured Groq model returned model-not-found, and several upstreams did
  not return headers within their provider deadline. No provider settings or
  credentials were changed.

Inference API streaming and continuation acceptance is therefore incomplete.
Do not cut over production DNS or retire Render until these cases pass through
the authorized public route and the remaining provider configuration failures
are addressed by the Gateway maintainer.

## Resource snapshot

At the validation time, the VM reported approximately 964 MiB RAM, 2 GiB
configured swap (about 157 MiB used during tests), 30 GiB persistent disk
(about 4.8 GiB used), and the Gateway cgroup at approximately 365–388 MiB RSS
with a roughly 473 MiB peak. The current-month `ens4` vnStat counter was about
221.7 MB RX / 19.3 MB TX. This is local accounting only, not a cloud billing
cap; traffic before vnStat installation is not represented.

Cloud firewall rules could not be queried because no authorized `gcloud`
account is configured on the VM. The service listeners are loopback or
Tailscale-bound; Cloudflare Tunnel is outbound-initiated. Verify the GCP VPC
firewall in an owner-authenticated Cloud Console session before any later
public route changes.
