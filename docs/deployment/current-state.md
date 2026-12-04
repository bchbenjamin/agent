# Deployment inventory and known limits

Repository: https://github.com/bchbenjamin/coneale-infrastructure
Updated 2026-11-30. This inventory combines live verification with explicitly
identified deployment reports; reboot acceptance remains outstanding.

## Current Pi

- Raspberry Pi 5 4 GB, aarch64; permanent 64 GB microSD boot.
- 256 GB OSC SSD, ext4, UUID cbdf283b-2951-44de-945e-c082bf87f337,
  optional at /mnt/pi_data; target control-plane DB /var/lib/pai-api/control-plane.sqlite3 on microSD.
- Owner bchbenjamin; system services personal-ai-api, personal-ai-mcp,
  personal-ai-node, beeper, tailscaled; user Hermes gateway
  hermes-gateway-e86e8d0b and ingress/origin services. Verify enablement
  and lingering on actual machine; systemd active alone is not enough.
- Canonical runtime ~/.hermes-pi, application ~/.hermes, installed control
  plane /opt/personal-ai and protected configs /etc/personal-ai.
- Core services are active; authenticated thirteen-tool discovery, ordinary
  terminal execution and Beeper account retrieval have been independently
  verified. Reboot acceptance is still outstanding.
- Beeper headless server port 23374 (legacy external MCP still targets 23373), Hermes native API 8642, Personal AI API
  8000, MCP 8765, Caddy origin 18080. Existing Pi relay uses
  https://relay-gcp.bchbenjamin.in/pi/mcp/mcp via Cloudflare Tunnel, GCP Nginx
  and persistent private Tailscale Serve HTTPS. Reverse SSH is retired per
  the deployment report; no Funnel.
- GCP private Gateway staging uses the fast-profile release 0253aba. Native
  Hermes fast-profile inference and tool continuation passed; canonical
  config contains ai-gateway-fast and context limits, but the existing
  Telegram service has not yet been restarted to verify activation.
- Pi/Box execution roles, Redmi/Instabox inference roles. Box is not
  connected to Pi Tailscale as last observed; no Tailscale Funnel configured.

## External clients

- ChatGPT remote MCP uses centralized OAuth. Authenticated execution is
  independently verified; the former portable desktop plugin is historical.
- Claude web sign-in was required in Box. Claude Code local config and
  headers helper are in deployment/clients. Dedicated tokens under
  ~/.config/personal-ai/external-brain; no raw credentials in Git.
- Gemini Developer Mode was observed with custom HTTPS MCP and OAuth client
  ID/secret inputs. No fixed header input; OAuth integration pending.
- Morphic frontend https://hermes.bchbenjamin.in uses native Hermes relay.
  Preserve the original UI and owner authentication. Do not store its
  deployment secrets in this repository.

## Capability baseline

13 tools: list_nodes, get_node_status, submit_task, get_task, query_context,
client_capabilities, read_context_document, remember_context,
list_integrations, read_integration, box_health_probe,
list_native_conversations, read_native_conversation.
External-brain tokens cannot have nodes:admin or tasks:approve. Box health
probes, read-only Beeper, read-only history, approved context records only.
No automatic full chat export, native memory sync, arbitrary Box execution,
external desktop control or Beeper mutation. Current client tools are
independent of Gateway inference. Device transport is the private GCP relay.

## Reboot verification

Run nodes/pi5/verify.sh, check enabled units and user linger, then run
deployment/install/verify-external-brain-mcp.py with the owner-local token.
Verify actual authenticated hostname, memory retrieval, Beeper and Box
separately. Check public relay with authorized client; 401 alone is not
a proof of successful tool calls. Never print credentials or conversations
in diagnostics. A crash-interrupted task may require reconciliation.

The current storage design places essential state on the permanent microSD at
`/var/lib/pai-api/control-plane.sqlite3`, `/var/lib/pai-agent`, and the
canonical Hermes runtime in the owner's home. The removable SSD is optional.
The 2026-11-28 inspection found it absent after repeated USB disconnects. The
original production database could not be recovered from the microSD during
that inspection; no replacement database should be initialized until the
original SSD or a verified backup is available.

## Additional Linux nodes and Pi resource budget

See [Linux worker enrollment](linux-worker.md) and [Pi resource policy](pi-resource-policy.md). The laptop worker is implemented but not enrolled. The Pi remains the always-on coordinator and AWARESPAN edge inference device.

## Beeper headless migration

Beeper Server 4.3.366 is active/enabled in the owner user manager; verified account and first sync complete. Desktop stopped and archived; native Hermes config uses tested local stdio MCP. Existing external adapter and cached Telegram session migration remain pending. See [integration runbook](../../integrations/beeper/README.md).
