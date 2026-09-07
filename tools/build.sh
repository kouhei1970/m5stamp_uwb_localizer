#!/usr/bin/env bash
# tools/build.sh — 二枚のホストボード（M5StampS3A / M5Stamp C5）を、
# 既存の S3 向けワークフローを一切変えずに切り替えて build/flash する
# ための共通ラッパー。
#
# tools/build.sh — a single wrapper to build/flash either host board
# (M5StampS3A / M5Stamp C5) without touching the existing S3 workflow.
#
# 設計方針 / design:
#   - stamps3 は素の `idf.py` 呼び出しと完全に同一（余計な引数を足さない）。
#     既存の `build/` と `sdkconfig` がそのまま今までどおり使われる。
#     stamps3 is a byte-for-byte pass-through to plain `idf.py` — no
#     extra flags — so the existing `build/` and `sdkconfig` keep working
#     exactly as documented today.
#   - stampc5 は別ビルドディレクトリ `build_stampc5/` と別 sdkconfig を使う
#     ことで、同じ firmware/<app>/ の下に S3 と C5 のビルドを共存させる。
#     `IDF_TARGET=esp32c5` を渡すと、ESP-IDF が sdkconfig.defaults の後に
#     自動で sdkconfig.defaults.esp32c5 を読み込む（存在すれば）。
#     stampc5 uses a separate build dir `build_stampc5/` and a separate
#     sdkconfig, so S3 and C5 builds can coexist under the same
#     firmware/<app>/. Passing `IDF_TARGET=esp32c5` makes ESP-IDF
#     auto-append sdkconfig.defaults.esp32c5 (if present) after
#     sdkconfig.defaults.
#   - C5 のビルドをやり直したいときは `idf.py fullclean` するか、
#     `build_stampc5/` ごと削除すればよい（`firmware/*/build_*/` は
#     .gitignore 済み）。
#     To start the C5 build over, run `idf.py fullclean` or just delete
#     `build_stampc5/` (already covered by the `firmware/*/build_*/`
#     .gitignore rule).

set -euo pipefail

# リポジトリルートをこのスクリプト自身の場所から解決する
# / resolve the repo root from this script's own location
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd -P)"

usage() {
  cat <<'EOF'
使い方 / usage:
  tools/build.sh <app> <board> [idf.py arguments...]

  app   : anchor | tag | twr | probe | devtest
  board : stamps3 | stampc5

例 / examples:
  tools/build.sh tag stampc5 build
  tools/build.sh tag stampc5 -p /dev/cu.usbmodem1101 flash monitor
  tools/build.sh anchor stamps3 build        # identical to `cd firmware/anchor && idf.py build`
EOF
}

if [ "$#" -lt 2 ]; then
  usage >&2
  exit 2
fi

app="$1"
board="$2"
shift 2

case "$app" in
  anchor | tag | twr | probe | devtest) ;;
  *)
    echo "error: 不明な app '$app'（anchor|tag|twr|probe|devtest のいずれか） / unknown app '$app'" >&2
    usage >&2
    exit 2
    ;;
esac

case "$board" in
  stamps3 | stampc5) ;;
  *)
    echo "error: 不明な board '$board'（stamps3|stampc5 のいずれか） / unknown board '$board'" >&2
    usage >&2
    exit 2
    ;;
esac

app_dir="${REPO_ROOT}/firmware/${app}"
if [ ! -d "$app_dir" ]; then
  echo "error: firmware/${app} が見つかりません / firmware/${app} does not exist" >&2
  usage >&2
  exit 2
fi

# idf.py が PATH に無ければ export.sh を静かに試す
# if idf.py is not on PATH, try sourcing export.sh quietly
if ! command -v idf.py >/dev/null 2>&1; then
  idf_export="${IDF_PATH:-$HOME/esp/esp-idf}/export.sh"
  if [ -f "$idf_export" ]; then
    # shellcheck disable=SC1090
    . "$idf_export" >/dev/null 2>&1 || true
  fi
fi

if ! command -v idf.py >/dev/null 2>&1; then
  echo "error: idf.py が見つかりません。ESP-IDF の環境を読み込んでください" >&2
  echo "       (例: '. \$HOME/esp/esp-idf/export.sh' または IDF_PATH を設定)" >&2
  echo "error: idf.py not found. Please source your ESP-IDF environment" >&2
  echo "       (e.g. '. \$HOME/esp/esp-idf/export.sh', or set IDF_PATH)." >&2
  exit 1
fi

cd "$app_dir"

if [ "$board" = "stamps3" ]; then
  # 素の idf.py 呼び出しと完全に同一 / byte-for-byte pass-through to plain idf.py
  echo "+ (cd firmware/${app} && idf.py $*)"
  exec idf.py "$@"
fi

# board == stampc5
args=("$@")
if [ "${#args[@]}" -eq 0 ]; then
  args=(build)
fi

echo "+ (cd firmware/${app} && idf.py -B build_stampc5 -D SDKCONFIG=build_stampc5/sdkconfig -D IDF_TARGET=esp32c5 ${args[*]})"
exec idf.py -B build_stampc5 -D SDKCONFIG=build_stampc5/sdkconfig -D IDF_TARGET=esp32c5 "${args[@]}"
