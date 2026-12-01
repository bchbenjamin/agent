# Box-parity tools and browser integration (2026-12-01)

## Workspace tools

`~/.local/bin/hermes-files` is installed on pi5. Source: integrations/files/controller.py.
Dedicated MCP `file_action` supports list/read/write/edit/mkdir in two explicit roots:
`workspace` = ~/hermes-workspace, `infrastructure` = ~/personal-ai-infrastructure.
No hidden paths, symlinks, deletion or arbitrary shell. Writes create by default,
updates require the read SHA-256, and edit requires one exact match. Text files
are capped at 1 MiB, individual requests at 12 KB and read pages at 10,000
characters. Requires relevant files:read/write and the existing terminal
authorization. This is not a filesystem sandbox for arbitrary terminal calls.

## Desktop batching

`desktop_plan` runs up to six prevalidated input steps against a single exact
window title. The existing native Wayland controller checks focus before each
input, serializes helper invocations using a local seat lock, stops on failure,
and can return a final image via desktop_result. It is not a general script
runner or a guarantee that the application acted as intended. The shared
desktop must not be controlled simultaneously by the owner and other agents.
Live fixture: focus/click/type/Home/type/click, expected text and callback
verified, screenshot returned, fixture closed. Workspace write/read/edit and
stale-hash/overwrite refusal also passed live. Helpers work through authorized
exec today; external dedicated wrappers need an owner-approved MCP upgrade.
Scroll/drag routes still lack a dedicated live acceptance test.

## Playwright

Microsoft @playwright/mcp 0.0.86 installed under ~/.local/share/hermes-playwright
with three npm packages, lockfile, no package scripts and no downloaded browser.
Reused Hermes managed Node 26.12.1. Node is not on the remote task PATH and V8
crashes in the memory-restricted runner; the normal owner application unit
successfully installed and ran the package, without changing the runner or
granting root. Native profile ~/.hermes-pi/config.yaml includes the Playwright
stdio server with --extension --background and an include-list of 15 browser
tools; arbitrary JS/code, uploads, network bodies and dialogs are not in that
list. Native MCP test discovered the upstream 25 tools; this tests server
discovery, not the actual agent's filtering or attachment. Cached gateway
sessions may need to reload tools.

Install the official Playwright browser extension using the link in
https://github.com/microsoft/playwright-mcp#browser-extension.
The owner must explicitly authorize the connection and select an agent-owned
tab/group; no extension detected in the inspected Chrome profiles. Never
extract cookies or tokens. Close agent-owned tabs as soon as unused and verify
closure. Do not run browser_close on a group containing personal tabs.
Existing authenticated browser interaction, external Playwright proxy and
OfferLens acceptance remain pending; isolated Chrome navigation remains
unresolved.

## Private viewer

Pi Desktop Bridge is a client-side SSH viewer, so we chose the equivalent
noVNC/Websockify approach with the existing WayVNC server, avoiding a second
VNC daemon or a public endpoint. noVNC 1.7.0 pinned to
63107bd06d9e1f6136ff21aeda8cd62cbf0d433e, websockify 0.13.0 in an owner venv,
resolved Python dependencies recorded in ~/.local/share/hermes-viewer/requirements.lock.
The helper `hermes-viewer start` opens only localhost:6080, with 30-minute
maximum runtime and requested 200 MiB memory cap. `hermes-viewer stop` closes
only the new viewer unit. Use an authenticated SSH tunnel from the viewing
device to localhost:6080, then open http://127.0.0.1:6080/vnc.html.
The existing VNC authentication remains required; no saved credentials or
public port changes. Existing VNC advertises RFB security types 19,129,5;
no unauthenticated type 1 was advertised. Its existing listener is on
*:5900; review network/firewall exposure separately rather than silently
change the owner's existing setup. Actual end-user viewer login and RFB
security-type compatibility require acceptance. A browser viewer is not
a ChatGPT embedded MCP App.


Live viewer transport acceptance on pi5: helper launch succeeded, noVNC HTML
returned HTTP 200, only 127.0.0.1:6080 listened, WebSocket upgraded with HTTP
101, and the proxied WayVNC returned the RFB 003.008 greeting. Stopped the
test unit; status inactive. AWARESPAN active. This did not authenticate a
VNC user or demonstrate an actual rendered remote screen.

See [browser workflow and auxiliary diagnostics](browser-workflow-diagnostics.md) for the later vision, compression and local browser acceptance results.
