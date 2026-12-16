#!/usr/bin/env bash
set -euo pipefail

mode=$1
desktop_id=imv.desktop
desktop_file="/usr/share/applications/$desktop_id"
mimeapps="${XDG_CONFIG_HOME:-$HOME/.config}/mimeapps.list"

mime_types=$(sed -n 's/^MimeType=//p' "$desktop_file") || exit 2
if [[ -z "$mime_types" ]]; then
  printf 'No MIME types declared in %s\n' "$desktop_file" >&2
  exit 2
fi
IFS=';' read -r -a mime_types <<< "$mime_types"

# GIO can select a fallback even when no user default is saved.
configured_types=
if [[ -e "$mimeapps" ]]; then
  configured_types=$(awk -F '=' -v desktop_id="$desktop_id" '
    /^\[/ { defaults = ($0 ~ /^\[Default Applications\][[:space:]]*$/) }
    defaults && $1 ~ /^image\// {
      split($2, apps, ";")
      gsub(/^[[:space:]]+|[[:space:]]+$/, "", apps[1])
      if (apps[1] == desktop_id) {
        mime_type = $1
        sub(/[[:space:]]+$/, "", mime_type)
        print mime_type
      }
    }
  ' "$mimeapps") || exit 2
fi

for mime_type in "${mime_types[@]}"; do
  [[ "$mime_type" == image/* ]] || continue
  associations=$(LC_ALL=C gio mime "$mime_type") || exit 2
  default_line=${associations%%$'\n'*}
  if [[ "$default_line" == "Default application for "*": $desktop_id" &&
        $'\n'"$configured_types"$'\n' == *$'\n'"$mime_type"$'\n'* ]]; then
    continue
  fi
  [[ "$mode" == apply ]] || exit 1
  gio mime "$mime_type" "$desktop_id"
done
