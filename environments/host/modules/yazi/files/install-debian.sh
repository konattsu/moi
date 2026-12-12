#!/usr/bin/env bash
set -euo pipefail

keyring=/usr/share/keyrings/yazi-keyring.gpg
source_file=/etc/apt/sources.list.d/yazi.list

case "$1" in
  check)
    [[ -s "$keyring" && -f "$source_file" ]] || exit 1
    cmp -s -- files/yazi.list "$source_file"
    status=$(dpkg-query -W -f='${Status}' -- yazi) || exit "$?"
    [[ "$status" = 'install ok installed' ]]
    ;;
  apply)
    as_root=()
    (( EUID == 0 )) || as_root=(sudo)

    downloaded_key=$(mktemp)
    trap 'rm -f -- "$downloaded_key"' EXIT
    curl -fsSL https://yazi-rs.github.io/builds/yazi-keyring.gpg -o "$downloaded_key"
    "${as_root[@]}" install -Dm644 -- "$downloaded_key" "$keyring"
    "${as_root[@]}" install -Dm644 -- files/yazi.list "$source_file"
    "${as_root[@]}" apt-get update
    "${as_root[@]}" apt-get install -y -- yazi
    ;;
  *) exit 2 ;;
esac
