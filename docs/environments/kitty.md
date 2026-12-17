# Kitty

[デスクトップの導入](desktop.md) · [セッション内のキー割り当て](desktop-shell/usage.md#キー割り当て)

`kitty` を適用すると、端末本体、UDEV Gothic、スクロールバック閲覧用の Neovim が入る。フォントやキー割り当ては [kitty.conf](../../environments/desktop/modules/kitty/files/kitty.conf)、配色は [colors.conf](../../environments/desktop/modules/kitty/files/colors.conf) で管理する。

## スクロールバック

端末の履歴を Neovim で閲覧、検索、コピーできる。

| 操作 | キー |
| --- | --- |
| 履歴を開く | Ctrl+Shift+H |
| 行移動／半画面スクロール | h/j/k/l、Ctrl+U / D |
| 先頭／末尾へ移動 | gg / G |
| 検索／次・前の一致 | /文字列、n / N |
| 文字・行を選択してコピー／現在行をコピー | v / V で選んで y、または yy |
| 選択を解除／通常モードで履歴を閉じる | Esc |
| 端末へ貼り付け | 履歴を閉じて Ctrl+Shift+P |
