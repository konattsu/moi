# --- NVM ---
export NVM_DIR="$HOME/.nvm"

_moi_nvm_snapshot() {
  local script=$1 entry
  local -A script_stat
  zstat -H script_stat -- "$script" || return 1

  local -a state=(v1 "$NVM_DIR" "$script" "$script_stat[inode]" "$script_stat[mtime]" "$script_stat[ctime]")
  for entry in "$NVM_DIR"/alias/**/*(DN); do
    if [[ -L "$entry" ]]; then
      return 1
    elif [[ -f "$entry" ]]; then
      [[ -r "$entry" ]] || return 1
      state+=( "$entry" "$(<"$entry")" )
    fi
  done
  for entry in "$NVM_DIR"/v[0-9]*(DN) "$NVM_DIR"/versions/{node,io.js}/v[0-9]*(DN); do
    state+=( "$entry" )
    [[ -x "$entry/bin/node" ]] && state+=( node )
    [[ -x "$entry/bin/iojs" ]] && state+=( iojs )
  done
  print -r -- "${(j: :)${(@qqqq)state}}"
}

_moi_nvm_default_version() {
  local script=$1 snapshot previous version temporary cache="$NVM_DIR/.moi-zsh-default"
  [[ -s "$NVM_DIR/alias/default" ]] || return 1
  zmodload -F zsh/stat b:zstat || return 1
  snapshot="$(_moi_nvm_snapshot "$script")" || return 1

  if [[ -f "$cache" && -r "$cache" ]] && {
    IFS= read -r version && IFS= read -r previous
  } < "$cache" && [[ "$previous" == "$snapshot" && "$version" == v<->.<->.<-> &&
                     -x "$NVM_DIR/versions/node/$version/bin/node" ]]; then
    REPLY=$version
    return 0
  fi

  version="$(nvm_resolve_local_alias default 2>/dev/null)" || return 1
  [[ "$version" == v<->.<->.<-> && -x "$NVM_DIR/versions/node/$version/bin/node" ]] || return 1

  # Keep version resolution in nvm. Store its result only if the inputs stayed stable.
  if [[ "$snapshot" == "$(_moi_nvm_snapshot "$script")" ]] &&
     temporary="$(command mktemp "$cache.XXXXXXXX" 2>/dev/null)"; then
    if ! { print -rl -- "$version" "$snapshot" >| "$temporary" && command mv -fT -- "$temporary" "$cache"; } 2>/dev/null; then
      command rm -f -- "$temporary"
    fi
  fi
  REPLY=$version
}

_moi_nvm_activate() {
  local script=$1 active version version_dir REPLY
  [[ "${NVM_SYMLINK_CURRENT:-}" != true && -z "${aliases[node]}${functions[node]}" ]] || return 1

  active="$(whence -p node)" || active=
  if [[ "$active" == "$NVM_DIR/"* ]]; then
    # nvm inherits the selected Node from a parent shell, ahead of the default alias.
    version="${${active%/bin/node}:t}"
    [[ "$active" == "$NVM_DIR/versions/node/$version/bin/node" &&
       "$("$active" --version 2>/dev/null)" == "$version" ]] || return 1
  else
    _moi_nvm_default_version "$script" || return 1
    version=$REPLY
  fi

  version_dir="$NVM_DIR/versions/node/$version"
  [[ "$version" == v<->.<->.<-> && -x "$version_dir/bin/node" ]] || return 1
  # Keep version alias overrides and MANPATH handling with the installed nvm.
  if [[ -e "$NVM_DIR/alias/$version" ]] || nvm_has manpath; then
    nvm use --silent "$version"
  else
    export PATH="$(nvm_change_path "$PATH" /bin "$version_dir")"
    nvm_hash_reset
    export NVM_BIN="$version_dir/bin" NVM_INC="$version_dir/include/node"
    nvm_die_on_prefix 0 "nvm use --delete-prefix $version --silent" "$version_dir"
  fi
  # nvm already handled any activation error. Do not run the activation a second time.
  return 0
}

() {
  local script="$NVM_DIR/nvm.sh"
  if [[ -s /usr/share/nvm/init-nvm.sh ]]; then
    script=/usr/share/nvm/nvm.sh
    if [[ ! -s "$NVM_DIR/nvm.sh" || ! -x "$NVM_DIR/nvm-exec" ]]; then
      . /usr/share/nvm/init-nvm.sh
      return
    fi
  fi
  [[ -s "$script" ]] || return 0

  . "$script" --no-use
  _moi_nvm_activate "$script" || nvm_auto use
  if [[ -s /usr/share/nvm/init-nvm.sh ]]; then
    . /usr/share/nvm/bash_completion
  fi
}

unfunction _moi_nvm_snapshot _moi_nvm_default_version _moi_nvm_activate
