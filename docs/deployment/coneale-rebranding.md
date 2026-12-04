# Coneale identity and compatibility rollout

Coneale is the product identity: **Cognitive Orchestration Network for
Execution, Automation, Learning and Expansion**. The Hermes Agent project is
an upstream runtime and must retain attribution and its supported install
layout. The product rename must not replace tokens, sessions, database rows,
OAuth grants, Telegram bot username, Beeper profile IDs, or existing DNS
records.

## Implemented in source

- The MCP server identifies as `Coneale Personal AI`; existing tool names and
  routes remain unchanged.
- The API title and health payload identify the product as `coneale` while
  keeping the `personal-ai-api` service identifier for clients and monitoring.
- `CONEALE_API_URL` is preferred by the API client, MCP server and node agent;
  the existing `PAI_API_URL` and the Hermes hostname remain fallback aliases.
- Systemd unit identities remain `personal-ai-api.service`,
  `personal-ai-mcp.service` and `personal-ai-node.service`, with the new
  `coneale-api.service`, `coneale-mcp.service` and `coneale-node.service`
  aliases enabled when the units are reinstalled or re-enabled.
- Local helper aliases (`coneale-desktop`, `coneale-browser`, `coneale-files`,
  `coneale-viewer`) point to existing helper executables and do not duplicate
  processes. The MCP launcher prefers these aliases and falls back to the
  existing Hermes-prefixed paths.
- The Telegram bot display name and description were updated through the
  official Bot API after `getMe` verified `@bchbenjaminbot`. The bot username,
  token, polling configuration and conversation history were not changed.
- Coneale Tasks is hosted in the renamed `coneale-tasks` repository. Its CI
  build and native-preview workflows passed; production deployment remains
  blocked on Oracle Beeper SSH authorization and the owner's Beeper login.

## Compatibility names intentionally retained

`agent`, `morphic`, `personal-ai-*`, `PAI_*`, `hermes.*`, `hermes_session`,
`hermes-gateway`, `hermes-desktop`, Beeper profile `hermes`, the Hermes OAuth
issuer/resource URLs, and existing OAuth client IDs remain compatibility
identifiers until their services are migrated and verified. Hermes Agent
upstream source and attribution are never rebranded.

## Not deployed / owner-dependent

No Coneale public DNS record or TLS route has been changed. The current
`coneale.*.bchbenjamin.in` DNS answers do not establish that an application is
deployed there. Existing Hermes endpoints remain the production aliases until
the Coneale endpoint is externally tested. Repository rename PRs are kept
CI-gated. The Vercel project and existing custom MCP registration must be
updated by their owners without replacing the existing ChatGPT connector or
its OAuth grants.

After a controlled API package deployment, the systemd aliases can be
activated without creating duplicate services:

```sh
sudo systemctl daemon-reload
sudo systemctl reenable personal-ai-api.service personal-ai-mcp.service personal-ai-node.service
systemctl show -p Id -p Names personal-ai-api.service personal-ai-mcp.service personal-ai-node.service
```

The legacy unit names remain canonical for rollback until the new aliases are
verified on the live hosts.
