#!/usr/bin/env bash
set -euo pipefail

source_config="$(dirname -- "${BASH_SOURCE[0]}")/default.conf"
target_config=/etc/keyd/default.conf

config_matches() {
    [[ -e "$target_config" ]] || return 1
    local status=0
    cmp -s -- "$source_config" "$target_config" || status=$?
    case "$status" in
        0|1) return "$status" ;;
        *) return 2 ;;
    esac
}

case "${1:-}" in
    check)
        config_matches || exit "$?"
        # show succeeds for inactive/disabled units, but fails on bus errors.
        state="$(systemctl show keyd.service \
            --property=LoadState --property=ActiveState --property=UnitFileState)" || exit 2
        state=$'\n'"$state"$'\n'
        [[ "$state" == *$'\nLoadState=loaded\n'* \
            && "$state" == *$'\nActiveState=active\n'* \
            && "$state" == *$'\nUnitFileState=enabled\n'* ]]
        ;;
    apply)
        status=0
        config_matches || status=$?
        case "$status" in
            0) ;;
            1) sudo install -Dm644 "$source_config" "$target_config" ;;
            *) exit 2 ;;
        esac
        sudo systemctl enable --now keyd.service
        sudo keyd reload
        ;;
    *)
        echo 'usage: setup.sh check|apply' >&2
        exit 2
        ;;
esac
