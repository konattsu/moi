# devcontainer environment

コンテナ内に `nvim`・`zsh`・`lazygit` と依存 module を導入する。
[共通の運用・移行](common.md)も参照。

## 導入

devcontainer の起動後に実行する。共有の `postCreateCommand` に個人設定を混ぜない。

```sh
curl -fsSL https://raw.githubusercontent.com/konattsu/moi/main/install.sh \
  | MOI_ENVIRONMENT=devcontainer bash -s -- apply
```

個人用の `.devcontainer/` を新規作成する場合は、その clone の `.git/info/exclude` に追加する。
既に追跡されている設定への変更は、この方法では隠せない。

## SSH agent と署名

host の agent を使うには、コンテナ作成時に socket の共有が必要。
moi の適用だけでは追加されない。

client の自動 forwarding を使う場合は、host の `SSH_AUTH_SOCK` が client に見える状態で起動する。
自動 forwarding がなければ、プロジェクトの設定で socket を共有する。
共有設定を変更できない場合は、署名が必要な Git 操作をコンテナ外で行う。

Docker Compose を使っている場合の例:

```yaml
services:
  app:
    volumes:
      - ${SSH_AUTH_SOCK}:/tmp/ssh-agent.sock
    environment:
      SSH_AUTH_SOCK: /tmp/ssh-agent.sock
```

`devcontainer.json` だけで構成されている場合の例:

```jsonc
{
  "mounts": [
    "source=${localEnv:SSH_AUTH_SOCK},target=/tmp/ssh-agent.sock,type=bind"
  ],
  "containerEnv": {
    "SSH_AUTH_SOCK": "/tmp/ssh-agent.sock"
  }
}
```

## Neovim の開発ツール

プロジェクトの toolchain を優先し、Mason は補助的な LSP の導入に使う。
`rust_analyzer`・`ts_ls`・`pyright`・`html`・`cssls` はプロジェクト側で用意する。

保存時の整形は `conform.nvim` で対象を限定する。

| 対象 | formatter |
| --- | --- |
| C / C++ | clang-format |
| Rust | rustfmt |
| Python | ruff、なければ black |
| JavaScript / TypeScript（React を含む） | prettierd、なければ prettier |

Python は `.venv/bin` / `venv/bin`、JavaScript / TypeScript は `node_modules/.bin` を上位ディレクトリへ探索する。
見つからなければ `PATH` のコマンドを使う。LSP の一律の保存時整形と lint の自動実行は無効。
LSP のプロジェクト固有設定は `.neoconf.json`、formatter の設定は各ツールの設定ファイルに置く。

## 言語の追加

パスは `environments/devcontainer/modules/nvim/` を基準とする。

1. プロジェクト側で runtime・LSP・formatter と設定を用意する。
2. `files/lua/plugins/lang/<language>.lua` に LSP 設定を追加する。
3. 必要なら `files/lua/plugins/mason.lua` の自動導入対象から該当 LSP を外す。
4. 保存時整形を使う場合は `files/lua/plugins/conform.lua` に対象の filetype と formatter を追加する。
5. `module.toml` にファイルを登録し、`moi -e devcontainer --source "file://$PWD" plan nvim` で確認する。
