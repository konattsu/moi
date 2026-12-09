FROM archlinux:base

RUN pacman -Syu --noconfirm --needed hyprland kitty mesa vulkan-swrast dbus \
    python python-gobject gtk3 gtk-layer-shell lua ttf-dejavu grim \
    sway waybar wl-clipboard librsvg \
    && setcap -r /usr/bin/sway \
    && useradd --create-home --uid 1000 tester
