# desktop-shell の設定と適用

パスは [desktop-shell module](../../../environments/desktop/modules/desktop-shell) を基準とする。日常の操作は [操作](usage.md)、実装の構成は [開発と検証](development.md) を参照。

## 設定を変更する場所

| ファイル | 内容 |
| --- | --- |
| [files/config/settings.json](../../../environments/desktop/modules/desktop-shell/files/config/settings.json) | バーの初期固定表示、日本語キー配列、scratchpadの幅・高さ・位置・透過、壁紙、表示時間 |
| [files/config/theme.json](../../../environments/desktop/modules/desktop-shell/files/config/theme.json) | 背景・文字・アクセント・警告・成功・エラーの6色 |
| [files/config/waybar.json](../../../environments/desktop/modules/desktop-shell/files/config/waybar.json) | バーの項目とクリック操作 |
| [files/config/hyprland.lua](../../../environments/desktop/modules/desktop-shell/files/config/hyprland.lua) | キー操作とウィンドウ配置 |
| [files/workspaces.lua](../../../environments/desktop/modules/desktop-shell/files/workspaces.lua) / [files/ring.lua](../../../environments/desktop/modules/desktop-shell/files/ring.lua) | 関心の動的な順序・幅・輪の表示範囲 |

配色は `theme.json` の6色から生成する。`generated/` は編集せず、repo の設定ファイルを変更する。

## 入力と表示

- キー配列: `keyboard_layout`（既定は `jp`）。Caps Lock で英数／日本語入力を切り替える。
- タッチパッド: `touchpad.name` を `hyprctl devices` のデバイス名に合わせる。感度とスクロール倍率も設定できる。
- バーの初期表示: `bar_pinned`。移動の演出: `reduced_motion`。
- OS と変換候補はダーク配色。日本語フォントは Noto CJK JP、等幅は UDEV Gothic 35NF。

## 適用

repository ルートで実行する。

```sh
moi -e desktop --source "file://$PWD" plan desktop-shell
moi -e desktop --source "file://$PWD" apply desktop-shell
```

既存の Waybar・通知デーモン・Fcitx5・hypridle・壁紙の重複起動を外す。
適用時は実行中の `moi-desktop.service` を再起動する。初回導入や Hyprland・Portal の変更後は再ログインする。

`nvim` と `udev-gothic` も依存として適用する。greetd の `/etc` 設定は手動で行う。
