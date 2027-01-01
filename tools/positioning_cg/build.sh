#!/bin/sh
# 測位の様子のCG動画を最初から作る。使い方: build.sh <3Dデータのフォルダ> <作業フォルダ>
# 環境変数: PYTHON（既定 python3）、NODE_DEPS（playwright-core などを入れたフォルダの package.json）
# ONLY_SIM=1 なら、3Dデータのいらない計算と画面の撮影だけを行う。
set -eu
ASSETS=$1; W=$2; PY=${PYTHON:-python3}; H=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$H/../.." && pwd); mkdir -p "$W"
"$PY" "$H/sim/run.py" "$REPO" "$W/sim" 20270101                                  # 1. 測距と測位の計算
node "$H/ui/render_ui.mjs" "$REPO" "$W/sim/stream.jsonl" "$W/ui" 24 10            # 2. 測位画面の撮影
[ "${ONLY_SIM:-0}" = 1 ] && exit 0
export ASSETS TEX="$W/tex"; "$PY" "$H/scene/textures.py" "$TEX"                   # 3. 模様
mkdir -p "$W/render"
CUT=$("$PY" -c "import json;L=json.load(open('$H/scene/layout.json'));print(round(L['cut_s']*L['fps']))")
for s in A B; do "$PY" "$H/scene/scene.py" --shot $s --mode plate --spp 128 --out "$W/render"; done     # 4. 動かない背景
"$PY" "$H/scene/scene.py" --shot A --mode move --spp 32 --frames 0-$((CUT-1)) --out "$W/render"       # 5. 動く所（コマごと）
"$PY" "$H/scene/scene.py" --shot B --mode move --spp 32 --frames "$CUT"-239 --out "$W/render"
for g in 1 0; do GRAIN=$g "$PY" "$H/scene/compose.py" "$W/render" "$W/ui" "$W/sim/sim_log.csv" "$W/sim/stream.jsonl" "$W/frames$g"; done   # 6. 仕上げ（ざらつきあり=MP4用、なし=WebP用）
"$H/encode.sh" "$W/frames1" "$W/out" "$W/frames0"                                               # 7. 動画とWebP
