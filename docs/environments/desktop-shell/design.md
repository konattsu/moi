# desktop-shell の設計

[構成とログイン](../desktop.md) · [操作](usage.md) · [設定](configuration.md) · [開発と検証](development.md)

## セッションと UI

UWSM は `niri-session` を起動し、niri が systemd に渡す `NIRI_SOCKET` を待つ。niri の起動設定から desktop-shell、swayidle、認証エージェントを起動する。Fcitx5 は XDG Autostart で起動し、ネイティブの GTK アプリは Wayland の text-input で接続する。Qt と X11 のアプリには UWSM の環境設定で Fcitx5 を指定する。

desktop-shell は GTK の layer shell で検索・ショートカット・確認・通知を表示する。同じプロセスが Waybar、クリップボード監視、壁紙を起動する。Waybar の状態表示は system の各サービスを参照し、通知の未読件数はユーザーの runtime ディレクトリから読む。検索で選んだアプリは UWSM の独立したユニットで起動する。

## 配置と Overview

ウィンドウの配置・描画と Overview のプレビュー、マウス操作は niri が処理する。desktop-shell は Overview の開閉を IPC で購読し、操作可能な間だけ透過レイヤーでキー入力を受け取る。ウィンドウ検索と Overview の切替は先に開いていた画面を閉じてからフォーカスを移す。

列幅の段階切替はフォーカス中のウィンドウの実幅を使い、次または前のプリセットを niri に指定する。タッチパッドの有効状態とフォーカス枠の表示は niri の include ファイルに反映する。workspace の削除は確認時に選択されていた ID を保持し、確定後にその workspace のウィンドウに終了を要求する。

## 検索と配色

検索結果は niri のウィンドウ一覧、デスクトップエントリ、cliphist、Web 検索 URL から組み立てる。入力中は取得済みの結果を再利用し、選択確定時に対象のウィンドウやアプリへ移る。入力と検索範囲の扱いは [検索モード](search-modes.md)を参照。

適用時に基本色から desktop-shell UI、kitty、GTK、壁紙、アイコンを `~/.config/moi-desktop/generated/` へ生成する。Waybar は専用のスタイルで同じ生成アイコンを参照する。Fcitx5 のトレイ用アイコンは hicolor にも配置する。
