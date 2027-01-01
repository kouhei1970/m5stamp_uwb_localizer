# 測位の様子のCG動画を作る手順

README の先頭に載せている動画 `assets/positioning_cg/` の作り方です。
**CG（シミュレーション）であり、実験の映像や測定の記録ではありません。** 動画の中にも、ずっとそう表示しています。

| ファイル | 中身 |
|---|---|
| [`positioning_cg.webp`](../../assets/positioning_cg/positioning_cg.webp) | README 用の動く画像（960 × 540、12 コマ/秒、10 秒のくり返し） |
| [`positioning_cg.mp4`](../../assets/positioning_cg/positioning_cg.mp4) | 同じ動画の大きい版（1920 × 1080、24 コマ/秒） |
| [`positioning_cg_still.jpg`](../../assets/positioning_cg/positioning_cg_still.jpg) | 静止画 |

別の場所で使うときも、「CG（シミュレーション）」の表示を消さず、説明にも CG と書いてください。

## 何を計算し、何を描いているか

```
真の動き ─→ 距離 ─→ ノイズと外乱を足す ─→ 測位の計算 ─→ JSON ─→ 測位画面 ─→ スマホの画面に貼る
 path.py            positioning_sim.cpp      （本体のコード）       （本体の index.html）   compose.py
```

- **測位の計算:** `components/uwb_ranging` と `components/uwb_loc` を、そのまま PC でビルドして使います。
  タグのファームウェアと同じく、測距 1 本ごとに EKF（時系列の推定）を更新します。画面の点を別の式で揺らしてはいません。
- **測位画面:** `components/uwb_net/web/index.html` を変えずに開き、計算したデータを流して 1 コマずつ撮ります。画面の「デモモード」の表示もそのままです。
- **部屋と光:** Blender（Cycles）で描きました。床や木目の模様も自作の計算で作り、外部の写真素材は使っていません。

## シミュレーションの条件

**本物の精度を示す値ではありません。** 大きさは、このリポジトリの記録から選びました。「仮定」は実測の裏付けがない値です。

| 条件 | 値 | 根拠 |
|---|---|---|
| アンカーの配置 | 1.8 m 四方に 4 台。UWB アンテナの高さは 3 台が 0.16 m、1 台が 1.0 m | 高さをそろえない置き方（[アンカーの配置](../../docs/ANCHOR_PLACEMENT.md)）。寸法は仮定 |
| タグの高さ | 約 0.69〜0.92 m | 仮定 |
| 測距のばらつき（1σ） | 18・21・26・14 mm（アンカーごと） | 約 1.2 m で 14〜26 mm、本番ソフトで 21 mm（[Mini DIP の記録](../../docs/STAMPS3_MINI_DIP.md#status)） |
| 距離が長めに出るずれ | +0.10〜0.12 m（アンカーごとに一定） | 未校正で、57〜58 cm を 684〜699 mm と測った（同上） |
| 成功扱いの異常値 | 250 回に 1 回。測定値が −2.45 m になるか、+0.3〜1.0 m ずれる | 250 回に 1 回、−2.45 m（同上、[HANDOFF](../../docs/HANDOFF.md)）。+0.3〜1.0 m は外れ値の想定値（[設計](../../docs/ARCHITECTURE_V2.md)） |
| 測距の失敗 | 500 回に 1 回 | 成功率 99.6〜100 %（[HANDOFF](../../docs/HANDOFF.md)） |
| 電波が遮られたときのずれ | 2 回、0.45〜0.6 秒ずつ。最大で約 +0.2 m、その間の失敗は 20〜25 % | 長めに出ることは [UWB 入門](../../docs/UWB_PRIMER.md)。大きさと長さは仮定 |
| 1 周の時間 | 35 ms（1 台 8 ms × 4 + 3 ms） | アンカー 4 台の実測 35 ms（[HANDOFF](../../docs/HANDOFF.md)） |
| 乱数の種 | 20270101 | 何度計算しても同じ動きになる |

この条件での計算結果では、推定した位置は真の位置から平均で x・y が約 −7 cm、z が約 +20 cm ずれます。
距離が長めに出るずれを補正していないためで、画面に出る z は、絵の中の機体の高さより大きくなります。

## 実物と違う所

- 部屋・棒・三脚・スマホ・モバイルバッテリーは架空です。
- StampFly は棒の先の台に載せ、画面の外の人が動かしている想定です。**飛んでいません。** プロペラも止まっています。
- 機体とケースは 3D データから描きました。スペーサーの材質と FFC の曲がり方は推定です（[機器の絵](../../assets/devices/README.md)と同じデータ）。
- アンカーからタグへの白い線と距離の数字は、分かりやすくするために足したものです。実際の電波は見えません。

## 作り直す

必要な物: Python 3.13（`bpy` 5.3.1、`numpy`、`scipy`、`pillow`、`opencv-python-headless`）、C/C++ コンパイラ、Node.js（`playwright-core`、`@sparticuz/chromium`）、ffmpeg、日本語フォント（Noto Sans CJK）。

```sh
tools/positioning_cg/build.sh /path/to/3d_assets /tmp/positioning_cg
```

`3d_assets` には、単位 mm の `fly.blend`（StampFly）と `anchor.blend`（ケース）を置きます。
**機体の 3D データはこのリポジトリに入れていない**ので、そのままでは描けません。計算と測位画面の撮影（手順 1 と 2）は、これなしで動きます。

| ファイル | 内容 |
|---|---|
| [`scene/layout.json`](scene/layout.json) | アンカーの位置、タグの通り道、長さ。計算と絵の両方がここを読む |
| [`scene/path.py`](scene/path.py) | タグの真の動き（手の揺れを含む） |
| [`sim/run.py`](sim/run.py)・[`sim/positioning_sim.cpp`](sim/positioning_sim.cpp) | 測距のシミュレーションと測位の計算 |
| [`ui/render_ui.mjs`](ui/render_ui.mjs) | 測位画面を 1 コマずつ撮る |
| [`scene/textures.py`](scene/textures.py)・[`scene/scene.py`](scene/scene.py) | 模様作りと、部屋の組み立て・描画 |
| [`scene/compose.py`](scene/compose.py) | 重ね合わせ（カメラは三脚で固定した想定）、カメラのざらつき、CG の表示 |
