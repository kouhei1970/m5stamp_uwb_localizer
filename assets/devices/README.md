# 機器の絵（管理画面・説明書用）

アンカーとタグを、ケースと StampFly の 3D データから描いた絵。背景は透明の PNG。明るい画面にも暗い画面にも置ける。

| 機器 | 斜めから | 真上から |
|---|---|---|
| アンカー（ケース入り） | <img src="anchor.png" width="160" alt="アンカーを斜めから見た絵"><br>`anchor.png` | <img src="anchor_top.png" width="160" alt="アンカーを真上から見た絵"><br>`anchor_top.png` |
| タグ（StampFly） | <img src="tag_stampfly.png" width="160" alt="StampFlyのタグを斜めから見た絵"><br>`tag_stampfly.png` | <img src="tag_stampfly_top.png" width="160" alt="StampFlyのタグを真上から見た絵"><br>`tag_stampfly_top.png` |
| タグ（Stamp-S3 Mini DIP、ケース入り） | <img src="tag_minidip.png" width="160" alt="Mini DIPのタグを斜めから見た絵"><br>`tag_minidip.png` | <img src="tag_minidip_top.png" width="160" alt="Mini DIPのタグを真上から見た絵"><br>`tag_minidip_top.png` |

- **大きさ:** このフォルダの直下は 480 × 480 px（1枚 100 KB 以下、画面用）。元の 1024 × 1024 px は [`1024/`](1024/) に同じ名前で入っている。
- **余白:** 絵の長い方の辺が、画像の 90% になるようにそろえた。**機器どうしの大きさの比は実物と違う。**
- **真上からの絵の向き:** StampFly は機首が上。ケースは UWB モジュールのある面（「UWB」の文字の面）が上。
- **Mini DIP のタグはアンカーと同じケースに入る。** 見分けられるように、絵では台座をオレンジ色にした
  （アンカーの絵の台座の色だけを変えたもの）。**色は絵の見分け用で、実物は何色で印刷してもよい。**

## もとにした 3D データ

実機の写真ではない。

- ケースと中の部品: [`hardware/anchor_case/`](../../hardware/anchor_case/README.md) のデータ。色は設計データの色で、印刷した色とは違うことがある。
- 変換基板: [`hardware/stampfly_uwb_adapter/`](../../hardware/stampfly_uwb_adapter/README.md) のデータ。スペーサーの材質と色、FFC の曲がり方は推定。
- M5StampS3A のオレンジ色のケース: [m5stack/M5_Hardware](https://github.com/m5stack/M5_Hardware/tree/master/Products/S007-V033_Stamp-S3A/Structures)（MIT License, Copyright (c) 2021 M5Stack）。上面のシールは省いた。
- StampFly の機体: [stampfly_stl](https://github.com/kouhei1970/stampfly_stl) をもとに、コネクタ・ねじ・プロペラを製品写真に合わせて描き足した。3D データそのものは、このリポジトリに入れていない。
