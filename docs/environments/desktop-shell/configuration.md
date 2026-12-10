# desktop-shell の設定

[導入とログイン](../desktop.md#導入とログイン) · [日常の操作](usage.md)

設定元は [desktop-shell の files/](../../../environments/desktop/modules/desktop-shell/files/) にある。

| 設定元 | 設定内容 |
| --- | --- |
| `config/niri.kdl` | キー割り当て、列幅、Overview、出力と入力。内蔵画面 `eDP-1` の倍率は 200% |
| `config/shortcuts.json` | desktop-shell のショートカット一覧。キー割り当てを変えたときは合わせて更新する |
| `config/settings.json` | 検索 URL、バーと通知の表示時間、バーの初期表示、壁紙、GTK UI のアニメーション、Fcitx5 プロファイルのキーボード配列 |
| `config/waybar.json`、`theme/templates/waybar.css` | Waybar の項目と配色 |
| `config/theme.json` | desktop-shell UI、kitty、GTK、壁紙、アイコンの基本色6色。形式は `#RRGGBB` |
| `config/swayidle`、`config/niri-portals.conf` | ロック・消灯の条件、Portal の振り分け |
| `config/kitty.conf`、`config/kitty-scrollback.lua` | kitty とスクロールバック閲覧の設定 |
| `config/fcitx-*`、`config/mozc.conf` | 日本語入力のプロファイル・候補表示・変換設定 |

Super 単押しや変換キーの置き換えは [keyd の設定](../../../environments/desktop/modules/keyd/files/default.conf)で管理する。

リポジトリのルートから適用する。適用後にログインし直すと desktop-shell が更新されたコードと生成物を読み込む。

```sh
moi -e desktop --source "file://$PWD" plan desktop-shell
moi -e desktop --source "file://$PWD" apply desktop-shell
```
