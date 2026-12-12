export NVM_DIR="$HOME/.nvm"

if [[ -s /usr/share/nvm/nvm.sh ]]; then
  . /usr/share/nvm/nvm.sh --no-use
else
  . "$NVM_DIR/nvm.sh" --no-use
fi
