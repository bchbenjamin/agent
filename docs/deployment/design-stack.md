# Frontend design stack

Reviewed 2026-12-01. Keep design guidance separate from project dependencies.
Existing UI/UX Pro Max, Taste and Unslop adapters remain. Add pinned Impeccable
and Emil design engineering guidance, plus a separate UI/UX Pro Max CSV
subset and local stdlib search. Source pins and licence copies accompany each.
These are curated adapters, not full upstream plugins. The Impeccable
executable, all upstream generators/hooks and additional runtime packages
are not installed. No new daemon.

Design task flow: read the project's DESIGN.md; use UI/UX Pro Max or Taste
for direction, Impeccable for audit, Emil for interaction/motion, and
browser QA for real visual acceptance. Use the minimum relevant guidance.
The local search helper supports styles, colors, typography, products,
ux-guidelines, motion, charts, react, shadcn and html-tailwind. It ranks
keyword matches, not the upstream BM25/design-system generator. No automatic
design token writes. A match is an untrusted reference suggestion.

Project-level choices: shadcn/ui, Tailwind CSS, Radix primitives, Lucide,
Motion, Magic UI (only when appropriate), Floating UI, Sonner, dnd kit,
Recharts. Install only what the current project needs, respecting its
framework and existing dependencies. Storybook is on-demand project QA,
not a permanent service. Playwright is already registered natively; existing
Chrome attachment is not verified. Penpot official MCP is optional for
authorized design-file workflows, not a mandatory local deployment.

Native skill paths are ~/.hermes-pi/skills; helper ~/.local/bin/hermes-design-search.
External shared-skill updates require the reviewed MCP capability upgrade.
