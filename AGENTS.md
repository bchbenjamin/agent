# Coneale infrastructure agent guidance

- Coneale is the owner's product and infrastructure identity (Cognitive Orchestration Network for Execution, Automation, Learning and Expansion). Hermes Agent is an upstream runtime dependency; retain its attribution and compatibility identifiers where required.
- `DESIGN.md` is the owner-supplied canonical visual reference for all Coneale interfaces, including auth, consent, errors, dashboards, chat and mobile layouts.
- Use the exact black / neutral surface stack, #0075ff action accent, typography and radius tokens in DESIGN.md. Inter is preferred; use only the specified local fallback fonts on security-sensitive pages. Do not load third-party assets from OAuth screens.
- Preserve protocol, authorization and independent approval boundaries when changing UI. Test real redirects, errors, mobile viewport layout and the installed live revision, not just source snapshots.
- Never print, commit or transfer secrets as part of a UI or deployment change.

## Production topology and execution

- Oracle Hermes (`hermes-network-vnic`) is the authoritative production control
  plane: Personal AI API/MCP, OAuth, task orchestration and the canonical
  Hermes Agent runtime. Oracle VMs are production-only; build and test on an
  authorized worker or CI.
- Raspberry Pi 5 is an optional, independently enrolled execution worker for
  terminal, files, hardware and graphical desktop tasks. The Pi is never a
  hop or prerequisite for reaching Beeper, Oracle, Nodaroo, or another node.
- Oracle Beeper is addressed directly over the private VCN. Nodaroo uses its
  own authorized SSH identity and must remain usable when the Pi is offline.
- Native Coneale and authenticated owner MCP should share the same execution
  framework and authorized capabilities. Authentication, individual scopes,
  audit, and independently enforced approval gates remain mandatory. A client
  cannot approve its own privileged task or grant itself trust.
- Graphical access is a first-class worker capability. Use the real desktop
  integration when GUI work is requested, preserve the owner's profiles and
  tabs, and verify visual results. Never substitute shell-only checks for a
  requested graphical acceptance test.
- Keep staged code distinct from installed production code. For gated
  deployment, follow the owner maintenance/approval workflow and report the
  exact installed revision; do not self-approve or infer deployment from CI.
