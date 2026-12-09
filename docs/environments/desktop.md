# desktop environment

Arch Linux desktop 用。host の共有 module に desktop-shell・keyd・Zen・UDEV Gothic を加える。
[共通の運用・移行](common.md) · [desktop-shell の操作](desktop-shell/usage.md)

## 構成と採用理由

必要な機能を個別に選べるよう、Hyprland を中心にコンポーネントを組み合わせる。

| 構成 | 役割・採用理由 |
| --- | --- |
| Wayland / XWayland | Wayland を基本に、X11 アプリとの互換性を確保 |
| PipeWire / WirePlumber | 音声と画面共有などのメディア処理を統合 |
| Hyprland / GTK の XDG Desktop Portal | 画面共有・ファイル選択を分担 |
| UWSM | セッションと systemd ユーザーサービスの管理を統合 |
| greetd / tuigreet | ログイン認証と greeter の表示を分離 |

ログイン経路は `systemd → greetd → tuigreet → UWSM → Hyprland`。
greetd の `/etc` 設定は手動で行う。

## フォントとブラウザー

UDEV Gothic は Nerd Fonts 版35NFの Regular・Bold・Italic・BoldItalic を
`~/.local/share/fonts/udev-gothic` に配置する。

Zen 本体は `~/.local/share/moi/apps/zen/`、起動リンクは `~/.local/bin/zen`。
同じ定義の間は self-update を保持する。OS の配色と日本語フォントは desktop-shell、
ブラウザー内部の設定は Zen で管理する。

```sh
moi -e desktop --source "file://$PWD" plan desktop-shell zen
moi -e desktop --source "file://$PWD" apply desktop-shell zen
```

導入する版と更新方法は [共通の配布物一覧](common.md#配布物と更新)を参照。
キーの置き換えは [keyd の設定](../../environments/desktop/modules/keyd/files/default.conf)で管理する。

## 音声・Portal の調査

`/proc/asound/cards` が `--- no soundcards ---` なら ALSA 側を確認する。
Dell 14 Plus DB14250（Intel Lunar Lake）では SOF ファームウェア不足が原因だった。
`sof-firmware` と `alsa-utils` を導入して再起動し、デバイス認識を確認する。

Portal の RealtimeKit 警告は `rtkit` の導入状態を確認する。
