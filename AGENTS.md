# Agents.md

## 環境

環境の再現性のためにdevcontainerを基本的に使用している.
host側のdevcontainer-cliを使ってcargo, justなど開発依存のものを使うこと.

開発用devcontainerは普通に立てってるか, 立ててくれて良い.
検証用のdevcontainerはid-labelにkeyは`env`固定, valueは`test-moi-codex*`と命名してup/execして.
devcontainer-cliのargsで指定可能.
検証用は自由に作ったり壊したりしてくれていい, 完全に自由

### 開発用コンテナ

devcontainer cliでup, execする.
compile, testなどはここで回す.

### 検証用コンテナ

開発用コンテナと同じ構成で, id-label指定して起動する.
開発用コンテナより一時的で, moiを実際にインストールさせたいときなどに扱う.


## コーディング規約

ref: [coding-rules.md](docs/development/coding-rules.md)

デスクトップ環境を変更する際は、[デスクトップ開発の前提](docs/development/desktop-assumptions.md)を参照する。

## その他

- 同じエラー3回以上なら意識的に視野を広くして, アプローチ変えるなど.
- 対症療法禁止

## ドキュメント

説明の本体は `docs/` に対象ごとにまとめる。README は概要や入口として必要なら置き、各ディレクトリに必須とはしない。同じ説明は重複させずリンクする。現在の使い方・設計と、作業時点の報告を分ける。

操作説明は機能が分かる短さに留め、実装の細部を混ぜない。本文では操作名を使い、具体的なキー割り当ては一覧にまとめる。

設計書は現在の構造・振る舞いと採用理由を記す。段階的な実装予定や仮案は混ぜず、残す価値のある将来案は独立した構想文書にまとめる。短縮時も適用条件や例外の意味を変えない。
