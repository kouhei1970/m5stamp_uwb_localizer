# m5stamp_uwb_localizer

![m5stamp_uwb_localizer](assets/social_card.png)

**M5Stamp UWB Module (QM33120W)**（通称 **M5Stamp UWB**）を **ESP32-S3** から
**ESP-IDF** で使い、**屋内の 3 次元位置**を求めて JSON Lines で出力するスタックです。
タグ 1 台 + アンカー 4 台以上で動きます。実機での検証状況は
[`docs/HANDOFF.md`](docs/HANDOFF.md) §1 にまとめています。

> **これは M5Stack 公式のリポジトリではありません。**
> 公式の Arduino ライブラリは [`m5stack/M5Stamp-UWB`](https://github.com/m5stack/M5Stamp-UWB) です。
> → [このリポジトリの位置づけ](#このリポジトリの位置づけ)

---

## 📖 どこから読むか

ドキュメントは現役 20 本（+ 経緯を記録した archive 11 本）あります。**全部読む必要はありません。**
下から自分に合う入口を選んでください。索引は **[`docs/README.md`](docs/README.md)**。

| あなたは | 入口 | その次 |
|---|---|---|
| 🔰 **UWB を知らない。原理から勉強したい** | **[`docs/UWB_PRIMER.md`](docs/UWB_PRIMER.md)**<br>なぜ電波で cm が測れるのか | [`UWB_ALGORITHMS.md`](docs/UWB_ALGORITHMS.md)（測位の数理） |
| 🔧 **買った。動かしたい** | **[`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md)**<br>BOM から測位までの完全手順 | [`EXPERIMENT_PLAN.md`](docs/EXPERIMENT_PLAN.md)（進める順序） |
| ⚡ **とにかく書き込んで試したい** | **[`docs/PREBUILT_BINARIES.md`](docs/PREBUILT_BINARIES.md)**<br>ESP-IDF を入れずに書き込む | [`GETTING_STARTED.md`](docs/GETTING_STARTED.md)（最初の関門） |
| 🚁 **StampFly に載せたい** | **[`hardware/stampfly_uwb_adapter/`](hardware/stampfly_uwb_adapter/README.md)**<br>専用変換基板（下の「StampFly に UWB を載せる」も） | [`WIRING.md` §4](docs/WIRING.md)（背面コネクタの後付けと配線） |
| 🛠 **中身を読みたい・改造したい** | **[`docs/PLAN.md`](docs/PLAN.md)**<br>全体設計と方針 | [`REIMPL_PLAN.md`](docs/archive/REIMPL_PLAN.md)（なぜこの実装か。経緯） |
**略語や単位（UUS / DTU）で混乱したら [`docs/GLOSSARY.md`](docs/GLOSSARY.md)。**

---

## 何ができるか

| 機能 | 状態 |
|---|---|
| **SS-TWR / DS-TWR による 2 点間の測距** | **実機確認済み**（2026-08-29〜31、タグ 1 + アンカー 1・約 1m。SS-TWR 99.95% / DS-TWR 99.5〜99.6%〈Wi-Fi 併用時 99.3〜99.4%〉） |
| **アンカー 4 台以上での 3D 測位**（台数は登録テーブルの長さで決まる。上限 8） | **実機確認済み**（2026-09-04〜05、アンカー4台・周期35ms・各アンカー成功率99.6〜100%。詳細は [`docs/HANDOFF.md`](docs/HANDOFF.md) §1） |
| 測位ソルバ 3 段（Lv0 閉形式三辺測量 / **Lv2 Beck 厳密解 + Huber ロバスト化** / Lv3 EKF〈拡張カルマンフィルタ〉） | 実装済み |
| **外れ値アンカーの自動棄却**（Huber / χ² ゲート） | 実装済み |
| 欠測・タイムアウトへの耐性（有効測距 4 件以上あれば解く） | 実装済み |
| 同一平面配置の検出と 2D フォールバック | 実装済み |
| **JSON Lines 出力**（測距値・位置・GDOP〈アンカー配置の良し悪しによる精度低下係数〉・残差・棄却情報・周期時間） | 実装済み |
| アンテナ遅延の補正（値はアンカーごとに設定） | 実装済み（**校正手順は手動**） |
| **シリアルコンソールによる実行時設定**（アンカーのアドレス・座標を NVS〈ESP32 の不揮発設定ストレージ〉に保存。再ビルド不要） | **実機確認済み**（Wi-Fi 設定`wifi set/show`は2026-08-31、アンカー座標・アドレスの設定`anchor set`/`addr set`+NVS保存は2026-09-02・09-04） |
| **IRQ 駆動**（アンカー側。既定で有効） | **実機確認済み**（2026-08-30、ポーリングと同等の成功率）・**既定で有効**（`UWB_ENABLE_IRQ` default y）。[`docs/IRQ_POLICY.md`](docs/IRQ_POLICY.md) |
| **TWR 遅延プリセットと版不一致の自動検出** | 実装済み（[`docs/TIMING_PRESETS.md`](docs/TIMING_PRESETS.md)） |
| **Wi-Fi ブラウザダッシュボード + 無線コンソール**（HTTP/WebSocket、TCP コンソール） | 実装済み（実機確認: UWB 測距への悪影響なし・ブラウザ実表示・**PC を繋がない給電のみ運用（充電器/モバイルバッテリ）**も確認済み〈2026-08-31〉。[`docs/NET_DASHBOARD.md`](docs/NET_DASHBOARD.md)） |
| ch9 PLL〈搬送波を作る位相同期回路〉再校正 / NLOS〈見通し外〉判定 | **未実装**（[§既知の制約](docs/GETTING_STARTED.md#limitations)） |

---

## すぐ試す

### A. ビルド済みバイナリを使う（ESP-IDF 不要）

GitHub Actions がビルドした**そのまま書き込めるバイナリ**が
[Releases](https://github.com/kouhei1970/m5stamp_uwb_localizer/releases) に
次の2つの zip として置いてあります（中身はどちらも variant 名のサブフォルダで、
各フォルダに `merged-firmware.bin`・書き込み手順の `README.md`・ライセンス
（`LICENSE` / `THIRD_PARTY_LICENSES.md` / `LICENSES/`）が入っています）。

| zip | 中のサブフォルダ | 用途 |
|---|---|---|
| `1-positioning-M5StampS3A-tag-and-anchor.zip` | `tag-stamps3-ds/`、`anchor-stamps3-ds/` | 普通に測位する（タグ1台 + アンカー N 台） |
| `2-wiring-check-probe-M5StampS3A.zip` | `probe-stamps3/` | 配線した後、UWB モジュールと通信できるか確認する |

**まず `2-wiring-check-probe-M5StampS3A.zip` の `probe-stamps3/merged-firmware.bin`
で配線を疎通確認し**、合格したら `1-positioning-M5StampS3A-tag-and-anchor.zip` の中の
**タグには `tag-stamps3-ds/merged-firmware.bin`**、**アンカー全台には
`anchor-stamps3-ds/merged-firmware.bin`（全台同じ内容でよい）**を書き込みます。

```sh
# 例: タグに書き込む場合（latest は Releases の最新タグを指す）
curl -LO https://github.com/kouhei1970/m5stamp_uwb_localizer/releases/latest/download/1-positioning-M5StampS3A-tag-and-anchor.zip
unzip 1-positioning-M5StampS3A-tag-and-anchor.zip
esptool.py --chip esp32s3 -p /dev/cu.usbmodemXXXX write_flash 0x0 tag-stamps3-ds/merged-firmware.bin
```

ブラウザからでも書けます（<https://espressif.github.io/esptool-js/> でオフセット `0x0`）。

**書き込んだだけでは終わりません。** 書き込み後、シリアルコンソール（115200bps）で
それぞれ最低限これだけ設定してください（詳細は下記リンク先）。

- アンカー: `addr set <アドレス>` → `save`（1台ずつ重複しないアドレスに変える）
- タグ: `anchor set <idx> <addr> <x> <y> <z>` → `save` でアンカー座標を登録し、
  `wifi set <SSID> <パスワード>` で Wi-Fi を設定するとブラウザのダッシュボードが使えます

書き込みから設定・ダッシュボード表示までの手順の全体は
[`docs/PREBUILT_BINARIES.md`](docs/PREBUILT_BINARIES.md) の「一気通貫の手順」を
参照してください。

> **⚠ 実機確認済みのピン定義は M5StampS3A（`boards/stamps3.h`）のみ**です
> （SPI 4 本・RST・IRQ まで実機確認済み。WAKEUP は未検証の暫定値）。
> 配線が [`docs/GETTING_STARTED.md` §3](docs/GETTING_STARTED.md#wiring) と違えば動きません。

配布 zip には Qorvo ライセンスの条件（Qorvo 製 IC 限定）が適用されます →
[`docs/PREBUILT_BINARIES.md`](docs/PREBUILT_BINARIES.md)

### B. 自分でビルドする（5 分）

**実機がなくてもここまでできます。**

> **ESP-IDF を入れずに試したい場合**は、GitHub Actions がビルドした
> **そのまま書き込めるバイナリ**が [Releases](https://github.com/kouhei1970/m5stamp_uwb_localizer/releases)
> にあります。→ [`docs/PREBUILT_BINARIES.md`](docs/PREBUILT_BINARIES.md)
> （ただし実機確認済みのピン定義は M5StampS3A 用のみ。配線が本書と違うと動きません）

```sh
# 1) ESP-IDF v5.5.2（未導入なら）
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.2 --recursive https://github.com/espressif/esp-idf.git
cd ~/esp/esp-idf && ./install.sh esp32s3

# 2) 環境変数（ターミナルを開くたびに必要）
. ~/esp/esp-idf/export.sh

# 3) このリポジトリ
git clone https://github.com/kouhei1970/m5stamp_uwb_localizer.git
cd m5stamp_uwb_localizer

# 4) 測位計算が正しく動くことを PC 上で確認（ESP-IDF 不要）
cd tests/host/pipeline && make test
#    → "=== 200 件中 0 件失敗 ===" が出れば OK
cd ../..

# 5) 疎通確認ファームをビルド
cd firmware/probe
idf.py set-target esp32s3
idf.py build
```

**実機がある場合**は、配線を済ませてから（**必ず
[§3.1 向きの確定](docs/GETTING_STARTED.md#orientation) を先に**）:

```sh
ls /dev/cu.usbmodem*                                  # macOS。Linux は /dev/ttyACM*
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

期待される出力:

```
I (xxx) uwb_probe: L1: raw DEV_ID = 0xDECA0314 (expect 0xDECA0314) -> PASS
I (xxx) uwb_probe: L2: dwt_probe + dwt_readdevid = 0xDECA0314 (expect 0xDECA0314) -> PASS
...（L3〜L11 の各検査が PASS / FAIL / SKIP を出力）
I (xxx) uwb_probe: === PROBE SUMMARY L1=PASS L2=PASS L3=PASS L4=PASS(RSTn ok) L5=PASS(irq=active) L6=PASS(0/1000 bad) L7=rec L8=PASS L9=rec L10=SKIP L11=rec(dgc=OTP) ===
```

**`0xDECA0314` が読めれば最初の関門は突破**です。
読めないときの切り分けは
[`docs/GETTING_STARTED.md` §4.3](docs/GETTING_STARTED.md#probe-troubleshoot)。

**→ ここから先の完全な手順は [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md) へ。**
配線・5 台への書き込み・座標入力・測位・アンテナ遅延の校正まで通しで書いてあります。
測位まで動いたら、USB を挿さずに Wi-Fi 経由でブラウザから見ることもできます。
入口は [`docs/GETTING_STARTED.md` §8.7](docs/GETTING_STARTED.md#net-dashboard)、
完全版は [`docs/NET_DASHBOARD.md`](docs/NET_DASHBOARD.md) です。

---

## 必要なもの

### ハードウェア（標準構成: タグ 1 + アンカー 5、据置機）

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
（**`probe` 合格、測位は未確認**）→ [`docs/STAMPS3_MINI_DIP.md`](docs/STAMPS3_MINI_DIP.md)。

無印 `S017` しか無い場合や変換基板が手元に無い場合は、1.27mm ピッチの
キャステレーションホールへ直付けする代替経路もあります → [`docs/WIRING.md`](docs/WIRING.md) §0.1。

ID の割り振りとファームの書き込みを画面で行う
[機器管理ツール](tools/manager/README.md)もあります（アンカー = Stamp-S3 Mini DIP、タグ = StampFly 用。実機未確認）。

#### Stamp-S3 Mini DIP と UWB モジュールのつなぎ方

![Stamp-S3 Mini DIP と M5Stamp UWB Module with FPC のケーブル接続図](assets/wiring_stamps3mini_fpc.png)

**向きを間違えると基板が壊れます。** 図の A〜E をテスターで確かめてから通電してください。
詳しい手順は [`docs/STAMPS3_MINI_DIP.md` §4](docs/STAMPS3_MINI_DIP.md#direction) にあります。

### 工具・材料

**BreakOut への 2.54mm ピンヘッダの半田付け**（通常のはんだごて・はんだで可。
モジュール側の微細な半田付けが無くなったため、AWG30 相当の細線・1.6mm 以下の
こて先・フラックス・拡大鏡は**不要**になった）、**テスター（FPC の向きの確定に必須）**、
**巻尺（アンカー座標の実測用）**、USB-C ケーブル。

> 半田パッドへ直付けする代替経路（[`docs/WIRING.md`](docs/WIRING.md) §0.1 経路B）を選ぶ場合は、
> AWG30 相当の細線・1.6mm 以下のこて先・フラックス・拡大鏡が別途必要です
> （同文書 §4.1〜§4.3）。

> 詳細な BOM は [`docs/GETTING_STARTED.md` §1](docs/GETTING_STARTED.md#bom)。

### ソフトウェア

**ESP-IDF v5.5.2**

---

## ディレクトリ構成

```
m5stamp_uwb_localizer/
├── README.md                このファイル
├── LICENSE                  リポジトリ既定のライセンス（MIT）
├── THIRD_PARTY_LICENSES.md  ライセンス構成の詳細
│
├── docs/
│   ├── README.md            ★ ドキュメント索引（ここから探す）
│   ├── GETTING_STARTED.md   ★ 買ってから測位が出るまでの完全手順（Phase 1 の SPI 疎通受入確認を含む）
│   ├── NET_DASHBOARD.md     Wi-Fi ダッシュボード・無線コンソール（uwb_net）の使い方
│   ├── EXPERIMENT_PLAN.md   ★ 実機到着後の実験計画とフラグ有効化の順序
│   ├── UWB_PRIMER.md        ★ UWB 入門（なぜ電波で cm が測れるのか）
│   ├── UWB_ALGORITHMS.md    測位アルゴリズムの導出（上流からの移植・改訂版）
│   ├── GLOSSARY.md          用語集（略語の正式名称と意味。UUS / DTU / 実µs の単位リファレンスも含む）
│   ├── WIRING.md            配線の手順。4つの接続経路とピン対応・向きの確定
│   ├── STAMPS3_MINI_DIP.md  Stamp-S3 Mini DIP に FPC 直結して使う手順（probe 合格、測位は未確認）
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
├── assets/                  製品写真・公式ピンマップ・SNS カード
│
├── boards/                  ホストボードのピン定義（※ 暫定値。実配線で要検証）
│   ├── stamps3.h            M5StampS3A（アンカー・タグ単体構成に共通）
│   ├── stamps3mini.h        Stamp-S3 Mini DIP（FPC 直結。probe 合格、測位は未確認）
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
│   ├── probe/               ★ SPI 疎通確認（Device ID を読む）
│   ├── devtest/             フレーム送受信の疎通確認（sender / receiver）
│   ├── twr/                 ★ 1 対 1 の測距評価（ロール・方式を Kconfig で切替）
│   ├── anchor/              ★ 本番用アンカー（常時レスポンダ。アドレスを Kconfig で設定）
│   ├── tag/                 ★ 本番用タグ（測距 → 測位 → JSON Lines 出力）
│   └── soltest/             ソルバの実機ベンチ（UWB ハード不要）
│
├── tests/
│   ├── Makefile             host/*/Makefile を自動検出して一括実行（`make test strict float`）
│   └── host/
│       ├── loc/              測位ソルバのホスト検証（`make test`、77件 + 新旧比較の退行テスト591,199件）
│       ├── math/              線形代数（uwb_math）のホスト検証（`make test`、10,781件）
│       ├── pipeline/          測位パイプラインのホスト検証（実機不要、`make test`、200件）
│       ├── responder_fsm/     アンカー応答の状態遷移（uwb::decide()）のホスト検証（`make test`、41件）
│       └── survey/            自動測量の計算のホスト検証（`make test`、561件）
│
├── hardware/
│   └── stampfly_uwb_adapter/  StampFly 搭載タグ用の変換基板（M5StampS3A 背面 12P FPC ⇔ S017）。KiCad 一式と JLCPCB 発注用データ。rev1.1 は未製造
│
├── tools/
│   ├── README.md            ベンチとスクリプトの置き場（テストは tests/ 側）
│   ├── bench_loc/           測位ソルバのマイクロベンチマーク（`make bench`）
│   ├── docs_check/          文書とコードの整合チェック（リンク切れ・削除済み文書への言及・Kconfig参照等。`python3 tools/docs_check/verify_docs.py`。CI から実行）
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

## 主なハードウェア仕様（M5Stamp UWB Module (QM33120W) 系）

| 項目 | 値 |
|---|---|
| チップ | Qorvo **QM33120W**（DW3000 系。旧 Decawave コードネーム DW3720。Device ID `0xDECA0314`） |
| ホスト I/F | **SPI 一択**（mode0 / MSB first、初期化 2MHz → 通常 16MHz、チップ上限 32MHz） |
| **電源** | **公式仕様 DC 3.3V。パッド 2 はチップ直結（動作 2.4〜3.6V、絶対最大定格 4.0V）。5V は不可（壊れます）** |
| 消費電流 | スリープ 75.9µA / アンカー動作 5.23mA / **タグ動作 58.0mA** @3.3V |
| チャネル | **ch9 固定**（中心周波数 7987.2MHz） |
| 接続 | **接続経路は4通り**（[`docs/WIRING.md`](docs/WIRING.md) §0.1）: ① 0.5mm 12P FPC（`S017-F` のみ）→ 変換基板で BreakOut へ　② 1.27mm キャステレーションホール 12 個（両方に対応）へ直付け　③ M5StampS3A 背面の 12P FPC（StampFly 搭載タグ用。専用の変換基板を [`hardware/stampfly_uwb_adapter/`](hardware/stampfly_uwb_adapter/README.md) に置いた）　④ Stamp-S3 Mini DIP に付属 FPC ケーブルで直結（`S017-F` のみ。[手順](docs/STAMPS3_MINI_DIP.md)、測距まで実機確認済み） |
| 外形 | 11.5 × 12.0 × 1.6mm（`S017`）/ × 2.8mm（`S017-F`） |

> **M5Stack の別製品「Unit UWB」(SKU U100) とは別物です。**
> あちらは UART + AT コマンド方式（DW1000 ベース）で、本リポジトリのコードは使えません。

詳細は [`docs/archive/SURVEY_m5stamp_uwb_module.md`](docs/archive/SURVEY_m5stamp_uwb_module.md)。

---

## StampFly に UWB を載せる（専用変換基板）

StampFly（M5StampS3A を搭載したマイクロドローン）をタグとして使うための変換基板を
[`hardware/stampfly_uwb_adapter/`](hardware/stampfly_uwb_adapter/README.md) に置いています。
**rev1.1 は設計まで終わった段階で、まだ製造も実機確認もしていません。**

### どんな基板か

- M5StampS3A 背面の 0.5mm 12P FPC コネクタ（J1）と UWB モジュール（`S017`）を、
  0.5mm 12P の FFC 1 本でつなぐ 18.0 × 14.7 mm の 2 層基板（厚さ 0.8 mm）です。
- M5StampS3A の上に約 10 mm のスペーサーを挟んで載せ、FFC は M5StampS3A の上端で
  180° 回り込ませて差します。`S017` のアンテナは USB-C 側に張り出します。
- `S017` は基板に半田付けします。変換基板側には 0.5mm 12P FPC コネクタ、
  3.3V のパスコン（22µF + 100nF）、CS の直列抵抗（1kΩ）を載せています。
- 電源は M5StampS3A の VDD_3V3 から取ります。BL_3V3 と VIN_5V は基板上で未接続です。
- **追加重量は約 1.4 g（1.3〜2.0 g）の見込み**で、StampFly 全備 37 g の約 3.8% です。
  モジュール 0.5 g、変換基板 0.5 g、コネクタ 2 個で約 0.2 g、スペーサーと両面テープで約 0.1 g などの計算値で、まだ実測していません
  （内訳は [`docs/STAMPFLY_INTEGRATION.md` §5.4](docs/STAMPFLY_INTEGRATION.md)）。
- 信号の割当は [`boards/stampfly.h`](boards/stampfly.h) のままなので、
  **ファームウェアの変更は要りません**（`CONFIG_UWB_TAG_BOARD_STAMPFLY=y` でビルド）。
- KiCad 7 のプロジェクト一式、回路図 PDF、JLCPCB の PCBA 発注用データ
  （ガーバー・BOM・CPL）が入っています。`S017` は JLCPCB で扱いがないため手半田です。

### 製作の経緯

1. **2026-08-22**: StampFly 搭載タグの接続を、GROVE 2 系統 4 本の構成から
   M5StampS3A 背面の 12P FPC に変更しました。SPI 4 本に加えて RSTn・IRQ・WAKEUP まで取れ、
   StampFly の飛行制御が使う GPIO や SPI バスと 1 本も重ならず、電源も 3.3V を直接取れるためです
   （[`docs/PLAN.md`](docs/PLAN.md)、[`docs/WIRING.md` §4](docs/WIRING.md)）。
2. **ところが、`S017-F` の FPC コネクタと M5StampS3A 背面 J1 では信号の並びが一致しません。**
   FFC で直結すると電源と信号がずれた位置に当たり、FFC がどちらの向きでも J1 の VIN_5V（5V）が
   モジュールのピン（VCC か SCK）に当たって壊れます。
   そこで、並びを入れ替えながらモジュールを固定する専用の変換基板を作ることにしました。
3. **2026-12-12**: rev1.0 を設計しました。KiCad の回路図・配置・配線をスクリプトで生成し、
   DRC はエラー 0・未接続 0 です。JLCPCB のエコノミー PCBA が 0.8〜1.6 mm 厚にしか
   対応しないため、当初の 0.6 mm から 0.8 mm に変えています。
4. **2026-12-13**: M5StampS3A 背面の実物写真で J1 の 1 番の位置を確かめ、機体への載せ方を決めました。
   変換基板を M5StampS3A の上に約 10 mm のスペーサーを挟んで置き、FFC を上端で 180° 回り込ませます。
   この載せ方では rev1.0 だとピンの並びが逆になるため、J2 のピン順を反転した rev1.1 にしました。
   スペーサーは、8 GHz の PCB アンテナを銅や金属から約 10 mm 離すという目安から決めています。

### StampFly に載せるまでの流れ

**StampFly 側に FPC コネクタを追加で半田付けする必要があります。**
M5StampS3A の背面には 12P FPC のフットプリントがありますが、出荷時はコネクタが付いていません。

1. **M5StampS3A 背面に 0.5mm 12P FPC コネクタを半田付けする。**
   部品は HDGC `0.5K-HX-12PWB`（LCSC C2919494）。0.5mm ピッチの手半田です。
   隣の 8P 版のフットプリントでは GPIO が 5 本しか取れないので、**必ず 12P 版を付けます**。
2. **コネクタの 1 番側をテスターで確かめる。** 端のパッドと M5StampS3A 側面の 5V パッド、
   3V3 パッドとの導通を見れば、VIN_5V 端と VDD_3V3 端が決まります。
3. **変換基板を発注し、届いたら `S017` を手半田する。** アンテナは基板の右端から約 3.4 mm
   張り出します。その下に金属や配線を置かないでください。
4. **変換基板を載せて FFC を通す。** M5StampS3A の表側に約 10 mm のスペーサーを貼って変換基板を載せ、
   J1 から出した FFC を M5StampS3A の下から上端へ回して、変換基板の J2 に上端側から差します。
5. **通電前に導通を確かめる。** M5StampS3A 側の 3V3 と GND が、`S017` のパッド 2（VCC）と
   パッド 1（GND）にそれぞれつながっていることを確認してから通電します。
6. **ファームを書き込む。** まず `firmware/probe` を StampFly 用
   （`CONFIG_UWB_PROBE_BOARD_STAMPFLY=y`）で動かして SPI の疎通を確認し、
   その後タグのファームを書き込みます。

詳しい手順と注意は [`docs/WIRING.md` §4](docs/WIRING.md)、
機体への組み込み（重量・電源・アンテナ位置・制御との統合）は
[`docs/STAMPFLY_INTEGRATION.md` §5](docs/STAMPFLY_INTEGRATION.md) にあります。

---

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
> 繋ぐ構成です（旧 GROVE 2系統4本の構成は廃案）。方針の詳細は [`docs/PLAN.md` §1](docs/PLAN.md)、
> 専用の変換基板は上の「StampFly に UWB を載せる」を参照。

---

## ライセンス

**このリポジトリは複数のライセンスが混在しています。**

| 対象 | ライセンス |
|---|---|
| 本リポジトリ独自のコード（`components/uwb_port/`, `components/uwb_ranging/`, `firmware/*` 等） | **MIT** — Copyright (c) 2026 Kouhei Ito |
| `components/qm33120w_sdk/`（Qorvo 提供 SDK の vendoring） | **LicenseRef-QORVO-2** |
| `components/uwb_loc/`（[uwb_localizer](https://github.com/kouhei1970/uwb_localizer) 由来） | **MIT** — Copyright (c) 2026 Kouhei Ito |
| `components/uwb_qm33120/`（[m5stack/M5Stamp-UWB](https://github.com/m5stack/M5Stamp-UWB) の Arduino ラッパを C++ へ移植） | **MIT** — Copyright (c) 2026 M5Stack Technology CO LTD |
| `assets/`（M5Stack 公式ドキュメントの製品写真・ピンマップ・回路図） | **MIT の対象外**。Copyright M5Stack Technology CO., LTD.、引用・参照目的で同梱（[`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md)） |

> ### ⚠️ `LicenseRef-QORVO-2` の重要な制約
>
> **一般的なパーミッシブライセンスではありません。**
> 条件 3 により、**Qorvo 製の集積回路（＝本モジュールが搭載する QM33120W（旧コードネーム DW3720）、
> またはそれを内蔵するモジュール）とともに使用する場合に限り**利用が許可されます。
> **他ベンダーのチップ向けに転用することはできません。**

全文と詳細は [`LICENSE`](LICENSE) と
[`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) を参照してください。

---

## 進捗と計画

| | |
|---|---|
| **ドキュメント索引** | **[`docs/README.md`](docs/README.md)** |
| 現在地・次の一手 | [`docs/HANDOFF.md`](docs/HANDOFF.md) |
| 進捗ログ | [`docs/archive/PROGRESS.md`](docs/archive/PROGRESS.md) |
| 全体設計・フェーズ計画 | [`docs/PLAN.md`](docs/PLAN.md) |
| 既知の課題（経緯） | [`docs/archive/REIMPL_PLAN.md`](docs/archive/REIMPL_PLAN.md) / [`docs/archive/CRITICAL_REVIEW.md`](docs/archive/CRITICAL_REVIEW.md) |
| 最終レビュー（実機投入前） | [docs/archive/REVIEW_2026-08-21.md](docs/archive/REVIEW_2026-08-21.md) |
