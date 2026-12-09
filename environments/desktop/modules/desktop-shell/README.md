# desktop-shell

Arch / HyprlandのGUI設定。UIは英語、ドキュメントは日本語とする。検索とウィンドウ一覧は入力欄と内容だけを表示し、見出し・キー操作の説明・常時表示の補足文は置かない。

## 設定を変更する場所

| ファイル | 内容 |
| --- | --- |
| [files/config/settings.json](files/config/settings.json) | バーの初期固定表示、日本語キー配列、scratchpadの幅・高さ・位置・透過、壁紙、表示時間 |
| [files/config/theme.json](files/config/theme.json) | 背景・文字・アクセント・警告・成功・エラーの6色 |
| [files/config/waybar.json](files/config/waybar.json) | バーの項目とクリック操作 |
| [files/config/hyprland.lua](files/config/hyprland.lua) | キー操作とウィンドウ配置 |

枠・選択背景・補助文字色は6色から導出する。言語ごとに色を手で揃える必要はない。`generated/` は生成物なので編集しない。設定を再現するため、変更はこのrepoの上記ファイルへ入れる。

`keyboard_layout` の初期値は **`jp`**。Fcitx5のキーボードも同じ値から生成する。Caps Lockは半角英数／Mozcの日本語入力を切り替える専用キーとして使う。

`touchpad` は実機の `ven_04f3:00-04f3:3330-touchpad` を対象に移動感度を `0.15`（標準0）とし、タッチパッドのスクロール倍率を `0.8`（標準1）にする。別の端末では `hyprctl devices` の名前に合わせて `touchpad.name` を変更する。マウスの移動感度は変更しない。

`Super+B`（または `XF86TouchpadToggle`）で設定されたタッチパッドだけを有効／無効に切り替え、結果を通知する。無効でも同じキーで戻せる。状態はセッション内で保持し、Hyprlandの設定再読込・ログイン時は有効に戻る。デバイス設定は[Hyprlandの `hl.device()`](https://wiki.hypr.land/configuring/core/devices/)を使う。

## OSの配色と日本語フォント

GTK 3/4のdark設定に加え、GSettingsの`org.gnome.desktop.interface color-scheme`を`prefer-dark`にする。Hyprland用Portal設定ではSettingsをGTKへ委譲し、ブラウザなどにもOSの配色設定を伝える。Portalの選択変更は次のログインから反映する。

変換候補はFcitx Classic UIが描画する。[Fcitxの標準設定](https://github.com/fcitx/fcitx5/blob/master/src/ui/classic/classicui.h)は`Theme=default`、`UseDarkTheme=False`なので、OSがdarkでも候補はlightのままになる。`config/fcitx-classicui.conf`を配置し、通常・darkの両方に組み込みの`default-dark`を指定する。

`config/64-moi-japanese.conf`で、sans-serif / serifの漢字フォールバックをNoto Sans / Serif CJK JP、monospaceをUDEV Gothic 35NFにする。ページに日本語の言語指定がない場合も日本語字形を優先する。明示的に別のフォントを配信・指定するサイトの表示はそのサイトに従う。

読み取り調査では、既存環境の`fc-match 'sans-serif:lang=ja'`がNoto Sans CJK KRを選んでいた。一時XDG設定にこのfontconfigファイルを配置した検証では、`sans-serif:lang=ja:charset=6f22`と、言語指定なしの`serif:charset=6f22`などがCJK JPを選ぶことを確認した。OSの表示言語は変更しない。

## 操作

| キー | 動作 |
| --- | --- |
| Super単独を離す | 検索を開閉。固定バーは維持。一時表示中のバーだけなら閉じる |
| Super+Space | バーの固定表示／非表示。現在のアプリのフォーカスを維持。パネル表示中は先にパネルを閉じる |
| Super+B | タッチパッドの有効／無効を切り替え、状態を通知 |
| Super+/ | Superを使うショートカット一覧を開閉 |
| Super+O | workspace一覧を開閉 |
| Super+Shift+O | ウィンドウのプレビュー一覧を開閉 |
| Super+Z / Super+Shift+Z | workspaceの訪問履歴を戻る／進む（undo／redo） |
| Super+P | クリップボード履歴 |
| Super+S | 全画面を `~/Pictures/Screenshots/` に日時付きPNGで保存し、通知する |
| Super+U | scratchpadを表示／非表示。空なら新規起動 |
| Super+Shift+U | scratchpadを現在のワークスペースへタイル化 |
| Super+Ctrl+U | フォーカス中のkittyをscratchpadへ取り込む |
| Super+G | 通常のkittyをタイルで起動 |
| Super+E | Thunarを起動 |
| Super+H/J/K/L | フォーカスを左／下／上／右へ移動 |
| Super+Shift+H/J/K/L | ウィンドウを移動 |
| Super+Alt+H/J/K/L | 隣のウィンドウと場所を交換 |
| Super+Ctrl+H/J/K/L | サイズ変更。押し続けて連続変更 |
| Super+T | 現在の分割を左右／上下に切り替え |
| Super+Shift+T | 現在の分割の2領域を交換 |
| Super+Ctrl+T | 現在の分割比率を50:50へ戻す |
| Super+Y | 全画面・最大化を解除してフロート／タイル切り替え |
| Super+C / M / R | 閉じる／全画面切り替え／ロック |
| 三本指の左／右スワイプ | Zen のページ履歴を戻る／進む（Alt+Left / Alt+Right） |
| Super+1〜0 | ワークスペース1〜10へ移動 |
| Super+Shift+1〜0 | ウィンドウをワークスペース1〜10へ移動 |
| Super+Ctrl+Shift+1〜0 | ウィンドウだけをワークスペース1〜10へ送り、現在地に残る |
| Esc / Ctrl+[ | 開いている検索・一覧・詳細を閉じる |

ショートカット一覧は開くたびに `hyprctl -j binds` から実際の設定を取得する。キー名・操作名で絞り込み、上下キー・PageUp／PageDownでスクロールできる。`hypr/local.lua` の追加設定も対象になる。説明は[キーバインドの `description`](https://wiki.hypr.land/configuring/core/binds/flags/)から取得し、説明がない追加設定はdispatcherと引数を表示する。

## まず試す操作

Zen（class が `zen` / `zen-browser`）に対する`Super+C`は、画面の縦横中央に`Zen Browser`と`Close this window?`の確認を表示する。PDF・ポップアップも区別せず対象とする。既存のブラウザアイコンを添え、Cancelと淡い警告色のClose windowを横に並べる。`Y`またはClose windowで対象の窓を閉じ、`N`・Esc・Cancel・外側のクリックでキャンセルする。初期選択はCancelなのでEnterだけでは閉じない。TabでClose windowを選んだ後のEnterは閉じる。確認のためにバーを一時表示しない。確認中にフォーカスが変わっても最初の窓だけを対象とし、その窓が消えた場合は何もしない。他のアプリは従来どおり即座に閉じる。Zen自身の終了メニューや終了ショートカットはこの確認の対象外。

三本指の左右スワイプはZenがアクティブな場合だけ、左で戻る、右で進むキーを1回送る。編集のundo/redoやworkspace移動は行わない。追加のジェスチャーデーモンは使わず、Hyprlandの`hl.gesture`と`hl.dsp.send_shortcut`で処理する。

devcontainerでは確認画面への実キー入力（Y/N/Esc/Enter、Tab/Shift+Tab、右矢印）と対象の保持を検証する。1600×1000と375×768のheadless画面で縦横中央の配置と収まりを確認する。ジェスチャーの左右・Zen限定の分岐はLuaテストで確認するが、物理タッチパッドの判定とZenのページ履歴遷移は実機での確認が必要。

ブラウザ（Zen）は起動時に **workspace 1** へ配置する。terminalには用途や移動先を固定しない。既存のブラウザ窓の移動は手動で行い、設定変更時に強制移動しない。

1. `Super+O`でworkspace一覧を開く。1〜10は空でも表示し、それ以外の使用中のworkspaceも表示する。各カードに現在地・窓の配置・タイトルを表示する。プレビュー取得不可の窓はアイコンで示す。
2. 矢印、または`Ctrl+H/J/K/L`でカードを選び、`Enter`で移動する。入力欄ではworkspace名・アプリ名・窓のタイトルで絞り込める。
3. 通常の窓を別workspaceに分けたい場合は、その窓から一覧を開き、移動先を選んで`Shift+Enter`。元の窓を移し、自分も追従する。`Ctrl+Enter`なら窓だけ送り、現在地に残る。scratchpadのタイル化には従来どおり`Super+Shift+U`を使う。
4. 作業先を思い出す代わりに`Super+Z`で戻り、`Super+Shift+Z`で進む。例: `2 → 1 → 4`なら、戻ると`1 → 2`、進むと`1 → 4`。戻った先で別のworkspaceへ移動するとredo先を破棄する。
5. 配置が意図と違えば`Super+T`で分割方向を変え、`Super+Alt+H/J/K/L`で隣と交換する。サイズを崩したら`Super+Ctrl+T`でその分割を等分する。

履歴は番号キー・一覧・ウィンドウ検索・バーなどによる移動をまとめて最大100件記録する。同じworkspace内のフォーカス変更とscratchpadの開閉は記録しない。undo／redoの対象はworkspace移動だけで、窓の移動・終了・配置変更は取り消さない。履歴はHyprlandのメモリ内に保持し、設定再読込・セッション終了で消える。

現在のレイアウトは`dwindle`。`Super+Shift+H/J/K/L`は配置を組み替える移動、`Super+Alt+H/J/K/L`は隣との交換。`Super+Shift+T`は窓1枚でなく分割の片側全体を交換する。マウス用の操作追加は保留する。

## 検索

検索は完全な空欄・空白だけなら候補を表示しない。**prefixだけを入力した場合は、その種類の候補を表示する。**

| 入力 | 候補 |
| --- | --- |
| 通常の文字列 | アプリ・ウィンドウ・履歴・Web検索 |
| `@` / `@ 文字列` | アプリ一覧／絞り込み |
| `%` / `% 文字列` | ウィンドウ一覧／絞り込み |
| `$` / `$ 文字列` | 履歴一覧／絞り込み |
| `&` / `& 文字列` | 検索先を開く／Web検索 |

上下キーで候補を選び、Enterで実行する。履歴の選択はクリップボードへ戻すだけで、自動貼り付けはしない。検索文字列をシェルコマンドとして実行しない。各種類25件まで表示する。

## バーと表示

時計は `11/26 14:30` のように月日と時刻を表示する。検索の外枠は `#EB4682` とし、一覧・詳細画面の外枠には適用しない。

Mozcのひらがなアイコンは `assets/input/fcitx_mozc_hiragana.svg` の単色「あ」にする。描画に使うNoto Sans CJK JPは既存の`noto-fonts-cjk`で導入する。生成時に文字色へ着色し、apply時にユーザーのhicolorアイコンへ配置してキャッシュを更新する。Fcitxの名前空間付き／なしのアイコン名を両方配置し、標準の入力切り替え・トレイメニューは維持する。英数やカタカナの状態アイコンはFcitxが切り替える。

バーは初期状態で固定表示し、上端に表示領域を確保する。workspace 1〜5は空でも固定表示し、それ以外は使用中に表示する。起動時に隠すなら`settings.json`の`bar_pinned`を`false`にする。`Super+Space`による変更はUI再起動まで有効。固定表示中は検索や一覧を閉じてもバーを残す。

Waybarの標準モジュールに、同梱したGoogle Material IconsのSVGを背景として描画する。`BAT`、`VOL`、`BRT`、`N`などの略称は付けない。バッテリー・音量・明るさはアイコンと数値、通知はベルと未確認件数を表示する。充電・低電池・ミュート・切断・Bluetooth無効には別のSVGを使う。

通知の未確認件数は、ポップアップが時間切れで消えても残る。通知一覧を開くか通知を明示的に閉じると既読扱いになる。置換通知で件数を重複加算しない。履歴はプロセス内に最大50件保持し、ディスクへ履歴本文は保存しない。

バーは下の2角だけを丸める。検索・一覧・通知・詳細などのフローティング表示は4角を丸める。通常のタイル枠は角丸にしない。影・ぼかし・グラデーションは使わない。

音量／明るさの変更時にはバーだけを2秒表示する。Super+Spaceで明示的に表示したバーはこのタイマーで閉じない。クリックすると対応する詳細や設定アプリを開く。汎用の操作パネルは設けない。

明るさはキーボード・詳細スライダー・バーのスクロールをすべて同じ処理へ集約し、5%を下限にする。`brightnessctl --class=backlight`でキーボードLEDを除外し、デバイスの最大値から切り上げた5%の生値を`--min-value`へ渡す。減光キーの長押しでも下限を維持する。音量は0%へ下げられる。

バーの重なりは、調査したホストの旧設定に`exclusive: false`が残っていたことが原因だった。repoの`exclusive: true`を適用するとタイル領域を確保する。headless Sway上で、既存の窓を開いたまま表示／非表示を繰り返し、窓の上端が追従することを検証する。フロート窓・全画面窓の配置は対象外。

SVGの原本とライセンスは [files/assets/material](files/assets/material) に同梱する。[UPSTREAM.md](files/assets/material/UPSTREAM.md) に固定した取得元を記載した。描画用コピーのみテーマ生成時に着色する。

## scratchpadの修正

初期値は表示可能な論理領域の80% × 80%、上端から24px、透過率は不透明度88%。表示後にサイズと位置を適用する。タイル化すると専用枠を空け、次回呼び出しで新しいterminalを作る。

実機の読み取り調査では、2560×1600・倍率2の画面でscratchpadが `fullscreen=1`、`fullscreenClient=1` になっていた。Hyprlandの値1は最大化で、これもリサイズを拒否するfullscreen状態に含まれる。解除しないままフロート化・リサイズしていたことが `Window is fullscreen` の原因だった。

現在は表示・取り込み・タイル化・通常terminalのフォーカス処理の前に、内部とクライアント双方を0へ戻す。新規kittyには `--start-as normal` を指定し、scratchpadの起動ルールでも最大化要求を抑止する。報告された状態から **1024×640、位置128,24** に戻る回帰テストを用意した。

取り込みでは旧scratchpadに終了要求を出す。終了しなければ処理を中止する。カーソル色は白を維持する。通常のkittyのコピー・貼り付け・URL／パスのヒント操作は残す。

## kittyとスクロールバック

kitty設定はdesktopだけで配置する。フォントは`udev-gothic` moduleで導入する`UDEV Gothic 35NF`、サイズは12。太字・斜体は同梱の各書体を自動選択する。履歴は20,000行を保持する。

Ctrl+Shift+Hで画面とスクロールバックをNeovimの専用overlayに開く。通常のNeovim設定・プラグインを読み込まず、最新行から閲覧する。`nvim` moduleを依存に含め、moiで導入した`~/.local/bin/nvim`を使う。コピーには既存の`wl-clipboard`を使う。

| 操作 | 動作 |
| --- | --- |
| h/j/k/l、Ctrl+U / Ctrl+D | 移動・半画面スクロール |
| gg / G | 履歴の先頭／末尾 |
| /文字列、n / N | 検索・次／前の一致 |
| v / V、移動してy | 文字／行を選択してクリップボードへコピー |
| yy | 現在行をクリップボードへコピー |
| Esc | 選択中なら選択解除、通常モードなら閉じる |
| 元の端末でCtrl+Shift+P | クリップボードを貼り付け |

閲覧バッファは編集不可。コピー後も画面に残るので、Escで閉じてから貼り付ける。通常モードのqでも閉じられるが、keydでqをltuへ割り当てている場合は変換+qを使う。

[kitty標準のlaunch機能](https://sw.kovidgoyal.net/kitty/launch/)で履歴をプレーンテキストとして渡す。元の出力色・画像は引き継がず、文字の閲覧・検索・コピーに使う。kitty-scrollback.nvimやremote controlの有効化は不要。

devcontainerのテストでは実際のNeovimで標準入力の読み込み・移動・検索・編集不可を確認し、クリップボードは代替のコピー先で文字列を検証する。実機Waylandでのクリップボード保持・貼り付けと、kitty内でoverlayを開く操作はapply後に確認する。

## 適用

この変更の作成・検証では、ホストへのapplyは行っていない。

```sh
moi -e desktop --source "file://$PWD" plan desktop-shell
moi -e desktop --source "file://$PWD" apply desktop-shell
```

Hyprland・Portal・キーリピートは再ログインして確認する。

既存のWaybar、swaync/dunst、Fcitx5、hypridle、壁紙の重複起動を外す。`udev-gothic` と `nvim` も依存として対象になる。設定は `~/.config` と `~/.zshrc` の専用blockへ配置する。フォントは既存moduleの配置先を使う。

適用時はユーザーサービスの定義を再読込し、**すでに実行中の `moi-desktop.service` だけを再起動**する。停止中なら起動しない。作業用terminalとアプリはUWSMの別unitなので、UIの再起動で終了させない。Hyprlandの設定変更も含むため、初回導入では新しいセッションで確認する。

旧版の `moi:desktop:vi` blockは通常のシェル編集へ置換するために同じmarkerを残している。過去のNeovim設定そのものは変更しない。greetdの `/etc` 設定は自動変更せず、tuigreetの配色引数だけを生成する。独自テーマを持つQt／ブラウザの内部配色まではGTK CSSで統一しない。

## SSHからの調査

SSH側で `HYPRLAND_INSTANCE_SIGNATURE` が未設定でも、GUIが停止しているとは限らない。実行中のUIはsystemdユーザー環境を使い、SSHクライアントの環境で上書きしない。

読み取り用の例:

```sh
hyprctl instances -j
hyprctl -i 0 configerrors
journalctl --user -u moi-desktop.service -b
```

複数のセッションがある場合、`0` は調査対象のinstanceへ合わせる。SSH環境をuser managerへ一括importしたり、調査目的で実機のコンポジターを再起動したりしない。

## 構成と検証

| 場所 | 責務 |
| --- | --- |
| `files/config/` | 編集する設定 |
| `files/ui/` | 起動管理・検索・一覧・通知・操作を分割したUI |
| `files/backend.py` | IPC、検索データ、scratchpadの状態遷移 |
| `files/render_theme.py` | 6色からCSS・Lua・SVG・Waybar設定を生成 |
| `files/theme/templates/` | 配色を含まない各形式のテンプレート |
| `files/assets/material/` | SVG原本とライセンス |
| `tests/` | 状態遷移・入力・実描画の検証 |

```sh
devcontainer exec --workspace-folder "$PWD" python3 -B -m unittest discover -s environments/desktop/modules/desktop-shell/tests -v
devcontainer exec --workspace-folder "$PWD" lua environments/desktop/modules/desktop-shell/tests/test_hyprland.lua
devcontainer exec --workspace-folder "$PWD" dbus-run-session -- /usr/bin/python3 -B environments/desktop/modules/desktop-shell/tests/smoke_gui.py
```

GUIテストは一時XDGディレクトリと独立したheadless Swayを使う。入力・prefix候補・一覧・通知・SVG表示を確認し、Waybarはプロセスの生存だけでなく画面の画素も検査する。`MOI_DESKTOP_PREVIEW_DIR` を指定すると確認用画像を保存できる。画像内のアプリ情報はfixtureであり、ホスト画面ではない。

実機のscratchpad復旧、Hyprlandによるウィンドウ画像取得、物理キー配列、日本語変換、スリープ復帰は適用後の確認が必要。開発コンテナのHyprland候補は実機より古いため、互換性のないコンポジターで実機検証済みとは扱わない。
