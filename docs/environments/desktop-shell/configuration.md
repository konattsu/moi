# desktop-shell の設定

[導入とログイン](../desktop.md#導入とログイン) · [日常の操作](usage.md)

設定元は [desktop-shell の files/](../../../environments/desktop/modules/desktop-shell/files/) にある。

| 設定元 | 設定内容 |
| --- | --- |
| `config/niri.kdl` | シェルの起動、操作用のキー割り当て、scratchpad の窓ルール |
| `config/shortcuts.json` | desktop-shell のショートカット一覧。キー割り当てを変えたときは合わせて更新する |
| `config/settings.json` | 検索 URL、バーと通知の表示時間、バーの初期表示、シェル UI のアニメーション |
| `config/waybar.json`、`theme/templates/waybar.css` | Waybar の項目と配色 |
| `config/theme.json` | シェルと Waybar、アイコンの基本色6色。形式は `#RRGGBB` |

出力・配置・ロック・壁紙は [niri セッション](../niri-session.md#設定)、Super 単押しや変換キーの置き換えは [keyd の設定](../../../environments/desktop/modules/keyd/files/default.conf)で管理する。端末、日本語入力、GTK アプリの外観には [個別の設定](../desktop.md#コンポーネント)がある。

リポジトリのルートから適用する。適用後にログインし直すと desktop-shell が更新されたコードと生成物を読み込む。

```sh
moi -e desktop --source "file://$PWD" plan desktop-shell
moi -e desktop --source "file://$PWD" apply desktop-shell
```
