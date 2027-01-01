# 変換基板を注文する

StampFly に UWB モジュールを載せるための[変換基板](README.md) rev1.1 を、部品が付いた状態（PCBA）で注文する手順です。

> **先に 3 つだけ**
> - **rev1.0 のデータは使わない。** ケーブルの並びが逆になります。このフォルダのデータは rev1.1 です（基板の裏に `UWB-FPC v1.1` と入ります）。
> - **J2（ケーブルのコネクタ）の向きを、組み立て前に必ず見る。**（[手順 5](#check)）
> - **5 V が UWB モジュールに入ると壊れる。** 届いたら、通電する前に[導通を確かめる](#arrival)。

<a id="files"></a>

## 1. ファイルを保存する

それぞれのページの右上にある **Download raw file**（↓）で保存します。zip は展開しません。

| 何に使うか | ファイル | 中身 |
|---|---|---|
| 基板 | [`stampuwb_adapter_gerber_jlcpcb.zip`](jlcpcb/stampuwb_adapter_gerber_jlcpcb.zip) | ガーバー 8 枚（銅箔・レジスト・シルクの表裏、表のペースト、外形）とドリル |
| 部品表（BOM） | [`stampuwb_adapter_bom_jlcpcb.csv`](jlcpcb/stampuwb_adapter_bom_jlcpcb.csv) | C1・C2・J2・R1 の 4 部品 |
| 部品の位置（CPL） | [`stampuwb_adapter_cpl_jlcpcb.csv`](jlcpcb/stampuwb_adapter_cpl_jlcpcb.csv) | 同じ 4 部品の座標と回転 |

2026-12-13 に実際に注文し、StampFly で測位に成功した基板と同じデータです。

<a id="jlcpcb"></a>

## 2. JLCPCB で注文する

設定は 2026-12-13 に注文したときのものです。画面の言葉は、2027-01-01 に公開の見積もり画面で確かめました。
**表にない項目は、最初の値のまま**で構いません。

### 手順 1: 基板のデータを入れる

[JLCPCB の見積もり画面](https://cart.jlcpcb.com/quote)を開き、**Add gerber file** に zip を入れます。
`Layers` が `2`、`Dimensions` が `18 * 14.7 mm` 前後になれば、正しく読めています。

### 手順 2: 基板の設定を選ぶ

| 項目 | 選ぶもの | 注意 |
|---|---|---|
| Base Material | `FR-4` | |
| PCB Qty | `5` | 最小の枚数 |
| **PCB Thickness** | **`0.8mm`** | 最初は `1.6mm`。必ず変える |
| PCB Color | `Green` | |
| **Surface Finish** | **`HASL(with lead)`** | 最初は `OSP`。鉛を避けるなら `LeadFree HASL` |

### 手順 3: 部品の実装を足す

**PCB Assembly** のスイッチを入れて、次を選びます。

| 項目 | 選ぶもの | 注意 |
|---|---|---|
| **PCBA Type** | **`Economic`** | **下の注意を読む** |
| Assembly Side | `Top Side` | 部品は表だけ |
| PCBA Qty | `5` | |
| **Confirm Parts Placement** | **`Yes`** | 有料。組み立て前に、部品の位置を自分で確かめられる |
| Parts Selection | `By Customer (Self-Service)` | |

> **`Economic` が `Standard` に変わっていないか見てください。**
> 厚さを `0.8mm` にすると、表面処理が `OSP` の間は `Economic` が選べず、自動で `Standard` に変わります。
> 表面処理を `HASL` に変えても `Standard` のままなので、**もう一度 `Economic` を押します**（2027-01-01 に画面で確認）。

**NEXT** を押すと、サインインを求められます。

### 手順 4: 部品表と位置のファイルを入れる

ここからは 2026-12-13 の記録です。今の画面は確かめていません。

1. BOM と CPL の csv をそれぞれ入れて、次へ進む。
2. **4 部品とも見つかった**ことを確かめる。番号が下の表と同じなら正しく対応しています。

| 記号 | 部品 | 型番 | 番号（LCSC / JLCPCB） | JLCPCB の区分 |
|---|---|---|---|---|
| C1 | 22 µF 25 V X5R 0805 | Samsung `CL21A226MAQNNNE` | [C45783](https://www.lcsc.com/product-detail/C45783.html) | Basic |
| C2 | 100 nF 16 V X7R 0402 | Samsung `CL05B104KO5NNNC` | [C1525](https://www.lcsc.com/product-detail/C1525.html) | Basic |
| J2 | 0.5 mm 12 芯 FPC コネクタ、上接点 | HDGC `0.5K-AS-12PWB` | [C2911755](https://www.lcsc.com/product-detail/C2911755.html) | Extended（追加料金） |
| R1 | 1 kΩ 1 % 0402 | UNI-ROYAL `0402WGF1001TCE` | [C11702](https://www.lcsc.com/product-detail/C11702.html) | Basic |

UWB モジュール（U1）とはんだジャンパー（JP1）は、**工場では付けないので表に入っていません。**

<details>
<summary>在庫を見た日（在庫は毎日変わります。注文するときに画面で確かめてください）</summary>

| 番号 | LCSC の在庫 | 見た日 |
|---|---:|---|
| C45783 | 199,000 個 | 2027-01-01 |
| C2911755 | 590 個 | 2027-01-01 |
| C1525 | 約 603 万個 | 2026-12-31 時点のページ |
| C11702 | 約 339 万個 | 2026-12-29 時点のページ |

JLCPCB の実装用の在庫は LCSC と別の数です。どの部品も「販売終了」の表示はありませんでした。
**J2 が品切れのときは、似た部品に替えないでください。** 接点の面やパッドの形が違うと使えません。

</details>

<a id="check"></a>

### 手順 5: J2 の向きを確かめる

**Component Placements** の画面を、次の図と見比べます。

![J2 の差し込み口は左の縁を向き、1 番ピンは右下のシルク「1」の横にある](images/placement_check.png)

- J2 の**差し込み口が、左の縁（基板の外）を向いている**
- J2 の **1 番ピンの印が、シルクの「1」の横**にある
- C1・C2・R1 が、パッドの真ん中に載っている

CPL の J2 の回転は `270` です。画面で向きが違って見えたら、そのまま進めず、直すか問い合わせてください。
図が出ないときは、別のブラウザで開きます（3D 表示の WebGL が要ります）。

### 手順 6: 注文して、届いたメールに答える

1. カートで、基板が `0.8 Thickness`・`HASL(with lead)`、実装が `Economic PCBA`・`Assemble top side` になっているのを見てから支払う。
2. 「部品の位置を確かめてほしい」というメール（Please confirm parts placement）が届いたら、
   JLCPCB の **Order History** → **Confirm Parts Placement** で、もう一度上の図と見比べて答える。
   **72 時間以内に答えないと、そのまま製造に進みます**（注文のときに `Do not confirm automatically` を選べば待ってくれます）。

費用の目安: 2026-12-13 の見積もりは、基板と実装 5 枚で約 3,100 円、送料が別に約 2,000 円でした。今の値段は画面で確かめてください。

<a id="other"></a>

## 3. JLCPCB 以外の工場に出す

**ほかの工場で作った記録はまだありません。** 渡すものと伝えることは次のとおりです。

- ガーバー: [`stampuwb_adapter_gerber_jlcpcb.zip`](jlcpcb/stampuwb_adapter_gerber_jlcpcb.zip)（中身は一般的な形式で、JLCPCB 専用ではない）
- 部品表: [`stampuwb_adapter_bom_generic.csv`](other_pcba/stampuwb_adapter_bom_generic.csv)（メーカー名・型番・付けない部品の指示つき。英語）
- 部品の位置: [`stampuwb_adapter_cpl_jlcpcb.csv`](jlcpcb/stampuwb_adapter_cpl_jlcpcb.csv)

| 伝えること | 値 |
|---|---|
| 基板 | 18.0 × 14.7 mm、2 層、FR-4、**厚さ 0.8 mm**、銅箔 1 oz（35 µm） |
| 最小の線幅 / 間隔 | 0.2 mm / 0.15 mm |
| ビア | 穴 0.3 mm、外径 0.6 mm。特別な穴埋めは不要 |
| 表面処理 | HASL か ENIG |
| 実装 | 表だけ、4 部品。最小は 0402 |
| 付けない部品 | U1・JP1（ペーストも塗らない） |
| 座標 | 単位 mm。原点は、表から見た基板の左上。右が X の正、上が Y の正（このため Y は負の値） |
| 回転 | 反時計回りが正。0 度の基準は工場ごとに違うので、**J2 の向きは上の図を添えて確認を頼む** |

基板に位置合わせの目印（フィデューシャル）と、つかむための枠はありません。必要かどうかは工場に聞いてください。

<a id="buy"></a>

## 4. 別に買う物（工場では付かない）

1 機あたりの数です。

| 物 | 型番・大きさ | 数 | どこで買うか |
|---|---|---:|---|
| UWB モジュール | M5Stack `S017`（FPC コネクタの無いほう） | 1 | 電子部品の通販。例: [スイッチサイエンス](https://www.switch-science.com/products/11374)（2027-01-01 に在庫 100 以上） |
| StampFly 側のコネクタ（J1） | HDGC `0.5K-HX-12PWB`（[C2919494](https://www.lcsc.com/product-detail/C2919494.html)、上下両接点） | 1 | **LCSC**（5 個から。2027-01-01 に在庫 1,710 個） |
| 平らなケーブル（FFC / FPC） | 0.5 mm ピッチ 12 芯、長さ 約 4〜5 cm | 1 | 電子部品の通販。例: LCSC [C6575022](https://www.lcsc.com/product-detail/C6575022.html)（50 mm・同じ面に接点。**寸法で選んだ例で、この基板では試していない**） |
| スペーサー | 厚さ 約 10 mm、15 × 12 mm ほどの発泡材かバルサ | 1 | 模型店・ホームセンター |
| 薄い両面テープ | | 少し | |

- **J1 は JLCPCB の部品ページで買わないでください。** そこで買った部品は実装用に預けられ、手元には届きません。
- スペーサーにカーボン（CFRP）や金属は使いません。電波を遮ります。
- はんだ付けには、先の細いこて、フラックス、ルーペ、テスターが要ります。**J1 は 0.5 mm ピッチの手はんだ**で、この作業でいちばん難しい所です。

<a id="arrival"></a>

## 5. 届いたら

1. [手順 5 の図](#check)と見比べて、J2 の向きと 4 部品が付いていることを確かめる。
2. UWB モジュールと J1 をはんだ付けし、機体に載せる（[載せる手順](../../docs/WIRING.md#adapter-mount)）。
3. **USB も電池も外したまま、ケーブルをつないだ状態で**、テスターで次を確かめる。

| 測る 2 点（M5StampS3A — UWB モジュール） | 正しい | だめなとき |
|---|---|---|
| 3V3 — `3V3`（2 番） | ほぼ 0 Ω | つながっていない、またはケーブルが逆 |
| GND — `GND`（1 番） | ほぼ 0 Ω | 同上 |
| 5V — `CSn`（10 番） | 1 kΩ よりずっと大きい | **約 1 kΩ なら、ケーブルが逆。電源を入れない** |
| UWB モジュールの `3V3` — `GND` | 0 Ω に張り付かない | 短絡。はんだを見直す |

- ケーブルを逆に挿すと、5 V が J2 の 12 番（`CSn`）に来ます。R1（1 kΩ）が電流を減らしますが、**壊れないという保証ではありません。**
- この基板が合うのは、背面の 12 芯の端子に向かって（USB-C を下にして）左端が `G37`、右端が `5V` の **M5StampS3A** です。
  並びの違う Stamp-S3 の仲間にはつながないでください。
