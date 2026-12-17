# niri セッション

[デスクトップの導入](desktop.md) · [desktop-shell の起動](desktop-shell/design.md#desktop-shell-の起動)

## 起動

`niri-session` は niri、UWSM、X11 互換の xwayland-satellite、認証エージェント、画面共有とファイル選択用の XDG Desktop Portal を導入する。ログイン一覧へ登録する場合は `niri-greeter` を選ぶと `niri-session` も適用される。TTY では適用したユーザーでログインし、`~/.local/bin/moi-niri-session` を実行する。

セッション基盤だけを試す場合は、シェルの設定を適用していないユーザーを使う。既に配置した設定は、次回の適用でモジュールの選択から外しても残る。

1. UWSM の systemd ユーザーサービスが `niri-session` を実行し、`niri-session` は `niri --session` に切り替わる。niri は設定を読み、Wayland と IPC のソケットを用意する。`WAYLAND_DISPLAY` と `NIRI_SOCKET` を自身の環境に設定し、systemd のユーザー環境と D-Bus の起動環境にも渡してから、systemd に起動準備完了を通知する。 [niri-session](https://github.com/niri-wm/niri/blob/v26.04/resources/niri-session) · [niri の起動処理](https://github.com/niri-wm/niri/blob/v26.04/src/main.rs#L135-L235)
2. niri は `spawn-at-startup` に従い、MATE の polkit 認証エージェント、swayidle、壁紙用の swaybg の順に起動を指示する。`desktop-shell` を導入すると、その起動指示が後に続く。各コマンドの起動処理は非同期で進む。 [niri の設定](../../environments/desktop/modules/niri-session/files/config.kdl) · [niri のコマンド起動処理](https://github.com/niri-wm/niri/blob/v26.04/src/utils/spawning.rs#L59-L77)
3. UWSM 側では `WAYLAND_DISPLAY` と `NIRI_SOCKET` が systemd のユーザー環境にそろってから `graphical-session.target` が起動し、その後 XDG Autostart が導入済みのアプリを起動する。この処理は niri の `spawn-at-startup` と並行して進む。 [UWSM の niri プラグイン](https://github.com/Vladimir-csp/uwsm/blob/master/uwsm-plugins/niri.sh) · [UWSM の自動起動の説明](https://github.com/Vladimir-csp/uwsm#readme)

## 設定

[config.kdl](../../environments/desktop/modules/niri-session/files/config.kdl) でウィンドウ配置、入力、出力、キー割り当てを管理する。内蔵画面 `eDP-1` の倍率は 200%。niri 26.04 以降の optional include で、導入済みの `fcitx5` と `desktop-shell` の設定を読み込む。シェルを導入すると、workspace 移動と列幅の段階切替はシェルの処理に切り替わる。 [シェルのキーバインド](../../environments/desktop/modules/desktop-shell/files/config/niri.kdl)

[swayidle の設定](../../environments/desktop/modules/niri-session/files/swayidle)では、5分で画面ロック、10分で消灯する。スリープ前にもロックする。壁紙は [wallpaper.svg](../../environments/desktop/modules/niri-session/files/wallpaper.svg) を編集し、画像の指定や壁紙の無効化は `config.kdl` の swaybg 起動行で行う。
