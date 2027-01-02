# m5stamp_uwb_localizer

**部屋の中で、物の位置を x, y, z で測れます。**
1 cm 角ほどの UWB（超広帯域無線）モジュールと ESP32-S3 を使います。
ファームウェア、3D プリント用のケース、ドローンに載せる基板まで、作るためのデータがそろっています。

**[2 台つないで、距離を測ってみる](docs/STAMPS3_MINI_DIP.md)**（はんだ付けなし） ・
[部品なしで、画面だけ触ってみる](docs/NET_DASHBOARD.md#demo)

<a href="tools/positioning_cg/README.md"><img src="assets/positioning_cg/positioning_cg.webp" width="800" alt="CG（シミュレーション）の動画。部屋に置いた4台のアンカーから、棒の先の台に載せた小型ドローンまでの距離を測り、手前のスマートフォンの画面で位置の点と x, y, z の数字が動く。実験の映像ではない"></a>

<sub>**この動画は CG（シミュレーション）です。実験の映像や測定の記録ではありません。** 距離にノイズを入れ、このリポジトリの測位計算で点を動かしました（[条件と作り方](tools/positioning_cg/README.md)）。</sub>

- **実績:** アンカー 4 台で 3 次元の位置を測れました。小型ドローン StampFly に載せた測位も成功しています（2027-01-01）。飛行しながらの測位は、これからです。
- **しくみ:** 部屋に固定した 4 台（アンカー）からの距離で、動く 1 台（タグ）の位置を計算します。
- **画面:** 専用アプリは要りません。スマートフォンや PC のブラウザで、位置と軌跡が見えます。
- **向いている人:** ロボットやドローンの位置を屋内で知りたい人、UWB を手を動かして学びたい人。

<sub>個人が作っている非公式の実装で、M5Stack の公式製品ではありません（[公式との違い](docs/REPOSITORY_GUIDE.md#position)）。</sub>
<br><sub>Indoor 3D positioning with the M5Stamp UWB module and ESP32-S3 (ESP-IDF). Unofficial. Documentation is in Japanese.</sub>

## 小さく始める

| 用意する物 | できること |
|---|---|
| **PC だけ** | [画面をデモで動かす](docs/NET_DASHBOARD.md#demo) |
| **2 台**（部品代 約 64 ドル） | [2 台の間の距離を測る](docs/STAMPS3_MINI_DIP.md) |
| **5 台**（部品代 約 160 ドル） | [部屋の中の 3 次元の位置を測る](docs/STAMPS3_MINI_DIP.md#positioning)<br>**5 台とも Stamp-S3 Mini DIP の構成は未確認**（下に説明） |
| **StampFly** と変換基板 | [小型ドローンに載せて、位置を測る](hardware/stampfly_uwb_adapter/README.md) |

- **1 台分の部品:** Stamp-S3 Mini DIP（7.5 ドル）と、M5Stamp UWB Module with FPC（24.5 ドル、ケーブル付き）。
  ケーブル 1 本でつなぎます。
- **道具:** テスター、USB ケーブル、巻尺。はんだごては要りません。
- **PC の準備:** 開発環境の ESP-IDF v5.5.2（無料）を入れます。30 分ほどが目安です。
  2 台で測れるまでの合計の時間は、まだ測っていません。
- **5 台で測るとき:** 位置が出ることを確かめたのは、タグが M5StampS3A（別の小型基板）か、それを載せた StampFly の場合です。
  タグも Stamp-S3 Mini DIP にする構成は、距離の測定までしか確かめていません（[比べる表](docs/REPOSITORY_GUIDE.md#choose)）。

<sub>値段は 2026 年 12 月末の M5Stack 公式ショップのもので、送料と税は別です。</sub>

> [!CAUTION]
> **電源を入れる前に**
> - ケーブルの向きをテスターで確かめてください。逆に挿すと壊れます（[Mini DIP](docs/STAMPS3_MINI_DIP.md#direction) / [M5StampS3A](docs/GETTING_STARTED.md#orientation)）。
> - UWB モジュールは 3.3 V です。5 V をつながないでください。**M5StampS3A の背面コネクタに直結すると 5 V が当たります。**
> - ファームウェアは基板に合うものを書き込んでください。M5StampS3A 用と Stamp-S3 Mini DIP 用は別物です。
> - StampFly に測位用を書き込むと、飛行用は上書きされ、その間は飛べません。先に保存してください。

<a id="manager"></a>

## 書き込みと設定は、管理画面でできます

基板を USB で Mac につなぎ、画面の案内に沿ってボタンを押していきます。

- **番号（ID）:** アンカーごとに重ならない番号を割り振ります。
- **書き込み:** アンカー用・タグ用のファームウェアを書き込み、正しく入ったかまで確かめます。
- **アンカーの位置:** 表に座標を入れ、上から見た図で確かめて、タグに書き込みます。

**[管理画面の使い方（絵つき）](tools/manager/README.md)** ・ [基板なしで練習する](tools/manager/README.md#practice)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/manager/overview_dark.png">
  <img src="assets/manager/overview_light.png" width="680" alt="管理画面。アンカー、タグ（Mini DIP）、タグ（StampFly）の3枚の絵から機器の種類を選び、名前とIDを確かめて「登録する」を押す画面。下に準備完了のアンカー4台が並ぶ">
</picture>

<sub>絵は練習モードの画面です。今は Mac 用で、ターミナルから起動します。ファームウェアを作るには ESP-IDF が要ります。対象はアンカーの Stamp-S3 Mini DIP と、タグの StampFly・Stamp-S3 Mini DIP です（Mini DIP のタグは実機で未確認）。</sub>

## 動くと、こう見えます

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dashboard_demo_dark.png">
  <img src="assets/dashboard_demo_light.png" alt="ブラウザの画面。上に x・y・z の数値、左に立体の測位図と軌跡、右に4台のアンカーまでの距離が出ている">
</picture>

タグが配る画面を、ブラウザで開いたところです。**映っているのは模擬データ（デモ）で、実測の記録ではありません。**

## どこまでできているか

| できること | 今の状況 |
|---|---|
| 2 台の間の距離 | **確認ずみ。** Stamp-S3 Mini DIP で 98 % 以上、M5StampS3A で 99 % 以上の回で成功（1 m 前後） |
| 部屋の中の 3 次元の位置 | **確認ずみ。** アンカー 4 台、約 35 ms ごと。**今は数十 cm ずれることがあります**（巻尺で確かめた 2 点で 14 cm と 39 cm）。止めたときの値の揺れは約 1 cm（2026 年 9 月、M5StampS3A） |
| StampFly に載せた測位 | **確認ずみ。** 置いた状態で成功（2027-01-01）。飛行はしておらず、精度は測っていない |
| 飛行しながらの測位 | **これから。** 次の目標（[検討資料](docs/STAMPFLY_INTEGRATION.md)） |
| ずれの補正 | **まだ。** 上の数字は、機器ごとのずれ（アンテナ遅延）を補正せずに測ったものです |

測り方と条件は[詳しい記録](docs/REPOSITORY_GUIDE.md#features)にあります。

## ほかの入口

| やりたいこと | 読むもの |
|---|---|
| M5StampS3A で組む（はんだ付けあり） | [はじめての手順](docs/GETTING_STARTED.md) |
| ESP-IDF を入れずに書き込む（M5StampS3A だけ） | [ビルド済みファームウェア](docs/PREBUILT_BINARIES.md) |
| ケースを印刷する・変換基板を注文する | [作る・注文する](hardware/README.md) |
| ケースに入れた Stamp-S3 Mini DIP を、持ち運べるタグにする | [タグとして使う手順](docs/STAMPS3_MINI_DIP.md#case-tag)（**この構成での測位は未確認**） |
| 番号（ID）の割り振り・書き込み・アンカーの位置の登録を、画面で行う | [管理画面の使い方](tools/manager/README.md)（Mac 用） |
| StampFly に載せる | [変換基板](hardware/stampfly_uwb_adapter/README.md) → [載せる手順](docs/WIRING.md#adapter-mount) |
| アンカーの置き場所を決める | [アンカーの配置](docs/ANCHOR_PLACEMENT.md) |
| 画面の見方を知る | [Wi-Fi ダッシュボード](docs/NET_DASHBOARD.md) |
| うまく動かない | [症状から探す](docs/GETTING_STARTED.md#troubleshooting) |
| UWB のしくみを学ぶ | [UWB 入門](docs/UWB_PRIMER.md) |
| 中身を読む・改造する | [全体設計](docs/PLAN.md) |

部品表・仕様・フォルダ構成は[詳しい案内](docs/REPOSITORY_GUIDE.md)に、すべての文書は[文書の案内](docs/README.md)にあります。

## 作るためのデータ

### アンカーのケース（3D プリント）

<a href="hardware/anchor_case/README.md"><img src="hardware/anchor_case/images/anchor_case.png" width="600" alt="3Dモデルの図。アンカーケースの外観と中身"></a>

<p><img src="hardware/anchor_case/images/anchor_case_photo.jpg" width="240" alt="実物の写真。白いカバーと黄色の台座のアンカーが三脚の上に立ち、背面に黄色い USB ケーブルが挿してある。カバーは下に向かって広がっている">
<br><sub>印刷して組み立てた実物（背景をぼかしています）</sub></p>

基板を収めて三脚に付けるケースです。持ち運ぶタグにも使えます。4 台を作って使っています（2027 年 1 月）。初めて作るときは、まず 1 台分で試してください。
[印刷と組み立て](hardware/anchor_case/README.md) ・
画面で回して見る: [台座](hardware/anchor_case/stl/anchor_case_base.stl) / [カバー](hardware/anchor_case/stl/anchor_case_cover.stl)

### StampFly 用の変換基板

<a href="hardware/stampfly_uwb_adapter/README.md"><img src="hardware/stampfly_uwb_adapter/images/adapter_3d.png" width="600" alt="3Dモデルの図。変換基板と、StampFlyに載せた形"></a>

StampFly と UWB モジュールをつなぐ 18.0 × 14.7 mm の基板です。[注文のしかた](hardware/stampfly_uwb_adapter/ORDERING.md) ・
[回路図・KiCad](hardware/stampfly_uwb_adapter/README.md) ・
画面で回して見る: [変換基板](hardware/stampfly_uwb_adapter/3d/stampuwb_adapter_rev1.1.stl)

## 質問・報告

動かなかったこと、作ってみた結果、分かりにくい説明は [Issues](https://github.com/kouhei1970/m5stamp_uwb_localizer/issues) に書いてください。

## ライセンス

- このリポジトリ独自のコードは **MIT** です（[`LICENSE`](LICENSE)）。
- **`components/qm33120w_sdk/` は Qorvo のライセンス（`LicenseRef-QORVO-2`）です。**
  Qorvo 製の IC（このモジュールの QM33120W など）と一緒に使う場合に限られます。
- `assets/` にある M5Stack の製品写真・ピンマップ・回路図は MIT の対象外です。

全体の内訳は [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) にあります。
