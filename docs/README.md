# 文書の案内

全部読む必要はありません。**あなたに近い行を 1 つ選び、左の文書から読んでください。**

| あなたは | 最初に読む | 次に読む |
|---|---|---|
| **はんだ付けなしで試したい** | [Stamp-S3 Mini DIP の手順](STAMPS3_MINI_DIP.md) | [アンカーの配置](ANCHOR_PLACEMENT.md) |
| **ケースに入れた Mini DIP を、持ち運べるタグにしたい** | [タグとして使う手順](STAMPS3_MINI_DIP.md#case-tag) | [ケース](../hardware/anchor_case/README.md#as-tag) |
| **書き込みと設定を、画面のボタンでしたい**（Mac） | [管理画面の使い方](../tools/manager/README.md) | [アンカーの配置](ANCHOR_PLACEMENT.md) |
| **M5StampS3A で組みたい** | [はじめての手順](GETTING_STARTED.md) | [アンカーの配置](ANCHOR_PLACEMENT.md) |
| **部品はまだない。どんな物か見たい** | [画面をデモで動かす](NET_DASHBOARD.md#demo) | [UWB 入門](UWB_PRIMER.md) |
| **StampFly に載せたい** | [変換基板](../hardware/stampfly_uwb_adapter/README.md) | [載せる手順](WIRING.md#adapter-mount) |
| **しくみから学びたい** | [UWB 入門](UWB_PRIMER.md) | [測位の計算](UWB_ALGORITHMS.md)（長い） |
| **中身を読む・改造したい** | [全体設計](PLAN.md) | [詳しい案内のフォルダ構成](REPOSITORY_GUIDE.md#tree) |
| **続きを引き継ぐ** | [申し送り](HANDOFF.md) | [設計の経緯](archive/DESIGN_HISTORY.md) |

> [!CAUTION]
> 配線の前に、[自分のつなぎ方](WIRING.md#route)を選び、向きの確かめ方
> （[Mini DIP](STAMPS3_MINI_DIP.md#direction) / [M5StampS3A](GETTING_STARTED.md#orientation)）を必ず読んでください。
> 間違えると壊れます。

## 困ったこと・知りたいことから探す

| 困ったこと・知りたいこと | 読むところ |
|---|---|
| `probe` で番号（Device ID）が読めない | [はじめての手順 §4.3](GETTING_STARTED.md#probe-troubleshoot) |
| 測った距離が、いつも同じくらいずれる | [アンテナ遅延の校正](GETTING_STARTED.md#antenna-delay) |
| 位置が出ない、飛ぶ、高さがおかしい | [アンカーの配置](ANCHOR_PLACEMENT.md)、[症状の表](GETTING_STARTED.md#troubleshooting) |
| Wi-Fi がつながらない（`reason=201` など） | [ダッシュボード §3](NET_DASHBOARD.md) |
| USB を外して、無線で見たい | [ダッシュボード](NET_DASHBOARD.md) |
| アンカーの座標を測るのが面倒 | [自動測量の仕様](SURVEY_SPEC.md) |
| 測位を速くしたい | [IRQ の方針](IRQ_POLICY.md) → [遅延の設定](TIMING_PRESETS.md) → [実験計画](EXPERIMENT_PLAN.md) |
| 略語や `*Uus` の単位が分からない | [用語集](GLOSSARY.md) |
| 何が確認ずみで、何がまだか | [機能ごとの状況](REPOSITORY_GUIDE.md#features)、[制約](GETTING_STARTED.md#limitations) |

## すべての文書

### 手を動かす

| 文書 | 内容 |
|---|---|
| [STAMPS3_MINI_DIP.md](STAMPS3_MINI_DIP.md) | Stamp-S3 Mini DIP の手順。接続、導通確認、書き込み、測位 |
| [GETTING_STARTED.md](GETTING_STARTED.md) | M5StampS3A の手順。部品選びから測位、校正まで 11 章 |
| [PREBUILT_BINARIES.md](PREBUILT_BINARIES.md) | ESP-IDF を入れずに書き込む（M5StampS3A だけ） |
| [WIRING.md](WIRING.md) | 配線。4 つのつなぎ方、ピン対応、StampFly への載せ方 |
| [ANCHOR_PLACEMENT.md](ANCHOR_PLACEMENT.md) | アンカーの置き方。高さをそろえてはいけない理由 |
| [NET_DASHBOARD.md](NET_DASHBOARD.md) | ブラウザの画面と、無線でのコマンド操作 |
| [管理画面（機器管理ツール）](../tools/manager/README.md) | ID の割り振り、書き込み、アンカーの位置の登録をブラウザの画面で行う（Mac 用） |
| [作る・注文する](../hardware/README.md) | [ケースの印刷](../hardware/anchor_case/README.md)と、[変換基板の注文](../hardware/stampfly_uwb_adapter/ORDERING.md) |

### しくみを知る

| 文書 | 内容 |
|---|---|
| [UWB_PRIMER.md](UWB_PRIMER.md) | 電波で距離が測れるわけ。予備知識はいらない |
| [UWB_ALGORITHMS.md](UWB_ALGORITHMS.md) | 距離から位置を求める計算。式を順に追う |
| [STAMPFLY_INTEGRATION.md](STAMPFLY_INTEGRATION.md) | StampFly の位置制御に使うための検討 |

### 調べる

| 文書 | 内容 |
|---|---|
| [REPOSITORY_GUIDE.md](REPOSITORY_GUIDE.md) | 機能と確認の状況、部品の選び方、仕様、フォルダ構成、公式との違い |
| [GLOSSARY.md](GLOSSARY.md) | 用語集と単位。**遅延の値を触る前に読む** |

### 設計と開発の記録

| 文書 | 内容 |
|---|---|
| [PLAN.md](PLAN.md) | 全体設計と方針 |
| [ARCHITECTURE_V2.md](ARCHITECTURE_V2.md) | 測距ファームウェアの構成（アンカーが常に受信で待つ方式） |
| [IRQ_POLICY.md](IRQ_POLICY.md) | 割り込み（IRQ）を使うかどうかの方針 |
| [TIMING_PRESETS.md](TIMING_PRESETS.md) | 遅延の値の求め方と、版の不一致の検出 |
| [SURVEY_SPEC.md](SURVEY_SPEC.md) | アンカー座標の自動測量の仕様 |
| [PERF_ANALYSIS.md](PERF_ANALYSIS.md) | 測位計算の速さの分析 |
| [EXPERIMENT_PLAN.md](EXPERIMENT_PLAN.md) | 実験の順序と判断の基準 |
| [PLAN_STAMPC5.md](PLAN_STAMPC5.md) | M5Stamp C5 に広げる計画（机上検討まで） |
| [HANDOFF.md](HANDOFF.md) | 開発の申し送り。現在地、決めたこと、落とし穴 |
| [JA_ENGINEERING_TERMS.md](JA_ENGINEERING_TERMS.md) | 文書を書くときの言葉づかい |
| [archive/](archive/README.md) | 過去の調査・レビュー・廃案。**今の仕様ではない** |

---

## 文書を書くときの約束

書き足すときは以下に従ってください。**過去に何度も踏んだ失敗から作られた規則です。**

1. **略語は各文書の初出で「正式名称（英語）＝日本語の意味」を添える**（[GLOSSARY.md](GLOSSARY.md) 冒頭）。
   文書をまたぐときは各文書で改めて展開する
2. **断定には出典を `ファイル:行` で添える**
   （一次資料は Qorvo の SDK / UM / APS。M5Stack のラッパは二次資料として扱う）
3. **フラグやメタデータより、直接観測できる事実を優先する。**
   矛盾する証拠が出たら辻褄を合わせず前提を疑う
4. **実機で確認していないことは「未検証」と明記する。** 確認の状況は
   [機能ごとの状況](REPOSITORY_GUIDE.md#features)にまとめる。これを省くと読者を誤解させる。
   **逆に、実機で確認が取れた項目は「未検証」の記述を消して確定に書き換える**
5. **`.gitignore` されているディレクトリ（`third_party/` / `docs/refs/`）へ
   Markdown リンクを張らない。** clone した人には切れる
6. **現に正しい内容だけを書く。訂正の経緯は残さない。** 読む量を減らすため、
   最新の正しい結論だけを地の文に記す
7. **直訳語・業界スラング・擬人化を使わない。** 装置やソフトウェアが主語のときは、
   比喩ではなく実際の動作を書く。使わない語と言い換えの一覧は
   [`JA_ENGINEERING_TERMS.md`](JA_ENGINEERING_TERMS.md)（言葉遣いの辞書。正本）にある。
   文書を書く・直す前に必ず一度引くこと。
8. **README は入口にする。** トップの README には、何ができるか、始め方、到達点、行き先だけを書く。
   長い手順・一覧・経緯は `docs/` か `hardware/` に置く。図や画面が実物や実測でないときは、そう書き添える
