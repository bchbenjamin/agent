# Pi resource management

## Priority

Preserve AWARESPAN edge inference and power/thermal monitoring, Personal AI
API/MCP/node, Hermes, Tailscale, Beeper MCP and KDE Connect. Optional development
and browsing should use an enrolled Linux worker or the Box when memory is tight.
See [Linux worker enrollment](linux-worker.md).

## Browser

Use the official native Google Chrome ARM64 package (Google's signed repository).
As verified on 2026-11-30, Chrome 158.0.8127.88 was already installed. Chrome is
now the default desktop browser. Its Local State preferences set Memory Saver
state=2, aggressiveness=2, and background_mode.enabled=false, with a protected
backup under ~/.config/personal-ai/backups. Apply only while Chrome is stopped.
No browsing credentials or profile data belong in this repo.

The Firefox package remains installed, but no Firefox processes were running.
Package removal needs local administrator authorization; do not bypass the
existing privileged-execution policy or delete the user's Firefox profile.
Do not run apt autoremove indiscriminately.

Hermes' canonical SOUL.md contains an owner resource policy: track agent-owned
tabs, close them after each task, close agent-owned windows when no longer
needed, and preserve user-owned/pinned tabs, active downloads/calls and unsaved
forms. Prefer browser-managed discarding for inactive user tabs. Check memory
before heavy tasks; below 1 GiB available, prefer another worker for optional
workloads. This is an agent instruction, not an autonomous tab-closing daemon.

## Beeper

The live desktop window was closed via the compositor's normal close action.
Account retrieval through Hermes MCP still succeeded afterward, and the Beeper
processes remained running. The frontend is not an independent disposable
process: the renderer still consumed substantial RAM (about 1.18 GiB aggregate
PSS after closing the window). Do not kill it simply to reclaim memory.

Beeper's official CLI supports headless hosting, but a migration must be
validated separately before touching the existing account/session. Older
upstream headless builds have had empty-chat API and account migration issues.
Preserve credentials and existing message availability; verify chat reads,
not just the listening port. The installed system service still shows its
historical failed state; boot recovery has not been proven.

## Verification

Use free -m and per-application PSS from /proc/<pid>/smaps_rollup where readable.
On 2026-11-30 before browser settings and window close: 1641 MiB available,
1050 MiB swap used. After: 1740 MiB available, 1019 MiB swap used. These are
snapshots, not an isolated causal benchmark. AWARESPAN node and power monitor,
Personal AI API/MCP/node and KDE Connect were left running. Chrome was not
launched during the measurement.
