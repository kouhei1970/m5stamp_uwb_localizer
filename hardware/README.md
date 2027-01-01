# 作る・注文する

このリポジトリの部品で、自分で用意する必要があるのは次の 2 つです。**必要なほうだけ**作ってください。

| | アンカーケース | StampFly 用の変換基板 |
|---|---|---|
| 何か | アンカーの基板を収めて三脚に付けるケース | StampFly と UWB モジュールをつなぐ基板 |
| 要る人 | アンカーを三脚に立てたい人 | **StampFly に載せる人だけ** |
| 作り方 | 3D プリンタで印刷する | 基板工場に、部品の実装まで注文する（PCBA） |
| 数 | アンカー 1 台に 1 個 | StampFly 1 機に 1 枚（注文は 5 枚から） |
| 手順 | **[ケースを印刷する](anchor_case/README.md#print)** | **[変換基板を注文する](stampfly_uwb_adapter/ORDERING.md)** |

机の上で試すだけなら、どちらも要りません。[Stamp-S3 Mini DIP の手順](../docs/STAMPS3_MINI_DIP.md)へ進んでください。

## アンカーケースを印刷する

[![台座は底を下、カバーは天面を下にして印刷する](anchor_case/images/print_layout.png)](anchor_case/README.md#print)

1. [`anchor_case_print.3mf`](anchor_case/anchor_case_print.3mf) を開き、右上の **Download raw file**（↓）で保存する。
2. スライサー（印刷用のソフト）で開く。2 つの部品の向き・壁の本数・充填率が入っている。
3. PETG か PLA で、**まず 1 台分だけ**印刷して、基板の収まりとねじを確かめる。

このケースは 4 台を作って使っています（2027 年 1 月）。はめ合いの寸法とねじの固さを測った記録はありません。

→ [材料・設定・市販の部品・組み立て](anchor_case/README.md)

## StampFly 用の変換基板を注文する

[![組み立て前に見る 4 部品の向き](stampfly_uwb_adapter/images/placement_check.png)](stampfly_uwb_adapter/ORDERING.md)

1. 下の 3 つのファイルを保存する。
   - 基板: [`stampuwb_adapter_gerber_jlcpcb.zip`](stampfly_uwb_adapter/jlcpcb/stampuwb_adapter_gerber_jlcpcb.zip)（展開しない）
   - 部品表: [`stampuwb_adapter_bom_jlcpcb.csv`](stampfly_uwb_adapter/jlcpcb/stampuwb_adapter_bom_jlcpcb.csv)
   - 部品の位置: [`stampuwb_adapter_cpl_jlcpcb.csv`](stampfly_uwb_adapter/jlcpcb/stampuwb_adapter_cpl_jlcpcb.csv)
2. [JLCPCB の画面で選ぶ設定](stampfly_uwb_adapter/ORDERING.md#jlcpcb)のとおりに入れる。
   **厚さ 0.8 mm と表面処理を選んだあと、`PCBA Type` を `Economic` に戻す**のを忘れない。
3. 部品の向きを上の図と見比べてから、注文を確定する。

UWB モジュールと StampFly 側のコネクタは、工場では付きません。**別に買って、自分ではんだ付けします**
（[別に買う物](stampfly_uwb_adapter/ORDERING.md#buy)）。

→ [注文の手順の全体](stampfly_uwb_adapter/ORDERING.md)（[JLCPCB 以外の工場に出す場合](stampfly_uwb_adapter/ORDERING.md#other)もここ）
