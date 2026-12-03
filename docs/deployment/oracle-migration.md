# Oracle migration and disaster recovery

## Scope and decision

Oracle hosts the intended Layer 2 (Personal AI control plane, shared context,
MCP and canonical Hermes runtime). The independent inference Gateway at
ai.bchbenjamin.in is not migrated or granted device access. The existing
Hermes VM is Oracle Linux 10.2 on x86-64; use only the existing instance and
disk. Do not infer free-tier eligibility or provision more cloud resources.
This deployment does not require a Pi SSD, Raspberry Pi kernel, graphical
session or user UID 1000.

## Live migration journal — 2026-12-03

### Source verified

- Raspberry Pi 5, Debian 13, ARM64; active root on the microSD. `/mnt/pi_data`
  is not mounted and Personal AI no longer depends on the external SSD.
- Canonical Hermes runtime: `/home/bchbenjamin/.hermes-pi`; Hermes Agent
  v0.23.3 at source commit `caafe5389a`. Runtime size is about 750 MiB. Its
  native SQLite state passed `quick_check` and contains 37 sessions and 552
  messages. Runtime transfer must preserve configuration, secrets, memory,
  conversations and skills but must not copy ARM64 virtual environments or
  executables.
- Personal AI production database:
  `/var/lib/pai-api/control-plane.sqlite3` (about 3.2 MiB). An online SQLite
  staging snapshot is stored root-only at
  `/var/backups/oracle-migration/control-plane-stage.sqlite3`. Integrity and
  audit-chain checks passed. Snapshot inventory: 5 clients, 5 token hashes,
  one registered Pi node, 472 tasks, 22 context documents and 964 audit
  events; task states: 412 completed, 57 failed and 3 approval-required. The
  node result spool was empty. This is not the final quiescent cutover copy.
- Personal AI API, MCP and node services remain active on the Pi. Hermes
  Telegram polling remains on the Pi. No production endpoint or client has
  been switched.

### Destination verified

- Oracle instance `hermes-agent`, host `hermes-network-vnic`, private IP
  `10.0.1.42`, Oracle Linux Server 10.2, x86-64; about 1 GiB provisioned RAM,
  30 GB boot disk, SSH through `oci-beeper`, and passwordless sudo verified.
- Both Oracle VMs had `crashkernel=1G-64G:448M,64G-:512M` and only about 498
  MiB usable. Kdump was active, with no vmcore test recorded. Root-only boot
  configuration backups were made under `/var/backups/boot-memory-*` on each
  VM. Kdump was disabled, the reservation was removed from BLS entries and
  persistent defaults, and each VM was rebooted separately. SSH recovered on
  both. Hermes now has 945 MiB (`MemTotal` 968,564 KiB), no crash reservation,
  and 1.5 GiB swap (498 MiB preexisting plus a persistent 1 GiB swapfile).
  Verify Beeper CLI health after its reboot before calling
  its maintenance complete.
- Tailscale 1.106.3 is installed, enabled and enrolled as a separate device
  (`hermes-agent`, `100.124.153.66`); the Pi retains its own identity. Oracle
  pinged the Pi directly (13 ms). Oracle-to-GCP ping works over DERP (roughly
  260–777 ms). Tailscale Serve was later enabled for private API/MCP routes;
  Funnel remains disabled. An SSH attempt from GCP to Oracle triggered
  Tailscale SSH's additional owner check and was not bypassed.
- After reboot, the separate `oci-beeper` host recovered with 945 MiB RAM,
  kdump disabled and SSH active. The OCI CLI files are under
  `/home/opc/.local/oci-cli/bin/oci` rather than PATH. No Beeper service,
  process or package was found in the post-reboot inventory; its existing
  headless integration must be located/verified before cutover.
- `deployment/oracle/install-core.sh` supports Debian-family `apt` and Oracle
  Linux-family `dnf`, and its sudo path checks Git cleanliness as the
  checkout owner so it does not take ownership of `.git/index`. Oracle Git
  2.52 is installed and a clean checkout of the current
  `auth-centralization` branch is staged. A normal restore safely rejected
  the source snapshot because it contains 3 approval-required tasks. The
  staging restore path was subsequently used for loopback/private testing;
  see the dated update below. Final production migration still requires owner
  reconciliation and a quiescent final snapshot.

### Cutover still pending

1. Complete the GCP Tailscale SSH owner check, then verify GCP-to-Oracle
   private connectivity and the OAuth introspection path.
2. Complete any remaining staging OAuth-introspection checks, then verify
   all clients, scopes and MCP tools before changing the public relay.
3. Hermes and Personal AI staging installs already exist on Oracle. Before
   cutover, reconcile approvals, take a final consistent state copy, and
   verify runtime state without copying ARM binaries. Keep Oracle Telegram
   polling disabled until the Pi poller is stopped, then run exactly one.
4. Move the Pi node and public GCP relay only after private connectivity and
   authenticated task execution work. Pi remains the execution node; desktop
   and Wayland control stay local.
5. Take final quiescent backups and test rollback before retiring source
   services. The original Pi remains intact for rollback.

No final snapshot, public MCP switch, or Telegram ownership transfer has
completed. Oracle Tailscale enrollment and staging Hermes install are done.

| Component | Now | Target |
|---|---|---|
| Personal AI API/SQLite | Pi microSD (`/var/lib/pai-api`) | Oracle boot volume, single writer after cutover |
| External MCP | Pi, Render relay | Oracle direct HTTPS ingress; Pi bridge retained for local integrations until federation is tested |
| Hermes native runtime | Pi is production; Oracle has isolated staging copy | Oracle after final quiesced state migration |
| Telegram | Pi Hermes polling | Exactly one canonical Hermes poller, eventually Oracle |
| Beeper and Wayland | Pi | Pi, accessed through explicitly authenticated private tools |
| Simular Box | Existing HTTPS MCP | Same provider, dedicated authorized credential |
| Redmi whyred | Planned native Termux inference | Same private inference node |
| Morphic | Existing Vercel deployment | Same frontend, change upstream only after tests |
| ChatGPT private plugin | Existing account plugin | Update endpoint, not recreate plugin |

## Verified Oracle staging update — 2026-12-03

- The staging restore and services are installed on Oracle. The production Pi
  database and services remain authoritative and running; there has been no
  public relay, ChatGPT connector, node URL, or Telegram cutover. Oracle uses
  the source control-plane database as an isolated staging copy. It has one Pi
  node and 3 approval-required tasks; no Oracle node agent is enabled. Do not
  approve those tasks automatically or use this staging copy as the final
  migration.
- Oracle Personal AI API and MCP services are enabled and active on loopback
  ports 8000 and 8765. SQLite `quick_check` passed. This build exposes 24 MCP
  tools. API, MCP and node credentials remain isolated; no Oracle node agent
  is enabled.
- The Hermes gateway user service is enabled with lingering for `opc`. It runs
  upstream Hermes v0.23.3 at commit
  `caafe5389ae585ef77387a962aee05b1bcf17029` in a native x86-64 Python
  environment. Canonical runtime: `/home/opc/.hermes-pi`. Migrated SQLite
  files passed integrity checks and contain 37 sessions / 552 messages.
  Telegram is disabled on Oracle so the Pi remains the sole bot poller. Hermes
  API binds loopback port 8642; authenticated `/v1/models` and
  `/v1/capabilities` returned 200.
- Hermes inference was verified through the configured Gateway using the
  `gemini-3.5-flash-lite` route: a direct Gateway request returned 200 in
  15.09s; a Hermes API request returned 200 in 26.04s. The prior
  `ai-gateway-fast` alias selected `groq/openai/gpt-oss-20b`, returned
  model-not-found, and ended in Gateway 504. The generic alias timed out
  before headers in a 90.4s probe. Only the Oracle staging runtime default was
  changed for the successful check; Pi and production Gateway settings were
  not changed. Revisit routing before any Telegram cutover.
- Oracle Tailscale Serve publishes loopback API/MCP over tailnet HTTPS only;
  Funnel remains disabled. The URLs are
  `https://hermes-agent.tail7fd6e5.ts.net/` and
  `https://hermes-agent.tail7fd6e5.ts.net/mcp`. TLS validates from the Pi and
  application authentication remains required. The SDK initially returned
  421 for the tailnet Host header. The MCP implementation now accepts exact
  additional hostnames via `PAI_MCP_ALLOWED_HOSTS`, retains DNS-rebinding
  protection, and rejects wildcard entries. Configure the exact Oracle
  tailnet hostname in the MCP service environment before using the endpoint.
- An authenticated Oracle MCP `submit_task` call executed `hostname` on the Pi
  while the Pi node temporarily targeted the staging API. The task completed
  with exit code 0 and output `raspberrypi`. The original Pi node environment
  was restored and its service restarted, so the Pi again reports to the
  original production API. This verifies staging task execution only, not
  production cutover or a persistent Oracle heartbeat.
- After deploying the exact-host change, a real Streamable HTTP MCP client
  connected from the Pi to the Oracle tailnet URL: `initialize` returned 200,
  `tools/list` returned 24 tools including `list_nodes`, and `list_nodes`
  returned 200 without an MCP error. Unauthenticated GETs to both the Oracle
  private endpoint and the existing public relay returned 401 with the
  protected-resource metadata challenge. OAuth/bearer validation remains at
  the API/MCP services; no credential values were logged or documented.
- The Oracle MCP service restarted once for the change and is active/enabled;
  its current restart count is zero. The API and MCP Linux accounts cannot
  read one another's environment files. Oracle has no `pai-agent` account or
  node-agent service yet, so node-account isolation is not claimed there.
  Current sample: API 21 MiB, MCP 40 MiB, Hermes gateway 270 MiB resident;
  Oracle shows about 190 MiB available RAM and 360 MiB swap in use. These are
  point-in-time values, not capacity guarantees.
- Full Personal AI test suite passed: 156 passed, 4 skipped, 4 upstream
  deprecation warnings. `git diff --check` passed. The focused transport tests
  were included. The deployed MCP module was updated from the tested commit;
  its application-level DNS-rebinding protection remains enabled.
- Public MCP still routes through the existing GCP relay to the Pi. Final
  database migration is blocked on owner reconciliation of 3 approval-
  required tasks. Public relay migration is separately blocked on the pending
  GCP Tailscale SSH owner check; neither authorization boundary was bypassed.

## Phase 0 — capture and rehearse

1. Run the [Pi recovery checks](pi5-runbook.md), including an authenticated
   MCP discovery and real hostname task. Record actual deployed revision,
   service enablement and remaining integration failures, not raw secrets.
   Confirm the Pi's service recovery timer and exact UUID mount as well; API/MCP
   health without the data volume is not an acceptable recovery state. The
   timer must not mount or repair an unstable volume.
2. On the Pi, use the new online SQLite snapshot command as owner-approved
   administrator:
   ```sh
   sudo install -d -o pai-api -g pai-api -m 0700 /var/backups/personal-ai
   sudo python3 deployment/backup/control-plane-snapshot.py snapshot \
     /var/lib/pai-api/control-plane.sqlite3 \
     /var/backups/personal-ai/pai-rehearsal.sqlite3
   ```
   A rehearsal copy contains private memory and hashed credentials; encrypt
   before off-device transfer. Keep it private and do not expose rehearsal
   services or attach production workers. Use age with an owner-controlled
   recipient/public key and verify decryption on a private host, or another
   reviewed authenticated encryption workflow. Store recovery keys separately
   from encrypted backups. Never upload unencrypted data to Git or Box.
3. Make separate protected backups of the canonical Hermes runtime
   `~/.hermes-pi` (including config, .env, native memory, sessions, skills,
   OAuth state and pairing), the existing service unit/drop-ins, client
   token files under `~/.config/personal-ai`, and node configuration. Stop
   the canonical Hermes user service during the final filesystem backup so
   SQLite and related WAL files are consistent; preserve permissions and
   inspect the actual installed paths. Do not archive ~/.hermes dependencies,
   unrelated home directories, Beeper profile or browser passwords for
   routine cloud migration. Beeper stays on the Pi; back it up separately
   under the owner's control. Treat these archives as secrets.
4. On a fresh isolated VM, clone this repository, review the commit and run
   the cloud core installer against synthetic data first. Do not use the
   Pi's first-install script on Oracle.

## Phase 1 — final control-plane migration

Stop accepting new tasks: disconnect external clients and disable ingress
before taking the final snapshot. Drain queued, approval-required and running
tasks with the owner. Verify the node's pending result spool is empty; never
replay uncertain commands or delete undelivered results. Stop the Pi node
agent and old API/MCP writers only after drain. Keep the old services stopped
until rollback or an explicit cutover plan.

```sh
sudo python3 deployment/backup/control-plane-snapshot.py snapshot \
  /var/lib/pai-api/control-plane.sqlite3 \
  /var/backups/personal-ai/pai-final.sqlite3 --quiescent
```

Transfer the encrypted snapshot to the new VM over authenticated transport.
Decrypt into a protected directory. Verify file integrity and the task
status counts. Do not copy a live SQLite file alone or keep two writable
copies.

On the **new** Oracle VM only:

```sh
git clone https://github.com/bchbenjamin/agent.git ~/personal-ai-infrastructure
cd ~/personal-ai-infrastructure
sudo bash deployment/oracle/install-core.sh --restore /protected/pai-final.sqlite3
```

For a fresh empty deployment omit --restore. The installer provisions isolated
service accounts, installs dependencies, verifies the database and enables
loopback-only API/MCP system services. It refuses existing installations.
A new local administrator token is generated; restored scoped client and node
tokens are preserved by their stored hashes. Existing Pi-side token files
must be kept. No fresh node enrollment is enabled by default. Verify the
admin credential and audit chain locally, then verify an existing external
client token against the destination. Revoke stale credentials explicitly.

If the installer fails, inspect its reported phase and service logs locally;
do not delete a partial installation or re-run blindly.

## Phase 2 — reconnect Pi and publish the MCP

Start with a private Tailscale or verified SSH transport. Do not open TCP
8000 or 8765 to the Internet. One supported topology, after establishing
SSH on the VM and authenticating the Pi's dedicated tunnel key, is:

- Pi local forward 127.0.0.1:18000 -> Oracle 127.0.0.1:8000 for the node
  agent and Pi-side MCP adapter. Use the existing node credential, set
  PAI_API_URL=http://127.0.0.1:18000 in their protected environment files,
  then start the node and MCP services. Verify real heartbeat and task output.
- Pi reverse forward Oracle 127.0.0.1:18765 -> Pi 127.0.0.1:8765 for the
  Pi integration MCP if needed. Keep the Oracle listener on loopback
  (GatewayPorts disabled); restrict tunnel accounts and permitted forwarding
  addresses, verify server host key. Example command for an already
  authorized SSH user (replace OCI_HOST and user):
  ```sh
  ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
    -L 127.0.0.1:18000:127.0.0.1:8000 \
    -R 127.0.0.1:18765:127.0.0.1:8765 tunnel-user@OCI_HOST
  ```
  Run under an enabled, dedicated systemd service after manual acceptance;
  document actual account, key path and host key fingerprint locally.
  This is a proposed transport, not installed or tested.
- An Oracle-local MCP at 8765 can access Oracle context/tasks but not Pi's
  loopback Beeper or Hermes API. In the initial control-plane-only migration,
  expose the Pi-side MCP through the reverse forward if those integrations
  must remain available. Full remote federation is still pending; do not
  imply that Oracle-local MCP already provides Pi desktop or messaging.
- After verifying TLS and bearer authentication, configure the proposed
  mcp.hermes.bchbenjamin.in DNS and Caddy site with the template in
  deployment/oracle/Caddyfile.mcp.template. Choose 8765 for cloud-core
  MCP or 18765 for the Pi bridge after a successful private test. Allow only
  necessary HTTPS/ACME and restricted administration traffic in both OCI
  security rules and host firewall. Never publish enrollment or approval
  endpoints. Do not modify the inference gateway DNS or Vercel portfolio.

Update the existing private ChatGPT plugin configuration and Claude
connectors after the new endpoint passes live discovery. Preserve plugin
identity and client credentials; update Morphic separately. Retire the old
Render relay only after all clients pass. Gemini requires a compatible OAuth
flow; the bearer-only implementation does not currently satisfy its web UI.

## Phase 3 — move Hermes native runtime separately

Install the reviewed Hermes upstream version from upstreams/manifest.yaml
and compare with the actual Pi version. Restore the protected canonical
runtime home into the new owner's home with correct ownership; restore
configuration and keys through the owner's secret store. Do not copy venvs
or architecture-specific binaries. Adapt absolute paths, native API bind
address and MCP URLs for the target. Start with Telegram polling disabled;
do not create a second consumer of the same bot. Verify native history,
memory, actual tool continuation, owner approval, Morphic session behavior
and private MCP integration with the Pi. Only then stop the Pi Hermes
gateway and activate the Oracle poller. If Beeper OAuth cannot be reused,
re-authorize on the Pi through its supported flow. Keep desktop control
local; an Oracle server cannot directly inherit Pi Wayland sockets.
Do not modify the Gateway provider or credentials.

## Acceptance and rollback

- API health, 401 for missing/invalid auth, MCP initialize and 13 baseline
  tools, correct client scopes, owner-only approval.
- Real Pi hostname task, separate Box health probe, Beeper discovery,
  native history and approved shared context write/read across clients.
- Confirm inference is not invoked by direct MCP tools.
- Restart API/MCP, reconnect tunnel, reboot VM and Pi, verify enabled
  services, mounts, memory, task state and node heartbeat.
- Verify exactly one Telegram poller and real frontend session continuity.
- Verify encrypted backup restoration on a disposable private destination.
- If cutover fails before new writes, stop Oracle writers and reconnect
  Pi clients to original API. If Oracle accepted writes, snapshot its
  quiescent state and reconcile/restore before restarting the old Pi;
  never silently discard new history or replay completed tasks.
- Full Box shell/files, Pi desktop federation, Beeper writes, native memory
  synchronization, Gemini OAuth and bulk conversation imports remain
  feature work, not completed migration capabilities.

Record each result with exact revision and timestamp. Do not declare Oracle
ready solely because the installer or local test suite succeeds.

### Encrypted final recovery bundle

After the phase-1 drain and shutdown, also stop the canonical Hermes user
gateway (and any other processes writing its state). Install age from the
OS package repository and supply an owner-controlled file of age public
recipients. Use a private destination on mounted persistent storage:

```sh
sudo bash deployment/backup/prepare-migration-bundle.sh \
  /path/to/age-public-recipients.txt \
  /var/backups/personal-ai/hermes-final.tar.gz.age
```

This is optional and intentionally requires stopped services. It includes
the consistent control-plane snapshot, source revision, the protected
Personal AI configuration, canonical Hermes runtime and available client,
node and user-systemd configuration. It does not archive a Beeper profile,
browser passwords or the application venv. The temporary SQLite snapshot is
protected on the microSD and cleaned up; the final archive is encrypted. Check
for state symlinks and external dependencies before relying on the bundle.
Do not copy the age private key alongside the backup. Verify decryption
and inspect the archive in a protected staging directory; never extract
the bundle directly over an active Oracle or Pi installation. Restore
individual components with the runbook and correct ownership. This helper
has not been executed with actual Pi state.
