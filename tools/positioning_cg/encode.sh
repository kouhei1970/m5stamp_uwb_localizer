#!/bin/sh
# 連番の絵（f_0000.png〜）から、MP4（1080p、24コマ/秒）と README 用の動く WebP（960px、12コマ/秒）を作る。
# 使い方: encode.sh <絵のフォルダ> <出力フォルダ>   環境変数: PYTHON、WEBP_Q（WebP の画質）
set -eu
F=$1; O=$2; mkdir -p "$O"
ffmpeg -y -loglevel error -framerate 24 -i "$F/f_%04d.png" -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" -c:v libx264 -preset slow -crf 20 \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 -movflags +faststart "$O/positioning_cg.mp4"
T=$(mktemp -d); ffmpeg -y -loglevel error -framerate 24 -i "$F/f_%04d.png" -vf "fps=12:round=down,hqdn3d=1.5:1.5:4:4,scale=960:-2:flags=lanczos" "$T/%03d.png"
"${PYTHON:-python3}" - "$T" "$O/positioning_cg.webp" "${WEBP_Q:-64}" <<'P'
import sys,glob
from PIL import Image
f=[Image.open(p).convert('RGB') for p in sorted(glob.glob(sys.argv[1]+'/*.png'))]
# 毎コマを独立に圧縮する。前のコマとの差だけを持たせると、影のふちに四角いむらが出る
f[0].save(sys.argv[2],save_all=True,append_images=f[1:],duration=[83,83,84]*(len(f)//3),loop=0,quality=int(sys.argv[3]),method=5,kmin=0,kmax=1)
P
rm -rf "$T"; ls -l "$O"
