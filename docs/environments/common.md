# environment 定義

host は個人の Linux 環境、desktop は Arch desktop、devcontainer はコンテナ内の環境を管理する。
共有 module はディレクトリの symlink で取り込む。定義形式は [仕様書](../moi/specification.md)を参照。

## 配布物と更新

| 対象 | 維持方針 | 宣言した版 | 配置先 |
| --- | --- | --- | --- |
| Neovim | pinned | 0.12.4 | `~/.local/share/moi/apps/nvim` |
| lazygit | pinned・選択配置 | 0.66.2 | `~/.local/bin/lazygit` |
| Yazi | pinned・選択配置 | 26.9.1 | `~/.local/bin/yazi` と `~/.local/bin/ya` |
| Zen | preserve | 1.24b | `~/.local/share/moi/apps/zen` |
| UDEV Gothic NF | pinned・選択配置 | 2.2.0 | `~/.local/share/fonts/udev-gothic` 内の35NFの4書体 |

更新は `module.toml` の version・URL・SHA-256・root・include を変更する。
`pinned` は宣言した内容へ揃え、`preserve` は同じ定義の間 self-update を保持する。
定義変更や修復では再導入するため、downgrade も起こり得る。詳細は [archive の仕様](../moi/archive.md)を参照。

## 依存

- node module が nvm・Node と PATH を提供する。npm を使う module は node に依存する。
- fd module が Debian の fdfind → fd リンクを管理する。Neovim と Yazi はこれに依存する。
- win32yank は WSL の x86_64 で導入する。
- 追加リポジトリが必要な package は、登録から導入まで shell に記述する。

## 旧定義からの移行

plan で配置を確認し、管理記録のない既存ファイルや symlink と衝突する場合は退避・整理してから適用する。

旧配置の `~/.local/share/moi/apps/lazygit`・`yazi`・`udev-gothic`、以前の Neovim・Zen の配置、
include から外したファイルと記録は自動削除されない。
