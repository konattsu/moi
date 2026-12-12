#!/usr/bin/env bash
set -euo pipefail

# Debian-family packages use different keys depending on the LazyGit version.
format=$(/usr/bin/lazygit --config | awk '
  /^git:/ { in_git = 1; next }
  /^[^[:space:]#]/ { in_git = 0 }
  in_git && /^[[:space:]]+(diffRenderers|pagers|paging):/ { print $1 }
') || exit 2
case "$format" in
  diffRenderers:) source_file=files/config.yml ;;
  pagers:) source_file=files/config-pagers.yml ;;
  paging:) source_file=files/config-debian.yml ;;
  *)
    echo "Cannot determine the diff configuration format for /usr/bin/lazygit" >&2
    exit 2
    ;;
esac

destination="$HOME/.config/lazygit/config.yml"
if [[ -L "$destination" || ( -e "$destination" && ! -f "$destination" ) ]]; then
  echo "Cannot write LazyGit configuration to $destination" >&2
  exit 2
fi

case "$1" in
  check)
    [[ -f "$destination" ]] || exit 1
    mode=$(stat -c '%a' -- "$destination") || exit 2
    [[ "$mode" = 644 ]] || exit 1
    cmp -s -- "$source_file" "$destination"
    ;;
  apply)
    staging=$(mktemp "${destination}.XXXXXXXX")
    trap 'rm -f -- "$staging"' EXIT
    install -m 644 -- "$source_file" "$staging"
    mv -fT -- "$staging" "$destination"
    ;;
  *) exit 2 ;;
esac
