# Architectural Isolation: Layer 1 vs Layer 2

## Layer 1: Independent AI Gateway

- Domain: https://ai.bchbenjamin.in
- Responsibility: model inference, rate limiting, provider routing and token accounting.
- Outbound to external model providers.
- Inbound completion requests only.
- No route, credentials or permission to access Personal AI nodes, local files, databases, messages or memory.
- Separate repository and deployment lifecycle.

## Layer 2: Coneale Personal AI Infrastructure

- `hermes.bchbenjamin.in` is the existing Coneale Web compatibility hostname.
  `coneale.bchbenjamin.in` is not yet attached to the Vercel project; preserve
  the old hostname until a new domain is verified.
- `relay-gcp.bchbenjamin.in/pi/mcp/mcp` is the existing public OAuth-protected
  MCP URL. GCP continues to host the separate inference-only AI Gateway and
  public relay; the gateway has no Personal AI credentials or node permissions.
- Oracle `hermes-network-vnic` is the authoritative production control plane:
  Personal AI API, MCP, centralized OAuth, persistent control-plane database,
  and Hermes Agent runtime. The relay routes clients to this service.
- Oracle Beeper is a separate execution/integration host on the private VCN.
  The controller reaches its SSH port, but its dedicated key still needs
  authorization before the controller can operate it.
- Raspberry Pi 5 is an optional independently enrolled worker for shell,
  files, hardware, browser and graphical desktop operations. It is not a hop
  for reaching Beeper or any other node. Its duplicate local API/MCP state is
  not reconciled with Oracle yet; do not overwrite either database.
- Nodaroo is a planned independent worker. It is not registered until its
  controller public SSH key is authorized by the provider.
- The API owns client scopes, task routing, node registry, approvals and audit.
  MCP remains an authenticated adapter. Worker task execution uses each
  selected node's existing authorized execution account.

Directionality: Layer 2 calls Layer 1 for inference. Layer 1 cannot query,
initiate connections to or access Layer 2.
