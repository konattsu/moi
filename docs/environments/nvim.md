# Neovim

本体と設定は moi、AstroNvim とプラグインは lazy.nvim で管理する。

## 更新

1. 本体を更新する場合は、host / devcontainer 両方の `module.toml` で version・URL・SHA-256・root を変更する。
2. plan を確認して適用する。

   ```sh
   moi -e host plan nvim
   moi -e host apply nvim
   ```

3. Neovim で `:Lazy update` を実行する。再起動後に更新が残っていれば再実行する。
4. `:checkhealth` と普段使うファイルで動作を確認する。
5. `~/.config/nvim/lazy-lock.json` を host / devcontainer 両方の `files/lazy-lock.json` に反映する。

lockfile は devcontainer 側で更新する。host 側で更新すると devcontainer 専用プラグインの entry が落ちる可能性がある。
本体の版と lockfile は両環境で揃える。

旧配置からの移行は [共通の移行手順](common.md#旧定義からの移行)、開発用ツールの設定は [devcontainer](devcontainer.md) を参照。

## サイドバー

Neo-tree の幅は保存され、次回表示時に復元する。host / devcontainer 共通。
