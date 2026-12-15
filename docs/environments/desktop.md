# desktop environment

Arch Linux 用。host の共有 module に、niri セッションを構成する `desktop-shell`、ログイン項目を登録する `niri-greeter`、keyd、Zen、Zathura、UDEV Gothic を加える。

[日常の操作](desktop-shell/usage.md) · [設定と適用](desktop-shell/configuration.md) · [設計](desktop-shell/design.md)

## 導入とログイン

リポジトリのルートで実行する。`niri-greeter` は依存する `desktop-shell` も適用する。

```sh
moi -e desktop --source "file://$PWD" plan niri-greeter zen
moi -e desktop --source "file://$PWD" apply niri-greeter zen
```

greetd と tuigreet のログイン設定は `/etc/greetd/config.toml` で管理する。tuigreet のセッション一覧で **Niri (UWSM)** を選ぶ。TTY から起動する場合は、`desktop-shell` を適用して同じユーザーでログインし、`~/.local/bin/moi-niri-session` を実行する。

PDF ビューアーの Zathura は、リポジトリのルートで `moi -e desktop --source "file://$PWD" apply zathura` を実行して導入する。PDF の既定アプリとして Zathura のサンドボックス版が登録される。端末から開く場合は `zathura-sandbox ファイル.pdf` を使う。

## 周辺コンポーネント

| 構成 | 役割 |
| --- | --- |
| niri / xwayland-satellite | 横スクロール配置と Overview、X11 アプリの互換性 |
| UWSM | Wayland セッションと systemd ユーザーサービスの管理 |
| PipeWire / WirePlumber | 音声と画面共有のメディア処理 |
| GNOME / GTK の XDG Desktop Portal | 画面共有とファイル選択 |
| swayidle / swaylock | 5分で画面ロック、10分で消灯。スリープ前にもロックする |
| keyd / Fcitx5・Mozc | キーの置き換えと日本語入力 |

UDEV Gothic と Zen の配置先、導入する版、更新方法は [配布物一覧](common.md#配布物と更新)を参照。
