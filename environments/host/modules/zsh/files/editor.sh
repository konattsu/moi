export LESS="-FMRW"

export EDITOR=vim
export VISUAL=vim
export GIT_EDITOR=vim

alias lg='lazygit'
alias yz='yazi'

# Shell syntax like pips and '&&' cannot be used in `de`.
# For `exec`: if argv[1] starts with `@`, it is treated as an id-label.
# For `up`: if argv[2] is present, it is treated as an id-label.
# The id-label key is always `env`.
# Specifying an id-label is optional.
de() {
  local env="" label=()
  local ids

  case "$1" in
    up)
      shift
      if [[ -n "$1" && "$1" != -* ]]; then
        env="$1"
        shift
      fi

      [[ -n "$env" ]] && label=(--id-label "env=$env")

      devcontainer up \
        --workspace-folder "$PWD" \
        "${label[@]}" "$@"
      ;;

    *)
      if [[ "$1" == @* ]]; then
        env="${1#@}"
        shift
        [[ -z "$env" ]] && {
          print -u2 "Environment name is empty."
          return 1
        }
      fi

      [[ -n "$env" ]] && label=(--id-label "env=$env")

      if (( $# == 0 )); then
        devcontainer exec \
          --workspace-folder "$PWD" \
          "${label[@]}" zsh
      else
        local cmd="${(j: :)${(q)@}}"
        devcontainer exec \
          --workspace-folder "$PWD" \
          "${label[@]}" zsh -ic "$cmd"
      fi
      ;;
  esac
}
