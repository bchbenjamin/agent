# Restore Personal AI without the optional SSD

The SSD is not a prerequisite for Personal AI. Essential state belongs on the
microSD at `/var/lib/pai-api/control-plane.sqlite3`, `/var/lib/pai-agent`,
and the canonical Hermes runtime `~/.hermes-pi`.

## One-run recovery

After syncing the repository, run this single reviewed root script in a local
Pi terminal (sudo prompts once if required):

```sh
sudo bash deployment/install/restore-pi-without-ssd.sh
```

It first checks the expected SSD UUID and verified backup candidates using the
SQLite snapshot verifier. A valid source is migrated with the SQLite backup
API and the original remains in place. If no verified source exists, the
owner-authorized fresh path creates the database on microSD. An existing
unverified destination is never overwritten.

Fresh recovery saves `/etc/personal-ai`, client-token files, Hermes `.env` and
integration credentials in a root-only `/var/backups/personal-ai/pre-recovery-*`
directory. It does not remove the SSD or alter Hermes history, Telegram
pairing, Beeper profile data, the AI Gateway key, ingress token, or external
MCP provider credentials. It reissues separate Hermes, ChatGPT, Claude,
context-indexer, administrator, and node credentials. External-brain clients
receive neither `tasks:approve` nor `nodes:admin`; the separate local admin
credential handles owner approvals.

The script starts API before MCP and the node agent, starts the existing
loopback Caddy origin before the outbound Render connector, enables Hermes
user lingering, and restarts the one canonical Hermes gateway. Beeper is
gracefully handed from a manually started instance to `beeper.service` only
when needed. The script performs authenticated local and public MCP
discovery, unauthorized/invalid-token rejection, Pi hostname execution,
shared-memory retrieval across two clients, Box and Beeper read calls, native
Hermes history metadata, and a Calculator launch requested through public MCP
then approved with the separate owner credential. The desktop check requires
the existing graphical session; no headless Electron workaround is used.

## ChatGPT plugin credential

The existing private plugin uses Bearer authentication and the existing public
MCP URL `https://ai.bchbenjamin.in/_ingress/http/mcp/mcp`. After fresh DB
recovery, the new ChatGPT bearer is stored mode `0600` at
`~/.config/personal-ai/external-brain/chatgpt.token`. Enter that value only in
the existing plugin's private connection/authentication settings; do not send
it in chat, a URL, or a support log. Claude uses its separate local token file.

## Backups

The pre-recovery credential copy is local and protected, not an off-device
backup. No age recipient public key or approved backup destination is
configured on this Pi. Before enabling scheduled off-device copies, the owner
must provide an age **recipient/public key** and identify the approved
destination. Never place the age private key on the Pi or in the repository.
After that, use `deployment/backup/prepare-migration-bundle.sh` for a
quiesced, encrypted archive and verify decryption privately.

Do not reboot until the script completes the authenticated public checks.
After successful checks, schedule the separate reboot acceptance with the
owner; verify the SSD remains disconnected and repeat authenticated MCP and
desktop tests after boot.

## Resume when an existing microSD database fails validation

The existing database is checked read-only as the pai-api service account,
not root, to respect SQLite WAL/SHM ownership. The recovery script reports
the exact validation category and file ownership/modes without printing
credentials or records. It never bypasses integrity or audit-chain checks.
If it still fails, retain the database and WAL/SHM files and investigate
the reported SQLite error; do not remove sidecars, reset credentials or
initialize another database merely to make the check pass.

## Resume after successful enrollment and HTTP 000

HTTP 000 is curl's no-response marker, not a server HTTP status. A
Type=simple service may be active before the MCP port starts listening.
The recovery script now waits for bounded local and public rejection
checks, reporting the endpoint and curl exit code. It still fails closed
on unexpected success or policy denial.

To check the running services without restarting them or changing credentials:

```sh
python3 deployment/install/verify-mcp-readiness.py
/opt/personal-ai/.venv/bin/python deployment/install/verify-external-brain-mcp.py \
  ~/.config/personal-ai/external-brain/chatgpt.token
/opt/personal-ai/.venv/bin/python deployment/install/verify-external-brain-mcp.py \
  ~/.config/personal-ai/external-brain/chatgpt.token \
  https://ai.bchbenjamin.in/_ingress/http/mcp/mcp
```

The 401 checks alone do not prove authorized execution. Complete the
remaining recovery acceptance checks before declaring success.
