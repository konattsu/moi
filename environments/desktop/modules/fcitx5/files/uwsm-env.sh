# GTK uses the Wayland text-input protocol.
unset GTK_IM_MODULE
export QT_IM_MODULE=fcitx
export XMODIFIERS=@im=fcitx
