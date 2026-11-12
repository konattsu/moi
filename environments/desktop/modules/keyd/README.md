# keyd

Arch desktop用のキーボード設定。[Arch公式Extraのkeydパッケージ](https://archlinux.org/packages/extra/x86_64/keyd/)をpacmanで導入し、`files/default.conf`を`/etc/keyd/default.conf`へ配置する。AURは使わない。公式のバイナリパッケージがあるため、ソースからのmakeは不要。

導入と設定は次の条件でスキップする。

- パッケージ：moi共通のpackage処理で`pacman -Q -- keyd`を実行し、導入済みならインストールを省略する。未導入なら`pacman -S --needed --noconfirm -- keyd`で導入する。
- 設定・サービス：配置済み設定の内容が一致し、`keyd.service`が有効かつ稼働中ならshell操作全体を省略する。
- 設定差分またはサービスの未充足があれば、必要な場合だけ設定を配置し、サービスを有効化・起動してreloadする。比較・systemdへの問い合わせエラーは未充足として扱わず失敗させる。

パッケージ導入・設定配置・サービス操作には必要に応じてsudoを使う。導入済みパッケージの更新は通常のシステム更新に任せる。

| 入力 | 出力 |
| --- | --- |
| 変換を押しながらh / j / k / l | ← / ↓ / ↑ / → |
| 上記にCtrl / Shift / Ctrl+Shift / Altを併用 | 同じ修飾キー付きの矢印 |
| q単独 | l → t → u |
| 変換+q | q |
| Shift+q / Ctrl+q / Alt+q / Super+qなど | 元の修飾キー付きq |
| 変換を単独で押して離す | 変換 |

矢印のレイヤーは修飾キーを消費しないため、修飾キーと変換キーのどちらを先に押しても併用できる。右Alt（AltGr）付きqも維持する。

qは文字「っ」の直接入力ではなく、物理キーの`ltu`列として送出する。Mozcのローマ字入力では「っ」になり、IMEが無効なときは`ltu`になる。Shift+qは従来どおり大文字Qとして扱う。

`[ids] *`により全キーボードを対象とし、TTYやログイン画面を含むシステム全体に作用する。既存の`/etc/keyd/default.conf`はこの設定で置き換わる。他の`.conf`が特定のキーボードIDを指定している場合、そのキーボードにはそちらの設定が優先される。

設定内容は[keyd公式マニュアル](https://github.com/rvaiya/keyd/blob/master/docs/keyd.scdoc)のLayers・Macros・Key overloadingに従う。

```sh
moi -e desktop --source "file://$PWD" plan keyd
```

planではパッケージ導入・設定配置・サービス操作を行わない。実機での物理キー配列とIME入力の確認は、後日のapply後に行う。

## 検証

設定・サービスのスキップ判定は次のテストで確認する。systemctl・sudo・keydを一時的な代替コマンドに置き換え、実際のサービスや`/etc`は変更しない。

```sh
devcontainer exec --workspace-folder "$PWD" python3 environments/desktop/modules/keyd/test_setup.py
```

`check-inputs.py`は公式keydのcheckoutを引数に受け取り、入力処理を一時ディレクトリ内でコンパイルする。デーモンは起動せず、設定も配置しない。通常の矢印・修飾キー付きqを押した場合の出力イベントと比較し、変換・修飾キーを押す順序も検証する。実行にはCコンパイラーとPython 3が必要。

```sh
devcontainer exec --workspace-folder "$PWD" python3 environments/desktop/modules/keyd/check-inputs.py /tmp/moi-keyd-validation
```

上記の引数はdevcontainer内のkeyd checkoutのパスに合わせる。
