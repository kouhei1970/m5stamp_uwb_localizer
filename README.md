# m5stamp_uwb_localizer

**M5Stamp UWB Module と ESP32-S3 で、屋内の 3 次元位置を測るためのソフトウェアと基板・ケースのデータです。**
UWB（Ultra-Wideband、超広帯域無線）で距離を測り、位置を計算します。開発環境は ESP-IDF v5.5.2 です。

![4台以上のアンカーとの距離から、タグの位置を計算する](assets/overview.png)

- **タグ**: 位置を測られる側。同時に使うのは 1 台
- **アンカー**: 置き場所の座標が分かっている固定局。4 台以上

> M5Stack 公式のリポジトリではありません。個人が作っている非公式の実装です（[公式との違い](docs/REPOSITORY_GUIDE.md#position)）。

## いまの到達点

| | 状況 |
|---|---|
| ✅ 据え置きでの 3 次元測位 | アンカー 4 台で確認（2026 年 9 月） |
| ✅ **StampFly に載せて測位** | 変換基板が完成し、アンカー 4 台で測位に成功（2027-01-01）。測位専用のファームウェアで、飛行制御は入っていない |
| 🎯 **次の目標: 飛行しながらの測位** | これから。[検討資料](docs/STAMPFLY_INTEGRATION.md) |
| ⚠ 測位の精度 | StampFly に載せた状態では未測定。アンテナ遅延の校正もまだ |

StampFly は、M5StampS3A を載せた小型のドローンです。**StampFly がなくても、タグとアンカーだけで使えます。**

## 始め方

| やりたいこと | 読むもの |
|---|---|
| **半田付けなしで始める**（Stamp-S3 Mini DIP + ケーブル 1 本） | [Stamp-S3 Mini DIP の手順](docs/STAMPS3_MINI_DIP.md) |
| **ケースに入れた Mini DIP を、持ち運べるタグにする** | [タグとして使う手順](docs/STAMPS3_MINI_DIP.md#case-tag)（この構成での測位は未確認） |
| **M5StampS3A で始める**（部品選びから測位まで） | [はじめての手順](docs/GETTING_STARTED.md) |
| ID の割り振りと書き込みを画面で行う（アンカーは Stamp-S3 Mini DIP、タグは Mini DIP か StampFly） | [機器管理ツール](tools/manager/README.md) |
| ESP-IDF を入れずに書き込む（M5StampS3A 用だけ） | [ビルド済みファームウェア](docs/PREBUILT_BINARIES.md) |
| **StampFly に載せる** | [変換基板](hardware/stampfly_uwb_adapter/README.md) → [載せる手順](docs/WIRING.md#adapter-mount) |
| アンカーの置き方を知る | [アンカーの配置](docs/ANCHOR_PLACEMENT.md) |
| スマートフォンや PC の画面で見る | [Wi-Fi ダッシュボード](docs/NET_DASHBOARD.md) |
| UWB の原理から学ぶ | [UWB 入門](docs/UWB_PRIMER.md) |
| 中身を読む・改造する | [全体設計](docs/PLAN.md) |

機能の一覧、部品表、仕様、フォルダ構成は[詳しい案内](docs/REPOSITORY_GUIDE.md)に、
すべての文書は[索引](docs/README.md)にあります。

## 壊さないために

- **通電する前に、ケーブルの向きをテスターで確かめる。** 逆に挿すと壊れます
  （[Mini DIP](docs/STAMPS3_MINI_DIP.md#direction) / [M5StampS3A](docs/GETTING_STARTED.md#orientation)）。
- **UWB モジュールに 5 V をつながない。** 電源は 3.3 V です。
- **M5StampS3A の背面コネクタと `S017-F` をケーブルで直結しない。** 信号の並びが違い、5 V が当たります。StampFly では変換基板を使います。
- **ファームウェアは基板に合ったものを書き込む。** M5StampS3A 用と Stamp-S3 Mini DIP 用ではピン配置が違います。
- **StampFly に測位用のファームウェアを書き込むと、飛行用のファームウェアは上書きされます。** その間は飛べません。元に戻せるよう、先に保存してください。

## 3D モデルと基板データ

### アンカーケース

[![アンカーケースの外観と中身](hardware/anchor_case/images/anchor_case.png)](hardware/anchor_case/README.md)

- Stamp-S3 Mini DIP と UWB モジュールを収め、三脚に付ける 3D プリント用のケース。持ち運ぶタグにも使える
- 画面で回して見る: [台座](hardware/anchor_case/stl/anchor_case_base.stl) / [カバー](hardware/anchor_case/stl/anchor_case_cover.stl)
- [印刷の設定・組み立て・STEP](hardware/anchor_case/README.md)（**印刷しての確認の記録はまだありません**）

### StampFly 用の変換基板

[![変換基板と、M5StampS3Aに載せた形](hardware/stampfly_uwb_adapter/images/adapter_3d.png)](hardware/stampfly_uwb_adapter/README.md)

- StampFly の M5StampS3A の背面と UWB モジュールをつなぐ 18.0 × 14.7 mm の基板
- 画面で回して見る: [変換基板](hardware/stampfly_uwb_adapter/3d/stampuwb_adapter_rev1.1.stl)
- [回路図・KiCad・発注用データ・STEP](hardware/stampfly_uwb_adapter/README.md)

## ライセンス

- このリポジトリ独自のコードは **MIT** です（[`LICENSE`](LICENSE)）。
- **`components/qm33120w_sdk/` は Qorvo のライセンス（`LicenseRef-QORVO-2`）です。**
  Qorvo 製の IC（本モジュールの QM33120W など）と一緒に使う場合に限り利用できます。他社のチップには使えません。
- `assets/` にある M5Stack の製品写真・ピンマップ・回路図は MIT の対象外です。

全体の内訳は [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) にあります。
