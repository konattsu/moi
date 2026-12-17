# desktop environment

Arch Linux 用

[日常の操作](desktop-shell/usage.md) · [設定と適用](desktop-shell/configuration.md) · [設計](desktop-shell/design.md)

## 導入とログイン

リポジトリのルートで実行する。`desktop-shell` は検索・通知・Waybar と、その設定に必要なモジュールを導入する。`niri-greeter` はログイン一覧に **Niri (UWSM)** を登録する。

```sh
moi -e desktop --source "file://$PWD" plan desktop-shell niri-greeter zen
moi -e desktop --source "file://$PWD" apply desktop-shell niri-greeter zen
```

greetd と tuigreet のログイン設定は `/etc/greetd/config.toml` で管理する。tuigreet のセッション一覧で **Niri (UWSM)** を選ぶ。TTY からの起動やセッション基盤だけを導入する場合は [niri セッション](niri-session.md)を参照。

PDF ビューアーの Zathura は、リポジトリのルートで `moi -e desktop --source "file://$PWD" apply zathura` を実行して導入する。PDF の既定アプリとして Zathura のサンドボックス版が登録される。端末から開く場合は `zathura-sandbox ファイル.pdf` を使う。

## コンポーネント

| モジュール | 役割 |
| --- | --- |
| [niri-session](niri-session.md) | niri、UWSM、Portal、壁紙、ロックと消灯 |
| [desktop-shell](desktop-shell/design.md) | 検索、Overview 補助、通知、Waybar |
| [kitty](kitty.md) | 端末とスクロールバック |
| [fcitx5](fcitx5.md) | Fcitx5・Mozc による日本語入力 |
| [gtk-appearance](gtk-appearance.md) | GTK 3/4 の配色とフォント |
| [keyd](../../environments/desktop/modules/keyd/files/default.conf) | キーの置き換えと Super 単押し |

UDEV Gothic と Zen の配置先、導入する版、更新方法は [配布物一覧](common.md#配布物と更新)を参照。
