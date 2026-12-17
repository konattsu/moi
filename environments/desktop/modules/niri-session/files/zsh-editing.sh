if [[ -o interactive && -n ${NIRI_SOCKET:-} ]]; then
  bindkey -e
fi
