#!/usr/bin/env bash
# Owner-local, on-demand web viewer. No public endpoint or VNC policy changes.
set -euo pipefail
base="$HOME/.local/share/hermes-viewer"
unit=hermes-viewer.service
case "${1:-}" in
  start)
    [[ -x "$base/venv/bin/websockify" && -f "$base/noVNC/vnc.html" ]]
    systemd-run --user --collect --unit="$unit" --property=RuntimeMaxSec=1800 --property=MemoryMax=200M --property=NoNewPrivileges=yes "$base/venv/bin/websockify" --web "$base/noVNC" 127.0.0.1:6080 127.0.0.1:5900
    ;;
  status) systemctl --user is-active "$unit" ;;
  stop) systemctl --user stop "$unit" ;;
  *) echo "Usage: hermes-viewer start|status|stop" >&2; exit 2 ;;
esac
