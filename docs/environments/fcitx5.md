# Fcitx5・Mozc

[デスクトップの導入](desktop.md) · [キー割り当て](desktop-shell/usage.md#キー割り当て)

`fcitx5` を適用すると、Mozc、候補ウィンドウのダークテーマ、ひらがな入力のトレイアイコンが入る。物理キーボードの配列を変える場合は、[Fcitx5 のプロファイル](../../environments/desktop/modules/fcitx5/files/profile)と [niri の XKB 設定](../../environments/desktop/modules/niri-session/files/config.kdl)を合わせる。既定は日本語配列。

Fcitx5 は [セッションの XDG Autostart](niri-session.md#起動)で起動する。ネイティブの GTK アプリは Wayland の text-input で接続し、Qt と X11 のアプリには [UWSM の環境設定](../../environments/desktop/modules/fcitx5/files/uwsm-env.sh)で Fcitx5 を指定する。
