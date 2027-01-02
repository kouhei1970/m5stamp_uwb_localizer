# リポジトリの詳しい案内

[トップの README](../README.md) に載せきれない一覧表をまとめた文書です。
**初めての方は、先にトップの README から入ってください。**

- [何ができるか](#features) — 機能ごとの実機確認の状況
- [部品の選び方](#choose) — Stamp-S3 Mini DIP と M5StampS3A のどちらで作るか
- [必要なもの](#parts) — 部品と工具
- [主なハードウェア仕様](#specs) — UWB モジュールの電源・消費電流・接続経路
- [このリポジトリの位置づけ](#position) — 公式ライブラリとの違い、StampFly との関係
- [ディレクトリ構成](#tree) — どこに何があるか
- [進捗と計画](#progress)

測距の方式は SS-TWR（Single-Sided Two-Way Ranging、片側二方向測距）と
DS-TWR（Double-Sided Two-Way Ranging、両側二方向測距）です。ほかの略語は
[`GLOSSARY.md`](GLOSSARY.md) にあります。

---

<a id="features"></a>

## 何ができるか

<img src="../assets/overview.png" width="680" alt="イメージ図。部屋に固定した4台のアンカーが、ドローンに載せたタグまでの距離を測り、位置がスマートフォンに出る">

<sub>全体の構成。3D データから描いたイメージ図です。</sub>

| 機能 | 状態 |
|---|---|
| **SS-TWR / DS-TWR による 2 点間の測距** | **実機確認済み**（2026-08-29〜31、タグ 1 + アンカー 1・約 1m。SS-TWR 99.95% / DS-TWR 99.5〜99.6%〈Wi-Fi 併用時 99.3〜99.4%〉） |
| **アンカー 4 台以上での 3D 測位**（台数は登録テーブルの長さで決まる。上限 8） | **実機確認済み**（2026-09-04〜05、アンカー4台・周期35ms・各アンカー成功率99.6〜100%。静止時のばらつきは EKF で約 1 cm、通常解で約 2 cm。巻尺との差は 2 点で 0.14 m と 0.39 m〈アンテナ遅延は未校正〉。詳細は [`docs/HANDOFF.md`](HANDOFF.md) §1） |
| **StampFly をタグにした測位** | **実機確認済み**（2027-01-01、StampFly の M5StampS3A がタグ、Stamp-S3 Mini DIP 4 台がアンカー。測位専用のファームウェアで、飛行制御は含まない。**精度は未測定**） |
| 測位ソルバ 3 段（Lv0 閉形式三辺測量 / **Lv2 Beck 厳密解 + Huber ロバスト化** / Lv3 EKF〈拡張カルマンフィルタ〉） | 実装済み |
| **外れ値アンカーの自動棄却**（Huber / χ² ゲート） | 実装済み |
| 欠測・タイムアウトへの耐性（有効測距 4 件以上あれば解く） | 実装済み |
| 同一平面配置の検出と 2D フォールバック | 実装済み |
| **JSON Lines 出力**（測距値・位置・GDOP〈アンカー配置の良し悪しによる精度低下係数〉・残差・棄却情報・周期時間） | 実装済み |
| アンテナ遅延の補正（値はアンカーごとに設定） | 実装済み（**校正手順は手動**） |
| **シリアルコンソールによる実行時設定**（アンカーのアドレス・座標を NVS〈ESP32 の不揮発設定ストレージ〉に保存。再ビルド不要） | **実機確認済み**（Wi-Fi 設定`wifi set/show`は2026-08-31、アンカー座標・アドレスの設定`anchor set`/`addr set`+NVS保存は2026-09-02・09-04） |
| **IRQ 駆動**（アンカー側。既定で有効） | **実機確認済み**（2026-08-30、ポーリングと同等の成功率）・**既定で有効**（`UWB_ENABLE_IRQ` default y）。[`docs/IRQ_POLICY.md`](IRQ_POLICY.md) |
| **TWR 遅延プリセットと版不一致の自動検出** | 実装済み（[`docs/TIMING_PRESETS.md`](TIMING_PRESETS.md)） |
| **Wi-Fi ブラウザダッシュボード + 無線コンソール**（HTTP/WebSocket、TCP コンソール） | 実装済み（実機確認: UWB 測距への悪影響なし・ブラウザ実表示・**PC を繋がない給電のみ運用（充電器/モバイルバッテリ）**も確認済み〈2026-08-31〉。[`docs/NET_DASHBOARD.md`](NET_DASHBOARD.md)） |
| ch9 PLL〈搬送波を作る位相同期回路〉再校正 / NLOS〈見通し外〉判定 | **未実装**（[既知の制約](GETTING_STARTED.md#limitations)） |

---

<a id="choose"></a>

## 部品の選び方

どちらで作っても、無線の手順と設定は同じで、混ぜて使えます。**初めての人には Stamp-S3 Mini DIP を勧めます。**

| | Stamp-S3 Mini DIP | M5StampS3A |
|---|---|---|
| はんだ付け | 要らない | BreakOut へのピンヘッダ |
| つなぎ方 | ケーブル 1 本 | ケーブル＋変換基板＋ジャンパ線 |
| 3D プリントのケース | [ある](../hardware/anchor_case/README.md) | 入らない |
| ビルド済みファームウェア | まだ配っていない | [ある](PREBUILT_BINARIES.md) |
| アンカーとして | 測位まで確認（2027-01-01） | 測位まで確認（2026-09） |
| タグとして | 距離の測定まで確認。**測位は未確認**（[ケースに入れて使う手順](STAMPS3_MINI_DIP.md#case-tag)） | 測位まで確認（2026-09、StampFly でも 2027-01-01） |
| 手順 | [Stamp-S3 Mini DIP の手順](STAMPS3_MINI_DIP.md) | [はじめての手順](GETTING_STARTED.md) |

StampFly に載せるときは M5StampS3A（StampFly に付いているもの）と[変換基板](../hardware/stampfly_uwb_adapter/README.md)を使います。

---

<a id="parts"></a>

## 必要なもの

下の表は M5StampS3A で作る場合です。Stamp-S3 Mini DIP で作る場合の部品は
[手順の 2 章](STAMPS3_MINI_DIP.md#bom)にあります。

### ハードウェア（M5StampS3A の標準構成: タグ 1 + アンカー 5、据置機）

| 品目 | 数量 | 役割 |
|---|---:|---|
| [M5Stamp UWB Module with FPC (QM33120W)](https://docs.m5stack.com/en/stamp/Stamp_UWB_F) （SKU `S017-F`） | **6** | UWB モジュール。**0.5mm 12P FPC ケーブルが標準付属** |
| [M5StampS3A](https://docs.m5stack.com/en/core/M5StampS3A) | **6** | タグ（移動体）・アンカー（固定局）共通のホスト。**旧 M5StampS3（A 無し）と完全互換**（電源とアンテナが改良された現行版） |
| [StampS3 BreakOut](https://docs.m5stack.com/en/stamp/StampS3BreakOut) | **6** | M5StampS3A を 2.54mm ピッチへ変換する基板。**StampS3 本体（M5StampS3A）は同梱されません**、別途用意すること |
| 0.5mm 12P FPC→DIP 変換基板 | **6** | FPC ケーブルを BreakOut の 2.54mm ヘッダへ繋ぐための変換基板。**型番は未定** |
| USB-C ケーブル（データ通信対応） | 1〜 | 充電専用ケーブルでは書き込めない |
| USB 電源（アンカー給電用） | 5 | モバイルバッテリ・USB ハブ等 |

**モジュールとホストは FPC ケーブル + 変換基板で接続します。モジュール側の半田付けは不要**です
（`S017-F` の FPC コネクタ → 変換基板 → BreakOut の 2.54mm ヘッダ）。
ホストに Stamp-S3 Mini DIP を使う場合は、FPC ケーブルで直結する構成があります
（2027-01-01 に、アンカー 4 台として測位まで確認）→ [`docs/STAMPS3_MINI_DIP.md`](STAMPS3_MINI_DIP.md)。

無印 `S017` しか無い場合や変換基板が手元に無い場合は、1.27mm ピッチの
キャステレーションホールへ直付けする代替経路もあります → [`docs/WIRING.md`](WIRING.md) §1。

#### Stamp-S3 Mini DIP と UWB モジュールのつなぎ方

![Stamp-S3 Mini DIP と M5Stamp UWB Module with FPC のケーブル接続図](../assets/wiring_stamps3mini_fpc.png)

**向きを間違えると基板が壊れます。** 図の A〜E をテスターで確かめてから通電してください。
詳しい手順は [`docs/STAMPS3_MINI_DIP.md` §4](STAMPS3_MINI_DIP.md#direction) にあります。

### 工具・材料

**BreakOut への 2.54mm ピンヘッダの半田付け**（通常のはんだごて・はんだで可。
モジュール側の微細な半田付けが無くなったため、AWG30 相当の細線・1.6mm 以下の
こて先・フラックス・拡大鏡は**不要**になった）、**テスター（FPC の向きの確定に必須）**、
**巻尺（アンカー座標の実測用）**、USB-C ケーブル。

> 半田パッドへ直付けする代替経路（[`docs/WIRING.md`](WIRING.md) §1 経路B）を選ぶ場合は、
> AWG30 相当の細線・1.6mm 以下のこて先・フラックス・拡大鏡が別途必要です
> （同文書 §3）。

> 詳細な BOM は [`docs/GETTING_STARTED.md` §1](GETTING_STARTED.md#bom)。

### ソフトウェア

**ESP-IDF v5.5.2**

---

<a id="specs"></a>

## 主なハードウェア仕様（M5Stamp UWB Module (QM33120W) 系）

| 項目 | 値 |
|---|---|
| チップ | Qorvo **QM33120W**（DW3000 系。旧 Decawave コードネーム DW3720。Device ID `0xDECA0314`） |
| ホスト I/F | **SPI 一択**（mode0 / MSB first、初期化 2MHz → 通常 16MHz、チップ上限 32MHz） |
| **電源** | **公式仕様 DC 3.3V。パッド 2 はチップ直結（動作 2.4〜3.6V、絶対最大定格 4.0V）。5V は不可（壊れます）** |
| 消費電流 | スリープ 75.9µA / アンカー動作 5.23mA / **タグ動作 58.0mA** @3.3V |
| チャネル | **ch9 固定**（中心周波数 7987.2MHz） |
| 接続 | **接続経路は4通り**（[`docs/WIRING.md`](WIRING.md) §1）: ① 0.5mm 12P FPC（`S017-F` のみ）→ 変換基板で BreakOut へ　② 1.27mm キャステレーションホール 12 個（両方に対応）へ直付け　③ M5StampS3A 背面の 12P FPC（StampFly 搭載タグ用。専用の変換基板を [`hardware/stampfly_uwb_adapter/`](../hardware/stampfly_uwb_adapter/README.md) に置いた）　④ Stamp-S3 Mini DIP に付属 FPC ケーブルで直結（`S017-F` のみ。[手順](STAMPS3_MINI_DIP.md)、測位まで実機確認済み） |
| 外形 | 11.5 × 12.0 × 1.6mm（`S017`）/ × 2.8mm（`S017-F`） |

> **M5Stack の別製品「Unit UWB」(SKU U100) とは別物です。**
> あちらは UART + AT コマンド方式（DW1000 ベース）で、本リポジトリのコードは使えません。

詳細は [`docs/archive/SURVEY_m5stamp_uwb_module.md`](archive/SURVEY_m5stamp_uwb_module.md)。

---

<a id="position"></a>

## このリポジトリの位置づけ

**M5Stack 公式ではありません。** 個人（[@kouhei1970](https://github.com/kouhei1970)）が
作っている非公式の実装です。

| | 公式 [`m5stack/M5Stamp-UWB`](https://github.com/m5stack/M5Stamp-UWB) | 本リポジトリ |
|---|---|---|
| フレームワーク | Arduino | **ESP-IDF** |
| 範囲 | 1 対 1 の測距まで | **測距・屋内3次元測位（ともに実機確認済み）+ 自動測量（実装済み・無線側未実装／実機未検証）** |
| 位置づけ | — | 公式ライブラリを**移植元の一つ**として参照 |

**StampFly（マルチコプター機体）には依存しません。** 想定利用者は
**このリポジトリを単体で試す人**で、StampFly を用意する必要は一切ありません。

> ただし**タグ側のハードウェア構成だけは、StampFly にそのまま載せられるよう
> 互換性を意図的に維持**しています。StampFly も同じ M5StampS3A をタグのホストに使い、
> 背面の 12P FPC（0.5mm。出荷時は未実装のため後付け半田が必要）経由で UWB モジュールに
> 繋ぐ構成です（旧 GROVE 2系統4本の構成は廃案）。方針の詳細は [`docs/PLAN.md` §1](PLAN.md)、
> 専用の変換基板は [`hardware/stampfly_uwb_adapter/`](../hardware/stampfly_uwb_adapter/README.md) にあります。

---

<a id="tree"></a>

## ディレクトリ構成

```
m5stamp_uwb_localizer/
├── README.md                入口（できること・始め方・注意）
├── LICENSE                  リポジトリ既定のライセンス（MIT）
├── THIRD_PARTY_LICENSES.md  ライセンス構成の詳細
│
├── docs/
│   ├── README.md            文書の案内（ここから探す）
│   ├── REPOSITORY_GUIDE.md  このファイル（機能・部品・構成・仕様の一覧）
│   ├── GETTING_STARTED.md   はじめに読む: 買ってから測位が出るまでの完全手順（Phase 1 の SPI 疎通受入確認を含む）
│   ├── NET_DASHBOARD.md     Wi-Fi ダッシュボード・無線コンソール（uwb_net）の使い方
│   ├── EXPERIMENT_PLAN.md   重要: 実機到着後の実験計画とフラグ有効化の順序
│   ├── UWB_PRIMER.md        はじめに読む: UWB 入門（なぜ電波で cm が測れるのか）
│   ├── UWB_ALGORITHMS.md    測位アルゴリズムの導出（上流からの移植・改訂版）
│   ├── GLOSSARY.md          用語集（略語の正式名称と意味。UUS / DTU / 実µs の単位リファレンスも含む）
│   ├── WIRING.md            配線の手順。4つの接続経路とピン対応・向きの確定
│   ├── STAMPS3_MINI_DIP.md  Stamp-S3 Mini DIP に FPC 直結して使う手順
│   ├── PREBUILT_BINARIES.md ビルド済みバイナリの入手と書き込み（ESP-IDF 不要）
│   ├── ANCHOR_PLACEMENT.md  アンカー配置ルール（実測にもとづく）
│   ├── IRQ_POLICY.md        IRQ を使うかどうかの方針
│   ├── TIMING_PRESETS.md    TWR 遅延プリセットと版不一致検出
│   ├── SURVEY_SPEC.md       アンカー座標の自動測量の仕様
│   ├── STAMPFLY_INTEGRATION.md  StampFly 位置制御への統合検討
│   ├── ARCHITECTURE_V2.md   UWB 測距ファームウェアの v2 アーキテクチャ（アンカー受信常時 ON のステートマシン化）
│   ├── HANDOFF.md           次セッションへの申し送り
│   ├── PLAN.md              全体設計・フェーズ計画
│   ├── PERF_ANALYSIS.md     測位ソルバの計算コスト分析と ESP32-S3 固有の最適化調査
│   └── archive/             経緯文書（設計当時の調査・検討。現役の仕様ではない）
│       ├── DESIGN_HISTORY.md    廃案・訂正・方針変更の経緯の集約
│       ├── PROGRESS.md          開発進捗ログ（何がどこまで検証済みか）
│       ├── REIMPL_PLAN.md       TWR 層の課題一覧（R1〜R12）
│       ├── CRITICAL_REVIEW.md   移植元コードの問題点の詳細分析
│       ├── REVIEW_2026-08-21.md 実機投入前の最終レビュー
│       ├── MATH_AUDIT_2026-08-21.md  行列計算の残存箇所の監査とスカラー化の設計根拠
│       └── SURVEY_*.md          事前調査資料
│
├── assets/                  全体図・製品写真・公式ピンマップ・SNS カード
│
├── boards/                  ホストボードのピン定義（WAKEUP などの未確認の信号は各ファイルに記載）
│   ├── stamps3.h            M5StampS3A（アンカー・タグ単体構成に共通）
│   ├── stamps3mini.h        Stamp-S3 Mini DIP（FPC 直結）
│   └── stampfly.h           StampFly 搭載時のタグ（M5StampS3A 背面の 12P FPC 経由）
│
├── components/
│   ├── qm33120w_sdk/        Qorvo 提供の QM33120W チップドライバ SDK（ファイル名には旧称 DW3720 が残る）
│   ├── uwb_port/            ESP-IDF 向けプラットフォーム抽象層（SPI/GPIO/IRQ/時刻/排他）
│   ├── uwb_qm33120/         C++ ラッパ（初期化・PHY 設定・SS/DS-TWR・遅延プリセット）
│   ├── uwb_ranging/         アンカー登録テーブル / スケジューラ / 測位パイプライン
│   ├── uwb_cfgstore/        NVS 永続化 + シリアルコンソール
│   ├── uwb_survey/          アンカー座標の自動測量（MDS + Gauss-Newton + ゲージ固定）
│   ├── uwb_loc/             測位ソルバ（Lv0 / Lv2 / EKF）
│   ├── uwb_math/            uwb_loc・uwb_survey が使う小次元線形代数（ESP-IDF 非依存、C99）
│   ├── uwb_net/             Wi-Fi ブラウザダッシュボード + 無線コンソール（HTTP/WebSocket/TCP/UDP集約）
│   └── uwb_status_led/      内蔵 WS2812/SK6812 LED によるハートビート表示
│
├── firmware/
│   ├── probe/               主に使う: SPI 疎通確認（Device ID を読む）
│   ├── devtest/             フレーム送受信の疎通確認（sender / receiver）
│   ├── twr/                 主に使う: 1 対 1 の測距評価（ロール・方式を Kconfig で切替）
│   ├── anchor/              主に使う: 本番用アンカー（常時レスポンダ。アドレスを Kconfig で設定）
│   ├── tag/                 主に使う: 本番用タグ（測距 → 測位 → JSON Lines 出力）
│   └── soltest/             ソルバの実機ベンチ（UWB ハード不要）
│
├── tests/
│   ├── Makefile             host/*/Makefile を自動検出して一括実行（`make test strict float`）
│   └── host/
│       ├── loc/              測位ソルバのホスト検証（`make test`、247件 + 新旧比較の退行テスト591,199件）
│       ├── math/              線形代数（uwb_math）のホスト検証（`make test`、10,781件）
│       ├── pipeline/          測位パイプラインのホスト検証（実機不要、`make test`、200件）
│       ├── responder_fsm/     アンカー応答の状態遷移（uwb::decide()）のホスト検証（`make test`、41件）
│       └── survey/            自動測量の計算のホスト検証（`make test`、561件）
│
├── hardware/
│   ├── README.md              作る・注文する（ケースの印刷と変換基板の注文の入口）
│   ├── anchor_case/           アンカー・タグ兼用ケース（Stamp-S3 Mini DIP + S017-F 用）。STL・STEP・3MF
│   └── stampfly_uwb_adapter/  StampFly 搭載タグ用の変換基板（M5StampS3A 背面 12P FPC ⇔ S017）。KiCad 一式、発注用データと手順（ORDERING.md）、3D モデル
│
├── tools/
│   ├── README.md            ベンチとスクリプトの置き場（テストは tests/ 側）
│   ├── bench_loc/           測位ソルバのマイクロベンチマーク（`make bench`）
│   ├── docs_check/          文書とコードの整合チェック（リンク切れ・削除済み文書への言及・Kconfig参照等。`python3 tools/docs_check/verify_docs.py`。CI から実行）
│   ├── manager/             機器管理ツール（ID・書き込み・アンカーの位置をブラウザの画面で扱う）
│   └── serial/              シリアルログ採取・集計スクリプト（capture / capture_reenum / twr_stats）
│
└── third_party/             上流リポジトリの参照クローン（gitignore 済み・ビルド対象外）
```

`docs/refs/`（ベンダ資料）と `third_party/` は `.gitignore` されています。
clone しただけの状態で全ファームがビルドできます。

### 依存関係

```
firmware/tag ──┬─ uwb_ranging ─┬─ uwb_loc          （ハード非依存。PC でもビルドできる）
               │               └─ uwb_qm33120 ── uwb_port ── qm33120w_sdk ── ESP-IDF
               └─ boards/*.h
```

ハードウェア依存は **`components/uwb_port/` 1 枚に閉じています**。
`uwb_ranging` の測位側と `uwb_loc` は ESP-IDF に一切依存せず、
`tests/host/pipeline` でそのまま PC 上でビルド・検証できます。

---

<a id="progress"></a>

## 進捗と計画

| | |
|---|---|
| **ドキュメント索引** | **[`docs/README.md`](README.md)** |
| 現在地・次の一手 | [`docs/HANDOFF.md`](HANDOFF.md) |
| 進捗ログ | [`docs/archive/PROGRESS.md`](archive/PROGRESS.md) |
| 全体設計・フェーズ計画 | [`docs/PLAN.md`](PLAN.md) |
| 既知の課題（経緯） | [`docs/archive/REIMPL_PLAN.md`](archive/REIMPL_PLAN.md) / [`docs/archive/CRITICAL_REVIEW.md`](archive/CRITICAL_REVIEW.md) |
| 最終レビュー（実機投入前） | [archive/REVIEW_2026-08-21.md](archive/REVIEW_2026-08-21.md) |
