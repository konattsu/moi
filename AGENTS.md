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

ref: [cording_rules.md](docs/cording_rules.md)

## その他

- 同じエラー3回以上なら意識的に視野を広くして, アプローチ変えるなど.
- 対症療法禁止
