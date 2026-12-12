# StampUWB (S017) ⇔ StampS3A 背面12P FPC 変換基板 rev1.0（2026-12-12）

StampFly（StampS3A）の背面12P FPCコネクタ J1 に StampUWB（S017）をつなぐための変換基板。

## なぜ作ったか
StampFly 搭載タグは、M5StampS3A 背面の 12P FPC からUWBモジュールにつなぐ方針（2026-08-22 決定）。ところが S017-F の FPC コネクタの並びと J1 の並びが一致せず、FFC で直結するとどちらの向きでも J1 の VIN_5V（5V）がモジュールのピンに当たって壊れる。そこで並びを入れ替え、モジュールを固定するこの基板を 2026-12-12 に設計した。

## StampFly に載せるには
**StampFly 側（M5StampS3A 背面）に FPC コネクタ HDGC 0.5K-HX-12PWB（LCSC C2919494）を追加で半田付けする必要がある。** 出荷時は未実装。手順（コネクタの半田付け、1番側の確定、S017の手半田、通電前の導通確認、疎通確認）は [docs/WIRING.md §4.2](../../docs/WIRING.md) にある。

## 仕様
- 基板: 18.0 × 14.7 mm、2層、厚さ0.8 mm（JLCPCB エコノミーPCBAの対象が0.8〜1.6 mmのため）
- 配線: 0.2 mm / クリアランス 0.15 mm / ビア 0.6 mm（穴0.3 mm）、両面GNDベタ
- DRC: エラー0、未接続0（KiCad 7.0.11。警告はこの環境にフットプリントライブラリ表が無いことによるものだけ）

## 部品
| 記号 | 部品 | LCSC | 実装 |
|---|---|---|---|
| J2 | HDGC 0.5K-AS-12PWB（0.5mm 12P FPC、上接点、スライドロック、高さ2.0mm） | C2911755（拡張部品） | JLCPCB |
| C1 | 22µF 25V X5R 0805 | C45783 | JLCPCB |
| C2 | 100nF 16V X7R 0402 | C1525 | JLCPCB |
| R1 | 1kΩ 1% 0402（CS直列、FFC逆挿し時の保護） | C11702 | JLCPCB |
| JP1 | はんだジャンパ（G18→GP7、初期は開放） | なし | 必要時に手ではんだで短絡 |
| U1 | Stamp UWB S017 | LCSC取扱なし | 手はんだ（ランドを外側へ1.0mm延長、ペーストなし） |

## ピン対応（J2 n番 = StampS3A J1 n番、ストレートFFC前提）
1 G37→CSn(R1経由) / 2 3V3→VCC / 3 G36→CLK / 4 G35→MOSI / 5 G34→MISO / 6 G33→RSTn /
7 GND / 8 BL_3V3（未接続）/ 9 G16→IRQ / 10 G17→WAKEUP / 11 G18→GP7（JP1）/ 12 VIN_5V（未接続）
既存ファームの boards/stampfly.h のまま使える対応。
この番号は StampS3A 回路図 v0.3.3 の番号（VIN_5V = 12）。[docs/WIRING.md §4](../../docs/WIRING.md) の「位置」とは逆向きで、位置 n = 番号 13−n（並び順は同じ）。

## 置いた前提（実物で要確認）
- FFCは左辺（J2側）から入る。J1の1番ピンの物理的な向きは未確認。初回通電前に、J1の3V3/GNDとS017の2番/1番の導通を確認すること。
- S017のアンテナは基板右端から約3.4 mm張り出す（アンテナ下に銅を置かない）。
- 変換基板はStampS3Aの上に薄いスペーサか両面テープで固定する想定。高さ・ボタン位置は未測定。

## 発注時の注意
- J2のフットプリントはLCSCのランドパターン由来（第三者のKiCadファイル）。JLCPCBの部品配置プレビューで向きと位置を必ず確認。CPLの回転は270°。
- U1とJP1はBOM/CPLに入れていない（実装しない）。

## 状態
- rev1.0 は設計のみで、まだ製造・実機確認をしていない。

## ファイル
- jlcpcb/stampuwb_adapter_gerber_jlcpcb.zip … ガーバー＋ドリル
- jlcpcb/stampuwb_adapter_bom_jlcpcb.csv / stampuwb_adapter_cpl_jlcpcb.csv … PCBA用
- stampuwb_adapter_schematic.pdf、images/ … 回路図と基板の図

![回路図](images/schematic.png)
![基板上面](images/board_top_view.png)

- kicad/ … KiCad 7 プロジェクト。回路図とPCBは別々にスクリプトで生成しているので、回路図からPCBを更新するときは「リファレンスで再リンク」を使う。
- kicad/scripts/ … 生成に使ったスクリプト（回路図、フットプリント、配置、自作の配線ルーター、DRC、出力）。中のパスは作業環境のもの。
