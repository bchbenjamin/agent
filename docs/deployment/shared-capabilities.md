# Shared Hermes capabilities

The cloud model is a reasoning layer, not a second autonomous Hermes model.
It should discover permitted capabilities, retrieve relevant memory and skills
on demand, execute via the scoped MCP, and save owner-approved durable outcomes.
No blanket tool forwarding: native add-ons retain their existing scopes,
credentials, approval requirements and owner boundaries. Installing a native
MCP or a skill does not automatically grant its tools to every remote client.
Never proxy arbitrary upstream commands or URLs under a read-only scope.

The reviewed machine-readable inventory is
[pai_mcp/capability_catalog.json](../../pai_mcp/capability_catalog.json).
It tracks dependencies, intended access, authorization, deployment limitations,
and documentation. The native profile currently configures personal_ai,
simular_box, beeper and computer-use-linux; the browser and Nogon are separate
node tools. Every integration change must update this inventory and its
runbook in the same commit. CI checks unique identifiers and runbook links;
the catalog is not a live readiness probe. Keep live verification distinct
from source implementation. New add-ons need a pinned upstream source,
license, dependency/resource budget, explicit permissions, smoke test,
rollback plan and documentation before being advertised as available.

## Unslop Anything

Pinned upstream [v3.3.1](https://github.com/erkamyaman/unslop-anything),
commit b33ed35ff240bb90b207f56ee1ccc7e5451cb8cb, MIT.
The exact upstream skill, references, detector and license are vendored in
pai_mcp/shared_skills/unslop-anything. The 203 upstream tests passed on Box.
No npm install or new Pi daemon is needed. The optional detector needs Node
18+; Box has Node 24, Pi does not. Run the detector on a suitable development
node. Do not claim performance profiling or visual checks without doing them.
Respect existing project DESIGN.md and functionality; only use the design
skill for relevant UI/UX tasks. Load SKILL.md and matching reference files
on demand to avoid bloating unrelated model contexts.

Native skill installed on pi5 and verified enabled by the canonical profile
on 2026-11-30; installed SKILL.md matches the vendored bytes.

Native skill installation as the owner:
```sh
install -d -m 700 ~/.hermes-pi/skills/unslop-anything
cp -a pai_mcp/shared_skills/unslop-anything/. ~/.hermes-pi/skills/unslop-anything/
```

Cloud clients can use list_shared_capabilities and read_shared_skill after
the root-managed MCP package is upgraded (including the catalog and skill data files). The latter restricts access to
reviewed files and bounded pages under context:read. Before that upgrade,
the owner's existing terminal task path can read the installed skill files;
shared memory provides the discovery information. The skill does not change
ChatGPT product-wide behavior or grant an AI new permissions.

## Maintenance

Update the pinned version deliberately after reviewing upstream changes,
running upstream tests and checking compatibility. Never blindly execute
remote skill installers. Update this runbook and the catalog during
integration changes. Keep operational secrets in the existing protected
configuration rather than documentation, index, skill files or memory.

See [curated skill stack](skill-stack.md) for additional pinned skills and runtime limitations.
