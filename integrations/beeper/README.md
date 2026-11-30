# Beeper Headless Integration

The Pi uses official Beeper CLI v0.6.4 and Beeper Server v4.3.366 (stable,
production, native ARM64), listening only at 127.0.0.1:23374. The CLI binary is
under ~/.local/share/beeper-cli-0.6.4/bin/beeper. The isolated target
hermes-test is under ~/.config/beeper-headless-test. The upstream CLI-generated
user unit beeper-profile-hermes-test.service is active and enabled.
No graphical desktop session is required.

The owner signed in with the documented /v1/app/setup endpoints and completed
trusted-device verification. CLI v0.6.4's auth email and verification commands
use outdated SDK method names; the interactive owner helpers installed in
~/.local/bin were used instead. Do not reset recovery keys or copy credentials.
The server must run as its standalone user service, not with --jitless:
the latter disables WebAssembly and breaks authentication-related fetches.

## Native Hermes

headless_mcp.py is a local stdio MCP adapter using the authenticated official
CLI target. It exposes exactly five read-only tools: get_accounts, search_chats,
get_chat, list_messages and search_messages. It does not expose credentials,
open a network listener, invoke a shell or offer arbitrary CLI execution.
Configure ~/.hermes-pi/config.yaml's mcp_servers.beeper entry with command
/opt/personal-ai/.venv/bin/python and args pointing to the deployed adapter
~/.local/share/hermes-integrations/headless_mcp.py. Remove the old HTTP/OAuth
settings from that entry. Native Hermes MCP discovery and SDK account and
chat-search calls passed. An already-running Telegram session may still have
cached the original connection; restart/reload under the existing approval policy
and verify live use before declaring the messaging runtime migration complete.

## External MCP

The external Personal AI MCP adapter still targets the old port 23373 and
uses a separate protected credential. It requires an administrator-approved
configuration update and a valid headless-server authorization. Do not route
untrusted clients to the CLI's owner credentials or weaken existing scopes.
Until that change, the old external read_integration(beeper) route is unavailable.
The authenticated node execution path can run the official CLI as the owner.
No message sending permission is added.

## Desktop retirement and rollback

2026-11-30: eight Desktop processes stopped; AppImage, symlink and launch
script archived at ~/.local/share/beeper-desktop-rollback/20261130T110954Z.
~/.config/BeeperTexts preserved. Port 23373 is no longer listening. The legacy
root-owned beeper.service remains failed and enabled; disabling it requires
administrator authorization. Its old executable is absent. Restore the archived
files and protected native Hermes config backup only if rollback is needed.

After retirement, doctor reported ready, eight accounts, three sampled chats
and three sampled messages. Available RAM increased from 1497 MiB to 2423 MiB
at final measurement, swap used decreased from 1355 to 1094 MiB. AWARESPAN,
Personal AI services and KDE Connect remained active. Reboot has not been tested.


## Headless external MCP repair (2026-11-30)

The retired Desktop listener on 23373 is absent; the headless CLI on 23374
remains ready. Commit 610fa03 implements a fixed read-only Unix-socket bridge
with systemd socket activation, restricted to root and the pai-mcp group.
It invokes only the five allowed CLI read tools under the existing owner
identity, with NoNewPrivileges, bounded requests/results, no token transfer
and no TCP listener. Existing beeper:read checks remain in the MCP adapter.
The migration script backs up the old adapter, tests an account request as
pai-mcp, and installs/restarts the MCP service; errors trigger rollback.
Six targeted tests passed. Running the bridge entrypoint as the owner on
pi5 returned eight accounts and one Telegram internship search result
(limit three); no private content was logged in the acceptance report.
Actual systemd/socket acceptance has not run.

Owner sudo is now passwordless, but the remote node runner explicitly
rejects direct privilege escalation. The attempted sudo deployment returned
"Direct privilege escalation is blocked; use an approved Personal AI system
operation". No root installation or MCP restart occurred. Run the reviewed
migration from an authorized local Pi terminal:

    cd ~/personal-ai-infrastructure
    git pull --ff-only origin auth-centralization
    sudo bash deployment/install/migrate-beeper-mcp.sh

Afterward verify external read_integration(beeper,get_accounts,{}) and bounded
search_messages with account telegram. Until then, the owner-authenticated
exec path can invoke integrations/beeper/socket_bridge.py with a JSON request
on stdin. Do not treat source readiness as a live integration fix.
