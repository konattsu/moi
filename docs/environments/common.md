# environment 定義

| environment | 用途 |
| --- | --- |
| `host` | 個人の Linux 環境 |
| [`devcontainer`](devcontainer.md) | コンテナ内の開発環境 |
| [`desktop`](desktop.md) | niri を使う Arch Linux デスクトップ |

共有 module はディレクトリの symlink で取り込む。定義形式は [仕様書](../moi/specification.md)を参照。

## 配布物と更新

| 対象 | 維持方針 | 宣言した版 | 配置先 |
| --- | --- | --- | --- |
| Neovim（Debian 系） | pinned | 0.12.4 | `~/.local/share/moi/apps/nvim` |
| Zen | preserve | 1.24b | `~/.local/share/moi/apps/zen` |
| UDEV Gothic NF | pinned・選択配置 | 2.2.0 | `~/.local/share/fonts/udev-gothic` 内の35NFの4書体 |

更新は `module.toml` の version・URL・SHA-256・root・include を変更する。
`pinned` は宣言した内容へ揃え、`preserve` は同じ定義の間 self-update を保持する。
定義変更や修復では再導入するため、downgrade も起こり得る。詳細は [archive の仕様](../moi/archive.md)を参照。

LazyGit は各ディストリビューションのパッケージで導入し、Debian 系では導入した版に合わせて差分表示の設定を選ぶ。Neovim は Arch で pacman、Debian 系では AstroNvim が必要とする版を archive で導入する。Yazi は Arch で pacman、Debian 系では [Yazi の APT リポジトリ](https://yazi-rs.github.io/builds/)を使う。

## 依存

- node module が nvm・Node と PATH を提供する。Zsh は親シェルで選択済みの Node を優先し、既定版の解決結果は nvm の alias やインストール済みの版が変わるまで再利用する。npm を使う module は node に依存する。
- fd module が Debian の fdfind → fd リンクを管理する。Neovim と Yazi はこれに依存する。
- win32yank は WSL の x86_64 で導入する。
- 追加リポジトリが必要な package は、登録から導入まで shell に記述する。

## 適用前の確認

`moi plan` で配置を確認する。既存のファイルや symlink との衝突が表示された場合は、内容を確認して退避・整理してから適用する。
