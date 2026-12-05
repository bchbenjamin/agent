# Owner approvals and individual OAuth permissions

> **Current production approval path (owner-controls-v7):** Task decisions are
> made only with Approve/Reject buttons on the existing private Telegram bot.
> No TOTP, browser decision page, second confirmation, or owner re-entry of a
> release SHA is part of an approved task. The Oracle maintenance executor
> claims only the exact fresh approved deployment request, validates the full
> reviewed main commit and archive digest, backs up changed files, checks
> health, and rolls back on failure. Earlier portal sections below are
> historical and must not be used as current instructions.

The owner chooses each requested scope at consent. Optional permissions and
ChatGPT implicit renewal are unchecked by default; OpenID identity is mandatory
only if requested. Server-side validation rejects tampered scope selections and
persists the selected subset in both the OIDC grant and resource grant.
A fresh consent replaces the previous grant for that browser session. Existing
independent grants remain manageable from the owner sessions portal. Initial
default validity is one hour. Existing already-issued grants are not silently
broadened or globally revoked. Only explicit registered/allowlisted OAuth
clients are supported; arbitrary client metadata URLs remain blocked.
Terminal execution is a broad permission, not a read-only file sandbox.

## Owner approval notifications

An external client never receives tasks:approve or nodes:admin. Its exact
owner-trusted client policy remains independent of the OAuth checklist. The
deployed v7 approval relay uses the existing Telegram bot and sole native
poller. It sends a single inline Approve/Reject message per task and edits that
same message as the decision and execution progress change. It does not launch
a second Telegram poller or give callback credentials to an agent.
See “Single-click same-bot approvals” below for callback integrity, restart,
delivery details. There is no browser decision fallback.

## Historical Oracle portal rollout (v1–v6; superseded)

The numbered portal-install instructions formerly in this section were for
older releases and are no longer current. Do not configure
`PAI_OWNER_APPROVAL_URL`, create a second bot, provision a new owner identity,
or send the owner to a browser approval page. For a reviewed current release,
submit the bounded `owner_maintenance` task through authenticated MCP and use
the existing Telegram approval message. The installed executor handles the
exact approved release. A one-time local administrator bootstrap installed
v7; later deployments do not require administrator SHA re-entry. The former
instructions follow as historical audit context only.

### Superseded v1–v6 procedure

Use tested artifacts from the merged release. Preserve the existing Oracle
service definitions, database, OAuth keys, credentials, and current issuer.
Do not execute tests or install development dependencies on Oracle.
Back up installed files and service environment before deployment.

1. Install updated Python API/MCP source and all its changed dependencies
   (including the execution-placement module), together with the tested
   auth src files. Do not use the GCP install script on Oracle; the Oracle
   service has a separate memory-limited Node path and existing dependencies.
2. Through the local administrator token issuance CLI, create a dedicated
   non-external service identity with **only tasks:approve**, as documented
   by the existing Oracle installer. Store its token at
   /etc/hermes-auth/approval-api-token, root:hermes-auth 0640; never echo it.
   Verify its scopes locally without printing credentials.
3. Configure /etc/hermes-auth/hermes-auth.env (root:hermes-auth 0640):
   PAI_APPROVAL_TOKEN_FILE=/etc/hermes-auth/approval-api-token
   PAI_APPROVAL_TELEGRAM_BOT_TOKEN_FILE=/etc/hermes-auth/approval-telegram-token
   PAI_APPROVAL_TELEGRAM_OWNER_CHAT=<verified existing owner private chat ID>
   PAI_APPROVAL_STATE_FILE=/var/lib/hermes-auth/approval-notifications.json
   Provision the bot credential file from the existing owner's bot settings
   using the protected local admin workflow; do not print or commit it.
   Restrict it root:hermes-auth 0640. Verify the exact existing owner chat,
   never use a guessed or group chat ID. The existing Telegram poller remains
   the sole consumer of Telegram updates.
4. Set PAI_OWNER_APPROVAL_URL=https://relay-gcp.bchbenjamin.in/pi/auth/approvals
   in the API service environment only after deploying the owner portal.
   Restart the affected production services with rollback on health failure.
5. Verify OAuth discovery and the unprivileged MCP handshake; verify the
   approval portal loads its owner authentication form, not the API token.
   Submit one harmless approval-required fixture from a test external client,
   verify it generates exactly one actual Telegram notification, confirm that
   the owner can inspect and approve or deny it from the portal, and verify
   the resulting task status. Verify unauthorized/mismatched requests fail.
   Do not approve previously pending work in bulk. The owner should inspect
   and decide each old request, including task_5708bb66d3b5e5326924ea72.
6. Verify OAuth consent through a real owner-authorized client flow, inspect
   scopes from the issued access token and check refusal of omitted permissions.
   Confirm grant expiry/refresh and revocation. Keep the existing client grant
   until its owner explicitly reauthorizes or revokes it.

The source change does not itself configure production credentials or deliver
a Telegram message. The local administrator performs installation; the
external MCP must not self-approve this rollout.

### Relay routing and firewall

The public Cloudflare tunnel reaches the GCP `device-access-proxy.service`
through `/etc/device-access/nginx.conf`, not the unrelated `nginx.service`.
That config must include `/etc/device-access/hermes-auth.locations.conf`.
The installer now installs this snippet from the same reviewed release and
validates the include before starting the proxy. After a config update, run
`nginx -t -c /etc/device-access/nginx.conf` and restart only
`device-access-proxy.service`; verify its new worker and the public route.

Oracle's public-issuer listener on Tailscale TCP/18083 accepts only the GCP
Tailscale peer `100.86.220.83/32` through firewalld. The introspection listener
on TCP/18084 is not opened to GCP or the public relay. Preserve the old GCP
`hermes-auth.service` until the Oracle revision, owner portal, public OAuth
flow, and authenticated MCP tests all pass. Roll back the GCP proxy from the
root-only `/var/backups/device-access/oauth-route-*` snapshot and restart the
proxy if a route regression occurs.

The previous HTTP 400 was not a Cloudflare challenge: Cloudflare forwarded the
request to the GCP origin, where the old OAuth process handled the approval
path as an expired OIDC interaction. The GCP proxy also had stale workers and
an on-disk config without the OAuth include. A missing Oracle firewalld rule
was a separate connectivity blocker. The install now fixes the durable route
and narrowly permits the Oracle issuer upstream.


## Current owner maintenance requests

Use the MCP operation owner_maintenance, target oracle, with exactly
{"action":"deploy_hermes_control_plane","release":"<full reviewed Git commit SHA>"}.
Requires deploy:execute. Exactly one Telegram approval authorizes the exact
release. After the callback, the maintenance executor changes the task through
queued, running, and completed or failed, then edits the original Telegram
message with its outcome. The ordinary node task runner never claims these
requests. Requesters cannot approve their own work; no raw command or arbitrary
installer is accepted. Legacy `owner_action_required` tasks remain inert.

## Historical bootstrap installer notes (superseded)

The reviewed release includes deployment/oracle/update-owner-controls.sh.
Build the source archive on an authorized worker from the reviewed Git commit,
including control-plane, personal-ai-api, pai_mcp, deployment/gcp/hermes_auth
and deployment/oracle/update-owner-controls.sh. Write that commit SHA into a
RELEASE file in the extracted release directory and verify the transfer hash.
The owner runs the installer in an interactive administrator session on the
Oracle Hermes host, supplying the extracted release directory as its argument.
The owner must confirm the exact reviewed SHA and verified private owner chat
ID. When `/home/opc/.hermes-pi/.env` is a regular file owned by the Hermes
account with restrictive permissions, the installer reads its existing
`TELEGRAM_BOT_TOKEN` directly into protected root-owned storage; otherwise it
requests the token in a hidden local prompt. It verifies the existing bot can
address the supplied private chat using `getChat` only; it does not start a
second Telegram update poller.
The script checks the existing dependency lock, keeps current service units
and databases, takes protected backups, creates an approval-only local identity,
validates the private Telegram chat, updates the selected files, checks live
health and restores files on failure. No dependency installation or heavy tests
run on Oracle. This is a bootstrap and subsequent owner-local rollout tool,
not an executable route accessible to an OAuth application.
Actual notifications and OAuth grants require the acceptance steps above.


## Historical browser form and inspection reliability (superseded)

The owner pages send a strict-origin referrer policy rather than no-referrer:
native same-origin form submissions must carry the actual HTTPS Origin.
Null, missing or foreign origins remain rejected. A dedicated owner-controls
CSRF cookie is reused across review tabs, separate from OAuth interactions.
Owner authentication is not an approval; the page explicitly requires a task
decision. The result is confirmed only when the API response identifies the
exact task and reports the appropriate approved or cancelled state. Rejections
show a recoverable explanation; structured logs contain task ID, outcome and
reason only, without credentials or payloads.

The exact owner-trusted client policy recognizes a small literal inspection
grammar when high-impact terms appear as search arguments. Arbitrary shell
syntax, mutation and ambiguous commands retain the pre-existing approval
decision; untrusted clients receive no new permissions. This is not a general
shell security sandbox. Existing pending requests are not retroactively
approved or rerun. The owner must decide them individually.

The Oracle installer includes the updated authorization module and verifies
owner-controls-v3. Owner-local installation and a real browser approval are
still necessary acceptance gates.


## Historical tiered owner approval (v4; superseded)

Routine approvals use a separate, signed, secure, eight-hour browser session.
An existing authenticated session is sufficient for an explicit POST decision.
Critical approvals require a fresh, replay-protected TOTP for the specific
reviewed task. Rejecting a task does not require additional authentication.
The grant/session manager retains its original ten-minute administrator session.

Risk classification is server-derived: the bounded inspection grammar,
fixed read-only Git commands and service status requests are routine.
Unknown commands, arbitrary interpreters, builds executing unreviewed project
code, persistent-data deletion, credential/security changes, and owner
maintenance are critical. Existing OAuth permissions and the independent
approval queue are unchanged. No pending task is approved automatically.

Direct Telegram buttons use a dedicated approval-only bot (not the native
model-facing Hermes bot). Create it in BotFather, start its private chat
from the verified owner account and provide its token only at the local
installer's hidden prompt. The installer verifies different bot identities,
no existing webhook, and the private owner chat. Leave the prompt empty to
retain link-based review. Never put this token in a model-facing gateway,
chat, Git, or a shared environment. Routine notices display the exact
bounded task payload. Oversized or apparently sensitive payloads use the
secure web portal. Critical notices remain links. Callbacks are verified
against the exact owner ID, private chat, dedicated bot ID, current task
digest, server classification and pending state. The callback service
shares the isolated approval bridge, not its credentials with any client.
No second poller is started on the existing Hermes bot token.

A dedicated bot setup and a real owner callback are required before
claiming production Telegram direct approval is operational.

### Optional bot verification recovery

If dedicated-bot validation fails, the installer reports the failed check (credential, bot identity, webhook, or owner private chat) without printing any credential. It does not install an invalid new credential and disables direct callbacks while completing the web approval upgrade. An existing credential file is preserved for owner review. The original Telegram review links remain available. Only a successfully verified dedicated bot is enabled. Re-run the owner-local installer with the correct dedicated credential after starting its private chat; no production service needs to be reinstalled merely to diagnose a bot token.


## Single-click same-bot approvals (v6 design, retained by v7)

No new Telegram bot or token is required. The existing native gateway remains
the sole polling client. Its Telegram `getUpdates` transport is routed through
a loopback-only relay in the isolated owner authorization service. The relay
consumes only callback queries on the verified owner's private chat and returns
all other updates unchanged. Consumed callbacks are returned as empty updates
so the native poller's offset advances. All other Telegram API calls continue
through the original adapter. There is no second bot or second poller.

Every pending approval, including critical work, has one Approve and Reject
button pair on the original Coneale message. There is no TOTP step-up on the
Telegram callback, no browser approval hop, and no second confirmation. TOTP
remains available for initial owner login and unrelated account security. The
callback must match the configured Telegram user and private chat, original
bot and message ID, unedited message text and markup, exact operation digest,
signed expiry and a still-pending API task. The digest covers task ID, target,
operation, exact payload, requester/client identity, required scope, reason,
consequences and creation time. Callback decisions are atomic and
replay-resistant; requester clients never receive approval credentials or can
approve their own work.

After Telegram records the decision, the relay removes the buttons by editing
that same message, shows execution state, and edits it with the final outcome.
The decision/outcome state is atomically persisted with restrictive file
permissions and recovered after service restart. Since Telegram's `sendMessage`
has no idempotency key, the relay persists an outbox marker before sending; if
the network fails with an ambiguous delivery result, it will not send a
duplicate. That exceptional case is marked in sanitized logs and the existing
owner portal remains the recovery path. No callback credentials or task output
are logged. A result is described as verified only when the worker supplies a
bounded verification summary; otherwise the message states that the worker
reported completion without a separate health probe.

The owner-local installer preserves the existing Telegram bot credential and
disables the optional second-bot path. It deploys the authorization service
and patches only the exact verified upstream adapter
(caafe5389ae585ef77387a962aee05b1bcf17029, pinned adapter SHA256).
It backs up the native files and restores them if the polling transport does
not become healthy. An upstream adapter update requires a new reviewed patch.
The Telegram message is the only approval interface; the former browser form
is read-only and its POST decision route returns HTTP 410. No public ingress
port or new bot credential is opened.

### Constrained approved deployment executor (v7)

The `coneale-maintenance-executor.service` runs one root-owned, fixed executor
on the Oracle control plane. It accepts only a queued, approved,
`owner_maintenance` task targeting `oracle`, with scope `deploy:execute` and
the exact `deploy_hermes_control_plane` action plus full commit SHA. It fetches
only a release reachable from canonical `main`, verifies the Git object and
source archive digest, then invokes the fixed rollback-capable installer.
The installer independently rechecks the exact running approval against the
production SQLite row before changing files. It does not accept shell text,
arbitrary paths, package commands, or a requester-supplied installer.

The installer backs up every changed runtime file, retains databases and
credentials, health-checks API/MCP/OAuth, and restores the previous files and
service state on a failed install. The executor records claim, completion,
failure, interruption, and expiry in the existing hash-chained audit log. A
deployment interrupted after claim is marked failed and is never replayed.
Approved work not claimed within 15 minutes expires. A Telegram decision is
the only additional authorization; it requires no TOTP, browser login, SHA
re-entry, or second confirmation.

Legacy rows in `owner_action_required` are not eligible for execution.
