#!/usr/bin/env bash
# Explicit owner policy change. Run locally as the Pi owner with existing sudo.
set -euo pipefail
umask 077
owner=bchbenjamin
target=/etc/sudoers.d/90-hermes-owner-full
[[ "$(id -un)" == "$owner" && "$(id -u)" != 0 ]] || {
  echo "Run as $owner from an administrator terminal, not as root." >&2; exit 2;
}
[[ $# == 1 ]] || { echo "Usage: $0 --full-owner-sudo | --remove-full-owner-sudo" >&2; exit 2; }
case "$1" in
 --full-owner-sudo|--remove-full-owner-sudo) ;;
 *) echo "Unknown option" >&2; exit 2 ;;
esac
# Authenticate using the normal sudo mechanism, before changing policy.
sudo -v
sudo visudo -c >/dev/null
tmp="$(mktemp)"
stage="$target.pending"
trap 'rm -f "$tmp"; sudo -n rm -f -- "$stage" 2>/dev/null || true' EXIT
printf '%s\n' '# Explicit Hermes Pi owner administrative policy.' "$owner ALL=(ALL:ALL) NOPASSWD: ALL" > "$tmp"
if sudo test -e "$target" && ! sudo cmp -s "$tmp" "$target"; then
  echo "Existing policy at $target differs; refusing to replace or remove it." >&2
  exit 2
fi
if [[ "$1" == --remove-full-owner-sudo ]]; then
  sudo rm -f -- "$target"
  sudo visudo -c
  echo "Hermes-specific passwordless policy removed. Other sudo policies are unchanged."
  exit 0
fi
echo "WARNING: every process running as $owner can obtain root without a password."
echo "This includes native Hermes and owner-level remote execution processes."
# The explicit command-line flag constitutes opt-in; no service account is added.
sudo install -o root -g root -m 0440 "$tmp" "$stage"
sudo visudo -cf "$stage" >/dev/null
sudo mv -T -- "$stage" "$target"
if ! sudo visudo -c >/dev/null; then
  sudo rm -f -- "$target"
  echo "Invalid sudo configuration; removed added policy." >&2
  exit 1
fi
[[ "$(sudo -k -n id -u)" == 0 ]] || { echo "Root probe failed." >&2; exit 1; }
echo "Passwordless root probe passed for $owner."
