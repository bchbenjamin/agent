# GCP AI Gateway deployment (Project A)

This service runs independently from `/opt/device-access`. It contains model routing and inference only; it does not receive Personal AI, Beeper, node, device, or external-brain credentials. Keep the Render service online for rollback until every acceptance check passes.

## Staging layout

- Source: `/opt/ai-gateway/releases/<source-commit>`; `/opt/ai-gateway/current` selects the tested release.
- Virtual environment: `/opt/ai-gateway/venv`.
- State/fallback directory: `/var/lib/ai-gateway`, owned by `ai-gateway`.
- Runtime environment: `/etc/ai-gateway/gateway.env`, root-owned and group-readable by `ai-gateway` (0640).
- Listener: `127.0.0.1:18082`; one Uvicorn worker.
- Service: `ai-gateway.service`, unprivileged user and independent restart policy.
- Public staging smoke route: `https://relay-gcp.bchbenjamin.in/gateway/` (currently blocked by a Cloudflare managed challenge before origin; do not bypass without a narrow approved Cloudflare policy change).

The original Render export is preserved separately with root-only permissions. The GCP runtime environment intentionally omits `INGRESS_PI_TOKEN` and `INGRESS_REDMI_TOKEN`: the independent Project B device relay owns device ingress. `BOX_WORKER_ENABLED` must remain false. Do not copy any Personal AI or Hermes credentials to this service.

## Turso on the IPv6-only VPS

The current Turso hostname has no usable IPv6 address from this VPS. The Pi therefore provides a minimal raw TCP TLS passthrough listening only on its Tailscale address, port 18443. It accepts only `100.86.220.83`, and its fixed destination is the existing Turso hostname on port 443. TLS remains end-to-end between libsql on GCP and Turso; the relay cannot read database credentials or contents.

GCP `/etc/hosts` maps only `aiida-bchbenjamin.aws-ap-south-1.turso.io` to the Pi Tailscale address. The runtime URL retains the same hostname and database identity, adding only port `18443`. The user-scoped relay service retries until Tailscale is ready. This narrow data-plane dependency is required by the current IPv6-only VPS and is independent of the device relay. If direct IPv6 becomes available, remove the hosts override and relay only after testing direct Turso connectivity.

Before starting, `deployment/gcp/ai_gateway/preflight.py` makes an authenticated, read-only Turso query and verifies decryption of active provider credentials, encrypted client credentials, deployment keys, and continuation metadata using the original `GATEWAY_MASTER_KEY`. It never prints secret values. Startup then uses the existing Gateway schema migrations; do not start with missing Turso credentials because the application supports a local SQLite fallback.

## Install and operate

Install the tested source and dependencies under `/opt/ai-gateway`; install the unit at `/etc/systemd/system/ai-gateway.service`, validate with `systemd-analyze verify`, then `systemctl enable --now ai-gateway`. The secret export is transferred separately and must not be stored in Git. Keep the service bound to loopback and use private Tailscale staging routes until public inference acceptance passes. On the Pi, install `turso_relay/install-pi-user-relay.sh` as `bchbenjamin`; this requires existing user lingering but no root privileges.

- `systemctl status ai-gateway`
- `journalctl -u ai-gateway -f` (logs must remain credential-free)
- `curl http://127.0.0.1:18082/health`
- `systemctl restart ai-gateway`
- Rollback: `systemctl disable --now ai-gateway`; restore the prior `current` symlink or Render DNS only after owner approval.

## Resource and rollback policy

The e2-micro has 964 MiB RAM and 2 GiB swap. The unit uses 450 MiB `MemoryHigh`, 650 MiB `MemoryMax`, one worker and bounded restart behavior. Observe actual memory/CPU during real requests. No Docker, paid resources, external IPv4 address, Cloud NAT, or cloud resource changes are part of this deployment. Keep Render serving production until staging passes all three protocols, streaming, tool continuation, auth, database decryption, restart recovery, and resource checks.

The public staging relay path must be explicitly added to the existing Nginx allowlist and preserve SSE buffering-off behavior. It may forward only the documented inference routes, never `/api/*`, `/_ingress/*`, admin/setup paths, or arbitrary URLs.

## Pi Hermes private inference check (2026-11-30)

The Pi can reach the GCP staging API over Tailscale at `http://100.86.220.83:18080/gateway/codex/v1`. Nginx remains bound to the GCP Tailscale address and the AI Gateway bearer is still required; an invalid bearer returned HTTP 401. No Render production setting or DNS record was changed.

Gateway commit `8f051262e6bbef852622a35939aa0a688105f93e` is deployed to GCP staging, not Render production. It retains per-provider LiteLLM adapters and provider-specific tool-continuation restoration, while keeping failed-provider history until a successful request and applying a decaying health penalty. Timeouts now cool down for 300 seconds, 502/503/504 and connection errors for 120 seconds, model-not-found 404s for one hour, 429 for 30 seconds, 403 for one hour, and 401 for 24 hours. Request-correlated failure logs include the provider ID and sanitized failure class. The pinned LiteLLM 1.111.1 Router was independently exercised with a synthetic 503-to-200 fallback. Production still uses the gateway's ordered fallback layer because a generic LiteLLM fallback would not apply the per-provider conversation/tool-result restoration required by the existing continuation store.

Staging confirmation on 2026-11-30: request `f5d2e2b293d64f02a0c05033bd7246f3` completed with HTTP 200 after 87.2 seconds, but the trace demonstrated that the two leading providers each timed out after 30 seconds, OpenRouter's ZDR restriction rejected the route, and Groq returned model-not-found before the configured Gemini deployment completed. Those failures received the new bounded cooldowns. A subsequent request (`bc31b9f9382e47b4917f51d3ab9ad327`) used the generic alias, selected Gemini first, and returned HTTP 200 in 20.2 seconds. A forced `get_hostname` tool call and real harmless hostname result continuation also succeeded through `ai-gateway` (HTTP 200, 18.9 s initial request and 15.4 s continuation; correlation IDs `de811546264c4d5aab16ac3be6d996c2` and `a7de5237be3144b2b511fbb1252bb309`). No terminal mutation was involved. The generic route now passes a benign tool cycle but remains slower and less predictable than a direct concrete provider; Hermes remains on the tested concrete Gemini workaround until a broader protocol/streaming acceptance is complete.

The configured `gemini-3.5-flash-lite` provider was independently verified through this private route: Chat Completions returned HTTP 200 (16.4 s non-streaming; 12.9 s streaming, valid SSE termination), a forced `get_hostname` tool call returned and continued with its real `raspberrypi` result (18.1 s initial call; 15.4 s continuation), and the canonical Hermes CLI completed a terminal `hostname` tool cycle (two streamed Gateway calls, about 18–19 s each; terminal execution 0.91 s). The Pi's canonical Hermes configuration now uses this private endpoint and concrete Gateway model, with Hermes-level API retries set to zero so Gateway routing owns provider failover. This remains a staging dependency over Tailscale; restore the protected local Hermes config backup if the GCP staging service is unavailable. Keep the Render deployment available for rollback.
