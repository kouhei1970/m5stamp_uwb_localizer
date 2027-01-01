# Stamp-S3 Mini DIP で使う（FPC 直結）

M5Stack Stamp-S3 Mini DIP と M5Stamp UWB Module with FPC を付属の FPC ケーブル 1 本で直結し、UWB（Ultra-Wideband、超広帯域無線）で測位する手順です。
**アンカー 4 台をこの構成で作り、StampFly をタグにした測位まで動作しました**（2027-01-01。精度は未測定。[9 章](#status)）。
「タグ」は位置を測られる側の 1 台、「アンカー」は座標が分かっている固定局です。`S017-F` は M5Stamp UWB Module with FPC の型番です。
関連: [`GETTING_STARTED.md`](GETTING_STARTED.md) / [`WIRING.md`](WIRING.md#route-e) / [`boards/stamps3mini.h`](../boards/stamps3mini.h)

**はんだ付けは要りません。** 2 台あれば距離を、5 台あれば位置を測れます。上から順に進めてください。

| 段階 | すること | こうなったら次へ |
|---|---|---|
| 準備 | [部品をそろえる](#bom)、[ESP-IDF を入れる](GETTING_STARTED.md#setup) | `idf.py --version` が `v5.5.2` と出る |
| 1 台ずつ | [ケーブルの向きをテスターで確かめる](#direction) | 3 か所とも表のとおり |
| 1 台ずつ | [`probe` を書き込む](#acceptance) | `L1`〜`L6` が `PASS` |
| 2 台で | [`twr` で距離を測る](#twr) | 成功率 90 % 以上で、距離が出続ける |
| 5 台で | [アンカーとタグで位置を測る](#positioning) | `"ok":true` の位置が出続ける |

**5 台の段階の書き込み・番号（ID）・アンカーの位置は、[管理画面](../tools/manager/README.md)のボタンでもできます**（Mac 用）。
その前の `probe` と `twr` は、この文書のコマンドで書き込みます。

> 5 台すべてを Stamp-S3 Mini DIP にした測位は、まだ確かめていません。
> 確かめてあるのは、タグに StampFly（M5StampS3A）を使った組み合わせです（[9 章](#status)）。

---

<a id="conclusion"></a>

## 1. この組み合わせで使える理由と、間違えやすい製品

- **接続できます**（2 台の `probe` 合格と、アンカー 4 台の測位で確認。[9 章](#status)）。両コネクタのピン表と回路図を照合すると、FPC の 1〜12 番が同じ番号どうしで
  対応します。FPC は Flexible Printed Circuit（フレキシブル基板）の略で、ここでは薄い平形ケーブルを指します。
  変換基板も半田付けも要りません。
- **公式の対応表明ではありません。** `S017-F` の公式ページが接続先として名前を挙げているのは
  Stamp-C5 DIP だけで、Stamp-S3 / S3A の背面 FPC は非互換（接続すると恒久的に壊れる）としています。
  Stamp-S3 Mini DIP の名前は出てきません。本書の結論は、ピン表と回路図の照合と、[9 章](#status)の実機確認にもとづくものです。
- **製品名を取り違えないでください。**

| 製品 | この手順で使えるか |
|---|---|
| **Stamp-S3 Mini DIP**（SKU `S018-DIP`） | 対象 |
| Stamp-S3 Mini（DIP なし、SKU `S018`） | ピン配置は同じですが、FPC コネクタが半田付けされていません |
| Stamp-S3 / M5StampS3A | **FPC で直結しないでください。** 背面 FPC は並びが別です（[`WIRING.md` §4](WIRING.md)） |

- 「測位プログラム」は別のプログラムではなく、本リポジトリのタグ・アンカー用ファームウェアを
  この基板向けにビルドしたものです。
- 無線の通信手順と PHY（物理層の通信設定）は M5StampS3A 版と同じなので、Stamp-S3 Mini DIP と
  M5StampS3A をタグ・アンカーに混ぜて使えます（2027-01-01 に、タグが StampFly の M5StampS3A、
  アンカーが Stamp-S3 Mini DIP の組み合わせで確認）。

---

<a id="bom"></a>

## 2. 用意するもの

同時に使う台数は、タグ 1 台 + アンカー N 台です。3D 測位にはアンカーが 4 台以上、外れ値の棄却を効かせるには
5 台以上が必要です（2D 測位は 3 台から。[`GETTING_STARTED.md` §11.4](GETTING_STARTED.md#limitations)）。
下表の数量は 1 台あたりです。

| 品目 | 1 台あたり | 備考 |
|---|---:|---|
| Stamp-S3 Mini DIP（`S018-DIP`） | 1 | 付属の IPEX 接続 FPC アンテナは Wi-Fi 用です。Wi-Fi を使うなら必ず取り付けます |
| M5Stamp UWB Module with FPC（`S017-F`） | 1 | 付属の FPC ケーブル（印字 `0.5*12P*50MM 同面`）を使います |
| USB ケーブル（データ通信対応） | 1 | 書き込み・コンソール・給電 |

ほかに**テスター（導通）**が必要です（[4 章](#direction)）。PC 側の環境構築（ESP-IDF v5.5.2）は
[`GETTING_STARTED.md` §2](GETTING_STARTED.md#setup) のとおりです。
ESP-IDF は ESP32 用の開発環境で、`idf.py` はそのビルド・書き込みコマンドです。

---

<a id="pins"></a>

## 3. 接続表

| FPC | 信号 | Stamp-S3 Mini DIP | 備考 |
|----:|------|:----------:|---|
| 1, 2 | VCC_3V3 | **V3V3_EXT** | FPC 専用の 3.3V（[5 章](#power)） |
| 3 | DW_GP7 | **G38** | ファームウェアは読まない |
| 4 | DW_IRQ | **G21** | IRQ（Interrupt ReQuest、割り込み要求）。モジュール側に 10kΩ プルアップ |
| 5 | DW_WAKEUP | **G39** | JTAG（チップのデバッグ用端子の規格）の MTCK と兼用 |
| 6 | DW_RSTn | **G40** | JTAG の MTDO と兼用。モジュール側に 10kΩ プルアップ |
| 7, 11 | GND | **GND** | |
| 8 | DW_CDO (MISO) | **G41** | JTAG の MTDI と兼用 |
| 9 | DW_CDI (MOSI) | **G42** | JTAG の MTMS と兼用 |
| 10 | DW_CSn | **G43** | UART0 の TXD。基板上に 499Ω 直列（R3） |
| 12 | DW_CLK (SCK) | **G44** | UART0 の RXD |

ピンの定義は [`boards/stamps3mini.h`](../boards/stamps3mini.h) にあります。

- G43 / G44 は UART0（シリアル通信の端子）と兼用です。このためコンソール（文字でコマンドを打つ画面）は
  **USB だけ**を使います。
- 電源を入れた直後は、ESP32-S3 内蔵の起動プログラム（ROM ブート）のログが G43（= CS）に出ます。
  この間 SCK は変化しません。
- FPC の信号には strapping ピン（起動時のレベルで動作モードが決まるピン）が含まれません。
  回路図上は、Stamp-C5 で知られている起動時のリセット問題は起きない見込みです。

---

<a id="direction"></a>

## 4. ケーブルの向きと導通確認（通電前に必ず実施）

### 4.1 挿し方

![ケーブルの接続図。両方の挿入口を上に向け、ケーブルを山なりに渡す](../assets/wiring_stamps3mini_fpc.png)

図の A〜E は、[4.2](#direction) の導通確認で当てる場所です。

付属ケーブルは、両端の接点が同じ面に出ている「同面」タイプです。
`S017-F` と Stamp-C5 DIP の組み合わせについては、公式の図があります。

<https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/1269/S017_F_FPC_Warning_02.png>

Stamp-S3 Mini DIP は、1 番ピンの位置とケーブル挿入口の向きが Stamp-C5 DIP と同じなので、
同じ挿し方になる見込みです。

1. 2 枚の基板を、コネクタのある面を手前にし、**ケーブル挿入口をどちらも上に向けて**並べます。
   このとき 1 番はどちらの基板でも**右側**です。
2. コネクタの黒いロックレバー（挿入口と反対側）を起こします。固いときは無理に動かさず、
   実物でレバーの動く向きを確かめてください。
3. ケーブルを奥までまっすぐ差し込み、レバーを倒します。ケーブルの接点は、
   **モジュール側では下向き（基板側）**、**ホスト側では上向き（見える側）**です。
4. ケーブルは 2 枚の間を山なりに回します。軽く引いて抜けないことを確かめます。

**挿入口どうしを向かい合わせに置き、ケーブルを平らにまっすぐ渡してはいけません。**
この置き方では番号が逆順になります。

**裏返しに挿してはいけません。** 公式写真では、Stamp-S3 Mini DIP のコネクタは上下両面に接点が見えます。
裏返したケーブルでも導通するため、挿せたことは向きが正しい根拠になりません。
裏返すと番号が逆順（n 番が 13−n 番）につながり、次のように壊れる接続になります。

- ホストの 3.3V（2 番）がモジュールの GND（11 番）につながる
- ホストの 3.3V（1 番）がモジュールの CLK につながる
- ホストの GND（11 番）がモジュールの VCC につながる

### 4.2 導通確認

USB も電池も外して無通電にし、ケーブルを両方のコネクタに挿した状態で測ります。
モジュール側は側面の半田パッドに当て、**パッド横の白い文字（`GND`・`3V3`・`CLK`）で選びます。**
コネクタ面を手前、挿入口を上にすると、`3V3` は右の列、`CLK` は左の列の、それぞれ上から 2 番目です。
[`WIRING.md` §7.2](WIRING.md) の図はこの向きから見ると左右が逆になるので、ここでは使いません。
ホスト側は `GND` パッドと `RXD` テストパッド（= G44。`RX0` と読める写真もあります）に当てます。

| 測る 2 点（モジュール — Mini DIP） | 向きが正しい | 裏返し |
|---|---|---|
| `GND` — `GND` | **導通する** | 導通しない |
| `3V3` — `GND` | **導通しない** | 導通する |
| `CLK` — `RXD` テストパッド | **導通する** | 導通しない |

3 行とも「向きが正しい」の列に一致することを確かめてから通電します。
**1 行でも違えば通電せず**、ケーブルを挿し直して最初から測ります。

ブザーではなく抵抗レンジを使います。基板上のコンデンサのため、最初に低い値が出て徐々に上がることが
あります。ほぼ 0Ω のまま変わらない場合だけを「導通する」と判定します。

> **モジュールの `3V3` と Mini DIP の `3V3` パッドは、向きが正しくても導通しません。**
> FPC の 3.3V は `3V3` パッドとは別の電源だからです（[5 章](#power)）。
> [`WIRING.md` §2.2](WIRING.md) の確認方法は、この組み合わせには使えません。

---

<a id="power"></a>

## 5. 電源の注意

LDO（Low Dropout regulator）は、入力と出力の電圧差が小さくても使えるリニアレギュレータです。

| 電源の名前 | 供給元 | つながる先 |
|---|---|---|
| `V3V3_EXT` | LDO `U5`（SSP7615-33、最大 400 mA） | FPC の 1・2 番（UWB モジュール） |
| `VSYS_3V3` | `U2`（SGM6029） | `3V3` パッド |

- `U5` の入力は USB または電池（`VBAT`）で、TPS2116（電源切替 IC）の `U1` を通ります。
- **UWB モジュールをつないだ状態では、`3V3` パッドから給電しないでください。** USB か電池を使います。
  `3V3` パッドだけに給電すると ESP32-S3 は動きますが、モジュールには電源が入りません。
  電源の入っていないモジュールへ、信号線から電流が流れ込むおそれがあります。
- **電池運用では、電池電圧が約 3.5V を下回ると FPC の 3.3V が下がり始めます。**
  `U5` のドロップアウト電圧（入力と出力の差として最低限必要な電圧）が 100 mA で 200 mV あるためです
  （データシート V1.4）。モジュールの動作範囲は 2.4〜3.6V です。
- **モジュールに 5V を加えないでください**（[`WIRING.md` §5.1](WIRING.md)）。
- Wi-Fi のアンテナは、UWB モジュールのアンテナ禁止領域に入れないでください（[`WIRING.md` §5.2](WIRING.md)）。
- **FPC ケーブルは UWB アンテナから離してください。** `S017-F` は挿入口がアンテナ側を向いているので、
  ケーブルをアンテナ面に沿わせず、挿入口の近くから持ち上げて山なりに回します。
  測距性能への影響は組み立てた状態で確認します。

---

<a id="build"></a>

## 6. ビルドと書き込み

> **アンカー用とタグ用は、[管理画面](../tools/manager/README.md)からも書き込めます**（Mac 用。ESP-IDF は同じく必要）。
> 番号（ID）の割り振りと、書き込んだあとの確認も画面で行います。`probe`・`twr`・`devtest` は、次のコマンドを使います。

専用のスクリプト `tools/build_stamps3mini.sh` を使います。使い方は
`tools/build_stamps3mini.sh <app> [idf.py の引数]` で、`<app>` は
`probe` / `twr` / `devtest` / `tag` / `anchor` です。
出力先は `firmware/<app>/build_stamps3mini/` で、M5StampS3A 用のビルドとは混ざりません。

```sh
. ~/esp/esp-idf/export.sh          # ターミナルを開くたびに実行
ls /dev/cu.usbmodem*               # ポート名を確認（macOS。Linux は /dev/ttyACM*）
tools/build_stamps3mini.sh probe -p /dev/cu.usbmodemXXXX flash
```

> **書き込んだら、毎回 USB を抜き差ししてください**（電池を付けていれば電池も外します）。
> 書き込み直後に、起動ログが途中で切れて USB が応答しなくなることがあります（[8 章](#troubleshooting)）。
> 抜き差しのあとにログを見ます。以降のコマンドも同じで、`flash` の代わりに `monitor` を付けて実行します。

```sh
tools/build_stamps3mini.sh probe -p /dev/cu.usbmodemXXXX monitor
```

`monitor` を抜けるには `Ctrl-]` を押します。

> **M5StampS3A 用のバイナリをこの基板に書き込まないでください。逆も同様です。**
> G21 は M5StampS3A では LED への出力ですが、この基板では UWB の IRQ（モジュールの出力）に
> つながっているため、ホストとモジュールの両方が同じ線を駆動します。

**USB からの書き込みに失敗するとき**は、書き込みモードに手動で入れます。
USB を抜く（電池を付けていれば電池も外す） → `G0` を GND に短絡する → USB を挿す → 短絡を外す、の順です。
**ファームウェアの動作中に `G0` を GND へ短絡しないでください**（G0 は LED の出力です）。

LED の表示は次のとおりです。青色 LED（G0）の点滅の間隔で役割が分かります。
点滅は起動して動いていることだけを示し、測距の成否とは関係ありません。
赤色 LED は充電状態の表示です。

| ファームウェア | 青色 LED（点灯 / 消灯） |
|---|---|
| タグ（`tag`、`twr` のタグ役） | 250 ms / 250 ms |
| アンカー（`anchor`、`twr` のアンカー役） | 100 ms / 900 ms |
| `probe` / `devtest` | 50 ms / 950 ms |

---

<a id="acceptance"></a>

## 7. 受け入れの順番と合格基準

[4 章](#direction)の導通確認に合格してから、次の順で進めます。前の段階に合格するまで次へ進みません。

### 7.1 `probe`（SPI の疎通確認）

SPI は、マイコンとチップを 4 本の線（SCK・MOSI・MISO・CS）でつなぐ通信方式です。

```sh
tools/build_stamps3mini.sh probe -p /dev/cu.usbmodemXXXX flash
```

書き込んで USB を抜き差ししたあと、`flash` を `monitor` に替えて実行し、ログを見ます。
起動ログに `board=Stamp-S3 Mini DIP` が出て、Device ID（チップの識別番号）が `0xDECA0314` と読め、
総括行が次の形になれば合格です。

```
=== PROBE SUMMARY L1=PASS L2=PASS L3=PASS L4=PASS(RSTn ok) L5=PASS(irq=active) L6=PASS(0/1000 bad) L7=rec L8=PASS L9=rec L10=SKIP L11=rec(dgc=...) ===
```

| 項目 | 内容 | 確かめられる線 |
|---|---|---|
| L1・L2 | Device ID の読み出し | 電源、GND、SCK、MOSI、MISO、CS |
| L3 | レジスタの書き込みと読み戻し | SPI の書き込み側 |
| L4 | RSTn でリセットできるか | RSTn（G40） |
| L5 | 初期化と割り込みの自己診断。`irq=active` であること | IRQ（G21） |
| L6 | 16 MHz で 1,000 回読み出して不一致 0 件 | 高速時の SPI |
| L8 | 送信の動作確認 | — |
| L7・L9・L11 | 記録のみ（`rec`。合否判定なし） | — |
| L10 | **既定では SKIP** | WAKEUP（G39）は確かめられない |

総括行は起動時に 1 回だけ出ます。見逃したら `monitor` で `Ctrl-T`、`Ctrl-R` の順に押してリセットします。
総括行のあとは 1 秒ごとに Device ID を読み続けます。1 分ほど観察し、`cumulative bad=0/回数` の左側が 0 のままであることを
確認してください。

<a id="twr"></a>

### 7.2 `twr`（1 対 1 の測距）

2 台をタグ役とアンカー役にします。TWR（Two-Way Ranging、双方向測距）の方式は、本番と同じ
DS-TWR（Double-Sided TWR、両側二方向測距）にします。`twr` の既定はタグ役・SS-TWR（Single-Sided TWR、片側二方向測距）なので、
役割と方式を設定ファイルで指定します。コマンドはリポジトリの一番上のディレクトリで実行します。

```sh
printf 'CONFIG_UWB_TWR_METHOD_DS=y\n' > /tmp/twr_tag.defaults
printf 'CONFIG_UWB_TWR_METHOD_DS=y\nCONFIG_UWB_TWR_ROLE_ANCHOR=y\n' > /tmp/twr_anchor.defaults

# アンカー役の基板を接続して
BUILD_DIR=build_stamps3mini_anchor EXTRA_DEFAULTS=/tmp/twr_anchor.defaults \
  tools/build_stamps3mini.sh twr -p /dev/cu.usbmodemAAAA flash

# タグ役の基板を接続して
BUILD_DIR=build_stamps3mini_tag EXTRA_DEFAULTS=/tmp/twr_tag.defaults \
  tools/build_stamps3mini.sh twr -p /dev/cu.usbmodemBBBB flash
```

`EXTRA_DEFAULTS` は、そのビルドディレクトリに `sdkconfig`（ビルド設定のファイル）がまだ無いときだけ
反映されます。設定を変えるときは、`firmware/twr/` の下の該当するビルドディレクトリを削除してください。

見通しのある 1〜2 m の距離に置きます。合格の目安は、タグ役のログの `DS_RANGE_STAT` 行で
`rate=` が 90% 以上、`std_mm=`（距離のばらつき、単位 mm）が 50 以下で安定することです。
`mean_mm` が実距離から数十 cm ずれるのは、アンテナ遅延が未校正のためです
（[`GETTING_STARTED.md` §9](GETTING_STARTED.md#antenna-delay)）。

<a id="positioning"></a>

### 7.3 アンカーとタグで測位

書き込み方は 2 通りあります。どちらか一方だけで進められます。

- **画面で行う（Mac）:** [管理画面の使い方](../tools/manager/README.md)。1 台ずつつなぎ、ボタンで書き込み、番号、位置の登録まで進めます。
  終わったら、この節の最後の合格基準を確かめます。
- **コマンドで行う:** 以下の手順です。

アンカー用は全台に同じものを書き込みます。

```sh
tools/build_stamps3mini.sh anchor -p /dev/cu.usbmodemXXXX flash
tools/build_stamps3mini.sh tag    -p /dev/cu.usbmodemXXXX flash   # タグにする 1 台
```

アンカーは 1 台ずつ、コンソールで別のアドレス（`0x0002`、`0x0003`、…）を設定します。

```
uwb-anchor> addr set 0x0003
uwb-anchor> save
uwb-anchor> reboot
```

画面では、アンカーは「A + ID の 4 桁」で呼びます（ID `0x0003` なら `A0003`。測位の画面と管理画面で共通）。基板にもこの名前を書いたラベルを貼ります。

タグのコンソールで、巻尺で測ったアンカー座標を登録します（下は 4 台の例。座標は実測値に置き換えます）。

```
uwb-tag> output off
uwb-tag> anchor count 4
uwb-tag> anchor set 0 0x0002 0.000 0.000 2.400
uwb-tag> anchor set 1 0x0003 3.000 0.000 0.500
uwb-tag> anchor set 2 0x0004 3.000 3.000 2.400
uwb-tag> anchor set 3 0x0005 0.000 3.000 0.500
uwb-tag> anchor list
uwb-tag> save
uwb-tag> output on
```

アンカーの置き方は [`ANCHOR_PLACEMENT.md`](ANCHOR_PLACEMENT.md)、各コマンドの説明は
[`GETTING_STARTED.md` §6.2](GETTING_STARTED.md#anchors5-console)・[§7](GETTING_STARTED.md#survey)・
[§8](GETTING_STARTED.md#run-tag) にあります。ブラウザで表示する場合は
[§8.7](GETTING_STARTED.md#net-dashboard) の `wifi set` を使います（IPEX の FPC アンテナを取り付けておくこと）。

合格基準は、JSON（1 行 1 件の測位データ）の `"type":"fix"` の行で `"ok":true`・`"ambiguous":false` が続き、
全アンカーが `"ok":true` で、位置が巻尺の実測と大きく食い違わないことです。

<a id="case-tag"></a>

### 7.4 ケースに入れてタグとして使う

[アンカーケース](../hardware/anchor_case/README.md)に入れた基板を、持ち運べるタグにする手順です。
**この基板をタグにした 4 台のアンカーとの測位は、まだ実機で確認していません**（[9 章](#status)）。

1. **用意する**
   - 導通確認（[4 章](#direction)）を済ませた Stamp-S3 Mini DIP + `S017-F` 1 組
   - Mini DIP 付属の貼り付け型 Wi-Fi アンテナ（スマートフォンで見るために必要）
   - 設置して座標を測ったアンカー 4 台以上。**アンカー 4 台のうち 1 台をタグに回すと 3 台になり、3 次元測位ができません**
   - ケース、USB ケーブル、USB の電源

2. **タグのファームウェアを書き込む**（[機器管理ツール](../tools/manager/README.md)を使う方法）
   - アンカーとして登録してある基板なら、先に詳細の「その他」→「登録を消す」を押します。
   - 「ファーム」の画面で、タグ（Mini DIP）用を「作り直す」で作ります（ESP-IDF が必要。作成済みなら不要）。
   - 基板を USB でつなぎ、**タグ（Mini DIP）**の絵を選んで登録し、「書き込む」を押します。途中の案内で USB を抜き差しします。
   - 画面を使わない場合は、書き込みも次の位置の登録も [7.3](#positioning) のコマンドで行います。

3. **アンカーの位置をタグに書き込む**
   - 「配置」の画面で、使うアンカー全部の座標を入れて保存します。
   - タグを USB でつないだまま「タグに位置を書き込む」を押します。位置はタグごとに書き込みます。
     アンカーを動かしたら、使うタグに書き直します。

4. **ケースに入れる** — [組み立ての手順](../hardware/anchor_case/README.md#assembly)。
   すでにケースに入っている基板は、この手順は要りません（手順 2・3 の書き込みは背面の USB でできます）。
   アンカーと外観が同じなので、「タグ」と書いたラベルを貼ります。

5. **給電する** — ケース背面の USB に、USB 電源かモバイルバッテリーをつなぎます。ケースに電池は入りません。
   モバイルバッテリーには、消費電流が小さいと自動で止まる製品があります。この基板での持続時間は未確認です。
   起動すると青色 LED が 250 ms 点灯 / 250 ms 消灯で点滅します（アンカーは 100 / 900 ms）。
   白いカバーでは、閉じたままでも点滅が見えました（アンカーの実物で確認）。

6. **スマートフォンで見る** — Wi-Fi の `uwb-tag`（パスワードの初期値 `uwb-localizer`）につなぎ、
   ブラウザで `http://192.168.4.1/` を開きます。画面の読み方は [`NET_DASHBOARD.md` §4](NET_DASHBOARD.md) です。
   - **以前 `wifi set` で Wi-Fi の接続先を保存した基板は、先にその接続先を約 20 秒探します。**
     書き込みでは保存内容は消えません。接続先が見つかるとそこに参加し、`uwb-tag` は出ません
     （後から見つかった場合も移ります）。消すには USB のコンソールで `wifi clear`、`reboot` を順に実行します。
   - `uwb-tag` に同時につなげるのは 4 台までです。接続先を `uwb-tag` にしたアンカーが 4 台つながっていると、
     スマートフォンはつながりません。その場合は、アンカーのどれか 1 台で同じく `wifi clear`、`reboot` を実行します。

7. **合格の目安を確かめる**
   - アンカー一覧で、使うアンカーがすべて「有効」（「未応答」がない）
   - 画面上部に x・y・z が表示され、タグを動かすと変化する
   - 位置が巻尺の実測と大きく食い違わない。表示されるのは **UWB アンテナの位置**です。
     ケースを立てて底面を下にしているとき、底面の高さは z から約 0.04 m を引いた値です

> **同時に電源を入れるタグは 1 台だけにしてください。** タグの ID（`0x0001`）と Wi-Fi の名前（`uwb-tag`）は
> どのタグも同じです。StampFly をタグとして登録したままでもかまいませんが、使わない方は電源を切ります。

人の体や金属がタグとアンカーの間に入ると距離の誤差が増えます（[配置ルール](GETTING_STARTED.md#placement-rules)）。
タグの位置が低いと、高さが上下逆の解になることがあります。アンカーには高さの差を付けてください
（[`ANCHOR_PLACEMENT.md`](ANCHOR_PLACEMENT.md)）。

**アンカーに戻すとき**は、詳細の「その他」→「登録を消す」→ アンカーの絵を選んで登録 →「書き込む」の順です。
ID が変わることがあるので、ラベルを貼り直します。その後「配置」で座標を入れ直し、使うタグに位置を書き直します。

---

<a id="troubleshooting"></a>

## 8. うまくいかないとき

| 症状 | 疑うところ | 対処 |
|---|---|---|
| ビルドが `#error "Stamp-S3 Mini DIP: ..."` で止まる | コンソールが UART0 になっている | `tools/build_stamps3mini.sh` を使ってビルドする |
| 書き込み直後にログが途中で切れる、`esptool` が `No serial data received` で失敗する | リセットの直後に USB だけが応答しなくなった（原因は未特定。まれに、書き込みを伴わない PC からのリセットでも起きる。M5StampS3A でも同様の例がある） | USB を抜き差しする（電池も外す） |
| 書き込めない | 充電専用ケーブル、書き込みモードに入っていない | ケーブルを替える。[6 章](#build)の手動手順 |
| コンソールに何も出ない | UART の端子を見ている | 出力は USB だけです |
| 電源を入れた直後に熱くなる | **ケーブルの裏返し** | ただちに電源を外し、[4 章](#direction)の確認をする。壊れている可能性があります |
| L1 が `0x00000000` / `0xFFFFFFFF` | モジュールが無給電、ケーブルの挿し込み不足 | `3V3` パッドだけに給電していないか確認。挿し直して導通確認 |
| L4 が FAIL | RSTn の接触不良 | ケーブルを挿し直す |
| L5 が `irq=polling` | IRQ の接触不良 | 同上 |
| L6 が FAIL | 16 MHz で SPI が不安定 | 下記の手順で速度を下げて切り分ける |
| 電池運用のときだけ失敗する | 電池電圧の低下で FPC の 3.3V が下がっている | 充電する。[5 章](#power) |
| `probe` は合格するが測距できない | 方式（SS/DS）の不一致、アドレス重複、アンカー未起動 | [`GETTING_STARTED.md` §10](GETTING_STARTED.md#troubleshooting) |

L6 の切り分けでは、SPI を 8 MHz に下げた `probe` を別のビルドディレクトリに作ります。

```sh
printf 'CONFIG_UWB_SPI_FAST_HZ=8000000\n' > /tmp/spi8m.defaults
BUILD_DIR=build_stamps3mini_8m EXTRA_DEFAULTS=/tmp/spi8m.defaults \
  tools/build_stamps3mini.sh probe -p /dev/cu.usbmodemXXXX flash
```

---

<a id="status"></a>

## 9. 確認状況（2027-01-01）

| 項目 | 状態 |
|---|---|
| FPC の信号線 | 公式ピン表・回路図で照合済み。実機では電源・GND・SPI・RSTn・IRQ を `probe` で確認。**GP7（G38、未使用）は未確認** |
| ケーブルの挿し方 | [4 章](#direction)の向きで、2 台の `probe` 合格とアンカー 4 台の測位を確認。挿し間違えると壊れるので、導通確認は毎回行う |
| 電源の系統と `U5` の能力 | 回路図・データシートで確認。UWB チップ内蔵の測定値は 3.28 V（USB 給電）。**テスターでの電圧と、電流は測っていない** |
| `probe`（SPI 16 MHz、RSTn、IRQ） | **合格**（2 台とも L1〜L6・L8 が PASS、16 MHz で不一致 0/1000） |
| リセット直後の USB の停止 | 書き込み直後に 2 回、書き込みを伴わない PC からのリセットで 1 回発生（後者は 16 回中 1 回）。後者では USB が止まったまま測距は続いていた。ほかに、タグのシリアルポートをログ表示用に開いたあと無応答になった例が 1 回ある（きっかけは未確認。測距とダッシュボードは継続）。電源投入だけでの発生は無い。原因は未特定 |
| WAKEUP（G39） | 信号は届いている（スリープ後 100 ms 待ってから起こすと 40 回中 38 回復帰、信号なしでは 20 回中 0 回）。`probe` の L10 は待ち時間が無いため、有効にすると FAIL になる。残り 2 回の失敗の原因は未特定 |
| `twr`（DS-TWR、1 対 1、実距離 57〜58 cm） | 動作した。成功率は約 1 分ずつ 4 回で 98.1%・99.6%・100%・100%。平均 684〜699 mm（アンテナ遅延は未校正）。ばらつきは 32・84・63・83 mm で、**目安の 50 mm 以下を安定して満たしていない**。アンテナを向かい合わせ約 1.2 m（測定値の平均）に離すと、下記の 1 件を除いて約 14〜26 mm に下がり、成功率は 250/250。同じ測定で **−12.493 m という異常値が成功扱いで 1 件出た**（原因は未特定。`HANDOFF.md` §0-F） |
| アンカー・タグの測位 | 動作した（2027-01-01）。アンカー 4 台がこの基板、タグは StampFly の M5StampS3A。アンカーは 1.8 m 四方、1 台は高さ 1.0 m。**精度は未測定**（アンテナ遅延の補正は全台 0） |
| この基板をタグにした測位（アンカー 4 台） | **未確認**（1 対 1 の測距は「本番ソフト」の行で確認） |
| ケースに入れた状態（[7.4](#case-tag)） | 測距への影響は**未確認** |
| 本番ソフト（`tag` 1 台 + `anchor` 1 台、測距のみ） | 動作した。アンカー側の集計で 38,213 回、平均 1.206 m、ばらつき 21 mm |
| Wi-Fi ダッシュボード | タグの Wi-Fi（`uwb-tag`）にスマートフォンとアンカーをつなぎ、`http://192.168.4.1/` の表示を確認。ルーター経由は未確認 |
| 電池・モバイルバッテリーでの運用 | **未確認** |
| M5StampS3A との混在 | 上の測位で確認（タグが M5StampS3A、アンカーがこの基板）。逆の組み合わせは**未確認** |

---

## 10. 出典

- Stamp-S3 Mini DIP 公式ページ（EXT.FPC のピン表、製品写真）: <https://docs.m5stack.com/ja/core/Stamp-S3_Mini_DIP>
- M5Stamp UWB Module with FPC 公式ページ: <https://docs.m5stack.com/ja/stamp/Stamp_UWB_F>
- FPC の挿し方の公式図（Stamp-C5 DIP との組み合わせ）: <https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/1269/S017_F_FPC_Warning_02.png>
- Stamp-S3 Mini の公式回路図 `Stamp_S3_Mini_SCH_V0.2_20260709.pdf`（JP3、U1、U2、U5、R3）
- データシート: SSP7615（V1.4）、ESP32-S3-PICO-1（§2.3 strapping ピン）
