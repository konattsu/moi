# desktop-shell の開発と検証

リポジトリのルートで実行する。

```sh
devcontainer exec --workspace-folder "$PWD" python3 -B -m unittest discover -s environments/desktop/modules/desktop-shell/tests -v
devcontainer exec --workspace-folder "$PWD" dbus-run-session -- /usr/bin/python3 -B environments/desktop/modules/desktop-shell/tests/smoke_gui.py
```

単体テストは検索候補、通知バッジ、配色の生成、端末履歴などを確認する。GUI テストは一時 XDG ディレクトリと headless Sway 上で、Waybar、検索、ショートカット一覧、確認画面、通知 D-Bus を検証する。niri からの IPC 応答にはテストデータを使う。`MOI_DESKTOP_PREVIEW_DIR` で確認用画像の出力先を指定できる。

niri を導入した Arch 環境では、配布する KDL を次のコマンドで検証できる。

```sh
niri validate -c environments/desktop/modules/desktop-shell/files/config/niri.kdl
```

実行中のセッションを調べるには、対象セッション内で `niri msg workspaces` や `niri msg windows` を実行する。別セッションから調べる場合は対象の `NIRI_SOCKET` を指定する。
