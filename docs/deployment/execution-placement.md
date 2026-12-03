# Execution placement — owner policy (2026-12-03)

Oracle `hermes-network-vnic` is the control plane only: API, MCP, OAuth,
native Hermes gateway, shared state and lightweight orchestration. It must
not host project workspaces, builds, tests, browser automation or arbitrary
worker jobs. The default worker is `pi5` (Raspberry Pi 5, 4 GB); other
eligible enrolled workers and authorized Codespaces may be selected.
Never fall back to Oracle when a worker is offline or resource constrained.

The API rejects control-plane enrollment, task submission and claiming,
including known hostnames, addresses, roles and legacy entries. The MCP
advertises the policy and rejects reserved IDs. Approval does not override
placement. A worker with general-purpose shell or network access can still
reach remote hosts; this is a routing guard, not a network sandbox. Native
Hermes local terminal and file tools require separate configuration to
route to a worker or be disabled. Do not use SSH as a development fallback.

For explicitly authorized production maintenance, install only artifacts
already built and tested on a worker using the independent administrator
path. Do not provision Oracle as a worker, install dev dependencies there,
or run test suites there. Lightweight runtime health checks are permitted.
The Oracle gateway should fail closed when a remote worker is unavailable.

At rollout, retain existing approval and audit databases and scoped
credentials. Do not merge the divergent Pi and Oracle state as part of this
change. Verify live MCP capabilities, a Pi task, a forbidden Oracle target,
and native Telegram execution targeting the Pi. Do not claim the rollout
is complete before these checks.
