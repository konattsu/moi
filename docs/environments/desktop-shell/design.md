# desktop-shell の設計

[構成とログイン](../desktop.md) · [操作](usage.md) · [設定](configuration.md) · [開発と検証](development.md)

## desktop-shell の起動

niri は [セッションの起動時](../niri-session.md#起動)に、シェルの KDL にある `spawn-at-startup` から `~/.config/moi-desktop/desktop.py start` を実行する。desktop-shell は niri から `WAYLAND_DISPLAY` と `NIRI_SOCKET` を引き継ぐ。Fcitx5 は XDG Autostart で並行して起動する。 [シェルの起動設定](../../../environments/desktop/modules/desktop-shell/files/config/niri.kdl)

desktop-shell は設定と CSS を読み、検索・通知用の GTK レイヤーを用意する。次に Waybar とクリップボード監視（`wl-paste --watch cliphist store`）をこの順で起動する。通知サービスの D-Bus 名の取得を要求し、`NIRI_SOCKET` で Overview のイベント購読を始める。 [desktop-shell の初期化](../../../environments/desktop/modules/desktop-shell/files/ui/app.py#L46-L82)

desktop-shell はセッション中に常駐し、GTK の layer shell で検索・ショートカット・確認・通知を表示する。起動後の `desktop.py` への操作コマンドは、`Gtk.Application` が D-Bus 経由で常駐プロセスへ転送する。Waybar はシステムの各サービスの状態を参照し、通知の未読件数はユーザーの runtime ディレクトリから読む。検索で選んだアプリは UWSM の独立したユニットで起動する。

## 配置と Overview

ウィンドウの配置・描画と Overview のプレビュー、マウス操作は niri が処理する。desktop-shell は Overview の開閉を IPC で購読し、操作可能な間だけ透過レイヤーでキー入力を受け取る。ウィンドウ検索と Overview の切替は先に開いていた画面を閉じてからフォーカスを移す。

列幅の段階切替はフォーカス中のウィンドウの実幅を使い、次または前のプリセットを niri に指定する。タッチパッドの有効状態とフォーカス枠の表示は niri の include ファイルに反映する。workspace の削除は確認時に選択されていた ID を保持する。確定後に scratchpad を収納し、通常の窓が閉じて workspace が空になってから、隣の通常 workspace に移る。

scratchpad は専用のアプリ ID で kitty を識別し、名前付き workspace と作業中の workspace の間で同じ窓を移す。workspace の構成が変わると、desktop-shell は退避先を末尾の空きの手前に置く。キー操作では退避先を飛ばし、バーと検索は niri の位置番号を使う。

## 検索と配色

検索結果は niri のウィンドウ一覧、デスクトップエントリ、cliphist、Web 検索 URL から組み立てる。入力中は取得済みの結果を再利用し、選択確定時に対象のウィンドウやアプリへ移る。入力と検索範囲の扱いは [検索モード](search-modes.md)を参照。

適用時に基本色からシェルと Waybar のスタイル、両者で使うアイコンを `~/.config/moi-desktop/generated/` へ生成する。同じ処理で Waybar の設定に起動コマンドのパスとバーの初期表示を反映する。
