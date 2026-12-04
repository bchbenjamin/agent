# End-to-End Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor User as User / Client
    participant Frontend as Coneale Web / Telegram
    participant MCP as Coneale MCP (relay-gcp.bchbenjamin.in/pi/mcp/mcp)
    participant API as Oracle Personal AI API (private control plane)
    participant Agent as Oracle Hermes Agent / managed node agents
    participant Gateway as Layer 1 AI Gateway (ai.bchbenjamin.in)
    participant Edge as Direct execution nodes (Pi / Nodaroo / Beeper VCN)

    Note over User,Gateway: Scenario 1: External Client Task via MCP
    User->>MCP: Call tool `get_node_status` with Bearer token
    MCP->>API: Forward authenticated request
    API->>API: Verify token & scope (`nodes:read`)
    API->>Agent: Query node status via private node connection
    Agent-->>API: Return hardware & service status
    API-->>MCP: Formatted status payload
    MCP-->>User: MCP tool result

    Note over User,Gateway: Scenario 2: Autonomous Agent Inference
    Agent->>Gateway: POST /codex/v1/chat/completions (Outbound)
    Gateway-->>Agent: LLM completion with tool call
    Agent->>Edge: Execute only on the selected authorized node/integration
    Edge-->>Agent: Tool result
    Agent->>Gateway: Send tool result for final response
    Gateway-->>Agent: Natural language summary
```
