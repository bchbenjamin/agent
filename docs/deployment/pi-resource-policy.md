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
workloads. The owner-local browser controller now enforces cleanup for its own dedicated
sessions: explicit close, automatic one-shot fetch cleanup, idle expiry and
a hard lifetime limit. See [browser control](browser-control.md) for setup,
resource limits and the currently unresolved Pi network-navigation issue.

## Beeper

Official headless Server 4.3.366 is installed, verified and synchronized. The
Electron Desktop has been retired from active use; its profile and archived
executable remain available for rollback. See the
[headless integration runbook](../../integrations/beeper/README.md).
The native Hermes local read-only stdio MCP adapter passed discovery and
account/chat-search tests. External MCP migration and reboot acceptance remain
pending. Keep the headless endpoint private and preserve account credentials.

## Verification

Use free -m and per-application PSS from /proc/<pid>/smaps_rollup where readable.
On 2026-11-30 before browser settings and window close: 1641 MiB available,
1050 MiB swap used. After: 1740 MiB available, 1019 MiB swap used. These are
snapshots, not an isolated causal benchmark. AWARESPAN node and power monitor,
Personal AI API/MCP/node and KDE Connect were left running. Chrome was not
launched during the measurement.

After Desktop retirement: 2423 MiB available, 1094 MiB swap used; all eight
Desktop processes stopped, headless account/chat/message retrieval passed,
AWARESPAN and KDE Connect remained active.
