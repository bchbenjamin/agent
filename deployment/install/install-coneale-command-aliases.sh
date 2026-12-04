#!/usr/bin/env bash
# Add product-branded command aliases without replacing upstream-compatible helpers.
set -Eeuo pipefail

bin_dir="${CONEALE_BIN_DIR:-$HOME/.local/bin}"
mkdir -p "$bin_dir"

created=()
for pair in \
  "coneale-desktop:hermes-desktop" \
  "coneale-browser:hermes-browser" \
  "coneale-files:hermes-files" \
  "coneale-viewer:hermes-viewer"; do
  alias_name="${pair%%:*}"
  legacy_name="${pair#*:}"
  legacy="$bin_dir/$legacy_name"
  alias_path="$bin_dir/$alias_name"
  [[ -x "$legacy" ]] || continue
  if [[ -L "$alias_path" && "$(readlink "$alias_path")" == "$legacy_name" ]]; then
    continue
  fi
  if [[ -e "$alias_path" || -L "$alias_path" ]]; then
    printf 'Refusing to replace existing command: %s\n' "$alias_path" >&2
    for created_alias in "${created[@]}"; do
      [[ -L "$created_alias" ]] && unlink "$created_alias"
    done
    exit 1
  fi
  ln -s "$legacy_name" "$alias_path"
  created+=("$alias_path")
done

printf 'Coneale command aliases installed: '
if ((${#created[@]})); then
  printf '%s ' "${created[@]}"
else
  printf 'already present or no corresponding helpers installed'
fi
printf '\n'
