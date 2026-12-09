# desktop-shell の開発と検証

パスとコマンドは repository ルートを基準とする。開発依存のコマンドは host の devcontainer CLI 経由で実行する。

## 構成と検証

構成表のパスは `environments/desktop/modules/desktop-shell/` を基準とする。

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
devcontainer exec --workspace-folder "$PWD" lua environments/desktop/modules/desktop-shell/tests/test_ring.lua
devcontainer exec --workspace-folder "$PWD" lua environments/desktop/modules/desktop-shell/tests/test_workspaces.lua
devcontainer exec --workspace-folder "$PWD" dbus-run-session -- /usr/bin/python3 -B environments/desktop/modules/desktop-shell/tests/smoke_gui.py
```

GUI テストは一時 XDG 設定と headless Sway を使い、入力・検索・一覧・通知・バーを検証する。`MOI_DESKTOP_PREVIEW_DIR` で確認用画像を保存できる。

Hyprlandの検証には別のArch devcontainerを使う。

```sh
devcontainer up --workspace-folder "$PWD" --config .devcontainer/hyprland-test/devcontainer.json --id-label env=test-moi-codex-ring
devcontainer exec --workspace-folder "$PWD" --config .devcontainer/hyprland-test/devcontainer.json --id-label env=test-moi-codex-ring python3 -B environments/desktop/modules/desktop-shell/tests/verify_hyprland.py
devcontainer exec --workspace-folder "$PWD" --config .devcontainer/hyprland-test/devcontainer.json --id-label env=test-moi-codex-ring dbus-run-session -- python3 -B environments/desktop/modules/desktop-shell/tests/smoke_hyprland.py
```

`verify_hyprland.py` は配布設定と新規起動処理が生成するルールを解析する。
`smoke_hyprland.py` は最大化状態を保存した隔離 kitty キャッシュを使い、初回表示後も所定サイズが維持されること、開閉・切り出し後の再起動を検証する。
隔離 DBus セッションには UWSM の user manager がないため、実描画テストではサービス起動部分だけを置き換える。実描画には DRM render node が必要。GPU なしでは SKIP する。

Hyprland の描画・入力は GPU 付き隔離環境または実機、物理キー配列・日本語変換・ジェスチャー・スリープ復帰は実機で確認する。

## 確認する挙動

- 関心の挿入・並べ替え後も、復帰先とウィンドウの幅が保たれること。
- 輪の境界で C・D から D・A へ進み、戻っても表示範囲を保てること。半幅と全幅の混在、一枚だけの輪、移送・閉鎖、scratchpad の呼び出しと復帰も確認する。
- 確認ダイアログの Y/N/Esc/Enter・Tab 操作と、確認対象の保持。小さい画面でも中央に収まること。
- 固定バーの表示・非表示にタイル領域が追従すること。フロート・全画面窓は対象外。
- kitty のスクロールバックを実際の Neovim で読み込み・検索・コピーでき、編集不可であること。Wayland のクリップボード保持と kitty overlay は実機で確認する。

状態遷移テスト、隔離環境の実描画、実機での動作確認は区別して記録する。

## SSHからの調査

SSH からは対象 instance を指定して調査する。GUI は systemd ユーザー環境で動くため、SSH の環境変数で上書きしない。

読み取り用の例:

```sh
hyprctl instances -j
hyprctl -i 0 configerrors
journalctl --user -u moi-desktop.service -b
```

複数のセッションがある場合、`0` は調査対象のinstanceへ合わせる。SSH環境をuser managerへ一括importしたり、調査目的で実機のコンポジターを再起動したりしない。
