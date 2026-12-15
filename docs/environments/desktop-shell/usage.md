# desktop-shell の操作

[設定と適用](configuration.md) · [設計](design.md)

## キー割り当て

| 操作 | 既定のキー |
| --- | --- |
| Super として使う | Windows キー、無変換 |
| Global Search を開閉 | Super 単押しを離す |
| クリップボード履歴／現在の workspace のウィンドウ／アプリ／Web を検索 | Super+P / F / A / W |
| Overview／ショートカット一覧を開閉 | Super+O / Super+/ または Super+Shift+/ |
| バーの表示／非表示 | Super+Space |
| タッチパッドの有効／無効 | Super+B |
| kitty／Thunar を起動 | Super+G / E |
| scratchpad 端末を表示／収納 | Super+U |
| 左右の列へ移動 | Super+H / L |
| 下／上／直前の workspace へ移動 | Super+J / K / Z |
| workspace を下／上に並べ替え | Super+Alt+J / K |
| 列を左／右に並べ替え | Super+Shift+H / L |
| 列を下／上／末尾の空き workspace へ移動 | Super+Shift+J / K / N |
| 列幅を前／次のプリセットに変更 | Super+Ctrl+H / L |
| 列幅を半幅／全幅／空き幅に変更 | Super+Ctrl+J / K / T |
| フロート切替／全画面／ウィンドウを閉じる | Super+Y / M / C |
| ロック／現在のモニターのスクリーンショット | Super+R / S |
| セッション終了 | Super+Shift+Esc または Super+Shift+E |
| 日本語入力を切り替える | Caps Lock |
| Esc を送る | 変換+Ctrl+[ |

## ウィンドウと Overview

左右のフォーカスは列の端で折り返す。列幅のプリセットは 1/4、2/4、3/4、全幅。空き幅に広げる操作は、ほかの完全に見えている列を残して選択中の列を広げる。空の動的 workspace は離れると消える。

Overview ではプレビューをクリックしてウィンドウを選び、ドラッグして配置を変えられる。workspace の削除を確定すると、表示中の scratchpad を収納し、その workspace の通常のウィンドウに終了を要求する。

| Overview 内の操作 | キー |
| --- | --- |
| 選択を移動 | H/J/K/L または矢印 |
| 直前の workspace に戻る | Z |
| workspace を下／上に並べ替え | Alt+J / K |
| 列を左／右に並べ替え | Shift+H / L |
| 列を下／上／末尾の空き workspace に送る | Shift+J / K / N |
| 列幅を前／次のプリセットに変更 | Ctrl+H / L |
| 列幅を半幅／全幅／空き幅に変更 | Ctrl+J / K / T |
| 選択したウィンドウに移る | Enter |
| Overview を閉じる | O、Super 単押し、Esc、Ctrl+[ |
| 選択したウィンドウを閉じる | C |
| 選択中の workspace のウィンドウを検索 | F |
| workspace の削除を確認する | D |

## Scratchpad

専用の kitty を作業中の workspace に呼び出す。同じ操作で収納すると、内容を保持したまま別の workspace から呼び戻せる。ウィンドウ検索の候補には出ない。

収納先は Overview で末尾の空き workspace の手前にある。キー移動では収納先を飛ばし、バーには表示しない。末尾の空きに最初の窓を置くと、収納先がその下に移り、作業 workspace の番号が詰まる。

## 検索

Global Search はウィンドウ、アプリ、クリップボード履歴、Web をまとめて検索する。専用モードでは対象だけを表示し、ウィンドウ・アプリ・クリップボードは空欄でも一覧を出す。

| 検索窓での操作 | 入力 |
| --- | --- |
| クリップボード検索に切り替える | `p` + 半角 Space |
| 現在の workspace のウィンドウ検索に切り替える | `f` + 半角 Space |
| アプリ検索に切り替える | `a` + 半角 Space |
| Web 検索に切り替える | `w` + 半角 Space |
| Overview を開く | `o` + 半角 Space |
| ウィンドウ検索の範囲を現在の workspace と全体で切り替える | Ctrl+Tab |
| 専用モードから Global Search に戻る | 入力欄が空のときに Backspace |
| 候補を移動／確定 | 矢印／Enter |
| 検索窓を閉じる | Super 単押し、Esc、Ctrl+[ |

クリップボード履歴の確定は内容をクリップボードに戻す。Web 検索の確定はブラウザーで結果を開く。モード指定と同じ文字列を Global Search で検索する場合は、先頭にスペースを置く。

## バーと通知

左に workspace 番号、中央に日時、右にトレイと状態表示が並ぶ。状態表示から Wi-Fi・Bluetooth・音量・明るさ・通知履歴・電源操作を開ける。通知履歴を開くと未読件数がリセットされる。ひらがな入力中はトレイに「あ」が出る。

## 端末の履歴

kitty のスクロールバックは Neovim で閲覧、検索、コピーできる。

| 操作 | キー |
| --- | --- |
| 履歴を開く | Ctrl+Shift+H |
| 行移動／半画面スクロール | h/j/k/l、Ctrl+U / D |
| 先頭／末尾へ移動 | gg / G |
| 検索／次・前の一致 | /文字列、n / N |
| 文字・行を選択してコピー／現在行をコピー | v / V で選んで y、または yy |
| 選択を解除／通常モードで履歴を閉じる | Esc |
| 端末へ貼り付け | 履歴を閉じて Ctrl+Shift+P |
