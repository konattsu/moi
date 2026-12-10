# 検索モードの設計

[検索操作](usage.md#検索) · [キー割り当て](usage.md#キー割り当て)

Global Search と専用モードは同じ GTK 入力欄を使う。モードは左のアイコンと読み上げ用の入力欄名で示す。検索モードとウィンドウ検索の範囲は別の状態として保持する。

モード指定を認識するのは、Global Search の入力欄全体が英小文字1文字と半角スペースになったときだけ。指定文字は切り替え時に消す。先頭にスペースを置いた入力や、`a cat` のような長い文字列を一度に貼り付けた入力は検索語として扱う。専用モードで空欄から戻る操作は日本語変換の入力処理を優先する。

検索結果はウィンドウ、アプリ、クリップボード、Web の順に並ぶ。各検索元を並行して読み込み、入力が続く間は取得済みのデータを短時間再利用する。専用モードでは対象の候補だけを集める。候補は最新の検索語で絞り込む。Web 検索モードでは検索語から候補を生成し、確定時にブラウザーへ渡す。

現在の workspace は検索窓を開く前に ID を取得する。Global Search からウィンドウ検索に切り替えると、現在の workspace から始まる。範囲を切り替えても入力を保持する。Overview との切り替えは [配置と Overview の設計](design.md#配置と-overview)を参照。

入力欄のアイコンは Material Icons Outlined の `search`、`content_paste`、`filter_none`、`language`、`apps` を使う。SVG 原本と Apache License 2.0 を同梱し、生成時に配色を適用する。[アイコンの取得元](../../../environments/desktop/modules/desktop-shell/files/assets/material/UPSTREAM.md)
