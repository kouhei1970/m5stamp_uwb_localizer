#!/usr/bin/env bash
# tools/build_stamps3mini.sh — Stamp-S3 Mini DIP 向けに、既存の
# firmware/<app>/build/ と sdkconfig に触れずに build/flash するラッパー。
# Wrapper to build/flash for the Stamp-S3 Mini DIP without touching the
# existing firmware/<app>/build/ and sdkconfig.
#
# ビルドは firmware/<app>/build_stamps3mini/ で行い、sdkconfig もその中に置く。
# Everything, including sdkconfig, lives in firmware/<app>/build_stamps3mini/
# (covered by the `firmware/*/build_*/` .gitignore rule).

set -euo pipefail

# リポジトリルートをこのスクリプト自身の場所から解決する
# / resolve the repo root from this script's own location
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd -P)"

usage() {
  cat <<'USAGE'
使い方 / usage:
  tools/build_stamps3mini.sh <app> [idf.py arguments...]

  app : anchor | tag | twr | probe | devtest
  引数を省くと build / with no arguments: build

環境変数 / environment variables:
  BUILD_DIR       ビルドディレクトリ名（firmware/<app>/ の下）。
                  build_stamps3mini で始まる名前のみ。既定 build_stamps3mini。
                  Build directory name under firmware/<app>/. Must start with
                  build_stamps3mini. Default: build_stamps3mini.
  EXTRA_DEFAULTS  追加で読み込む sdkconfig 断片（複数は ; 区切り）。相対パスは
                  現在のディレクトリから。**そのビルドディレクトリに sdkconfig が
                  まだ無いときだけ反映される。**
                  Extra sdkconfig fragment(s), ';' separated, relative to the
                  current directory. Only takes effect while that build
                  directory has no sdkconfig yet.

例 / examples:
  tools/build_stamps3mini.sh probe -p /dev/cu.usbmodem1101 flash monitor

  # twr をタグとアンカーの 2 つ (DS-TWR) / twr tag and anchor (DS-TWR)
  printf 'CONFIG_UWB_TWR_METHOD_DS=y\n' > /tmp/twr_tag.defaults
  printf 'CONFIG_UWB_TWR_METHOD_DS=y\nCONFIG_UWB_TWR_ROLE_ANCHOR=y\n' > /tmp/twr_anchor.defaults
  BUILD_DIR=build_stamps3mini_tag    EXTRA_DEFAULTS=/tmp/twr_tag.defaults    tools/build_stamps3mini.sh twr
  BUILD_DIR=build_stamps3mini_anchor EXTRA_DEFAULTS=/tmp/twr_anchor.defaults tools/build_stamps3mini.sh twr
  (twr の既定はタグ・SS-TWR / twr defaults to tag, SS-TWR)
USAGE
}

die() { echo "エラー / error: $*" >&2; exit 1; }

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  "")        usage >&2; exit 1 ;;
esac

APP="$1"; shift
case "$APP" in
  anchor|tag|twr|probe|devtest) ;;
  *) die "不明な app / unknown app: $APP (anchor | tag | twr | probe | devtest)" ;;
esac

BUILD_DIR="${BUILD_DIR:-build_stamps3mini}"
case "$BUILD_DIR" in
  */*) die "BUILD_DIR にパス区切りは使えない / BUILD_DIR must be a plain name: $BUILD_DIR" ;;
  build_stamps3mini*) ;;
  *) die "BUILD_DIR は build_stamps3mini で始める / must start with build_stamps3mini: $BUILD_DIR" ;;
esac

# 引数でビルドディレクトリや sdkconfig を差し替えると既存のビルドに触れ得るので拒否
# / refuse arguments that would redirect the build dir or sdkconfig
for a in "$@"; do
  case "$a" in
    -B*|--build-dir*|-C*|--project-dir*|*SDKCONFIG*|*IDF_TARGET*)
      die "この引数は指定できない（BUILD_DIR / EXTRA_DEFAULTS を使う）/ argument not allowed: $a" ;;
  esac
done

PROJECT_DIR="${REPO_ROOT}/firmware/${APP}"
BUILD_PATH="${PROJECT_DIR}/${BUILD_DIR}"

DEFAULTS="sdkconfig.defaults;sdkconfig.defaults.stamps3mini"
if [ -n "${EXTRA_DEFAULTS:-}" ]; then
  IFS=';' read -r -a extra_files <<< "$EXTRA_DEFAULTS"
  for f in "${extra_files[@]}"; do
    [ -f "$f" ] || die "EXTRA_DEFAULTS のファイルが無い / no such file: $f"
    DEFAULTS="${DEFAULTS};$(cd -- "$(dirname -- "$f")" && pwd -P)/$(basename -- "$f")"
  done
  if [ -f "${BUILD_PATH}/sdkconfig" ]; then
    echo "注意 / note: ${BUILD_PATH}/sdkconfig が既にあるので、EXTRA_DEFAULTS の値は" >&2
    echo "  反映されないことがある。作り直すには ${BUILD_DIR}/ を削除する。" >&2
    echo "  sdkconfig already exists, so EXTRA_DEFAULTS may be ignored; delete ${BUILD_DIR}/ to redo." >&2
  fi
fi

command -v idf.py >/dev/null 2>&1 \
  || die "idf.py が無い。先に ESP-IDF の export.sh を source する / source ESP-IDF's export.sh first"

if [ "$#" -eq 0 ]; then
  set -- build
fi

exec idf.py -C "$PROJECT_DIR" -B "$BUILD_PATH" \
  -D "SDKCONFIG=${BUILD_PATH}/sdkconfig" \
  -D IDF_TARGET=esp32s3 \
  -D "SDKCONFIG_DEFAULTS=${DEFAULTS}" \
  "$@"
