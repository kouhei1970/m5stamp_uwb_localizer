#!/usr/bin/env bash
# tools/flash_jtag.sh — M5Stamp C5 (ESP32-C5) へ JTAG 経由で書き込む。
#
# Stamp-C5 に UWB モジュールを FPC 直結した構成では、電源投入以外のリセット
# （esptool の DTR/RTS リセットを含む）で ROM のダウンロード待ちに入ってしまい
# esptool では書き込めない（docs/PLAN_STAMPC5.md §5「ストラップピンと UWB 側
# プルダウンの衝突」）。USB Serial/JTAG は JTAG も兼ねるので、OpenOCD で CPU を
# 止めてフラッシュに書く経路はストラップに依存せず常に使える。
# 書き込み後はアプリが自動では起動しないので、USB を抜き差し（電源投入）する。
#
# tools/flash_jtag.sh — flash an M5Stamp C5 over JTAG (OpenOCD). With the UWB
# module on the FPC, every reset other than power-on lands in the ROM download
# wait (strap pins vs. the module's SPI pull-downs), so esptool cannot connect;
# JTAG halts the CPU and programs flash regardless of straps. Power-cycle
# (re-plug USB) afterwards to run the new image.
#
# 使い方 / usage:
#   tools/flash_jtag.sh <app> [build_dir] [usb_serial]
#     app        : anchor | tag | twr | probe | devtest
#     build_dir  : 既定 build_stampc5（tools/build.sh <app> stampc5 の出力）
#     usb_serial : USB JTAG デバイスが複数あるとき対象を選ぶ（例 3C:DC:75:8D:E6:60、
#                  `ioreg -p IOUSB -l | grep "USB Serial Number"` で確認）。
#                  S3 と C5 を同時に繋いだときは必須（省略すると S3 に繋がりうる）。
# 例 / examples:
#   tools/build.sh anchor stampc5 build && tools/flash_jtag.sh anchor
#   tools/flash_jtag.sh twr build_c5anc 3C:DC:75:8D:E6:60

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd -P)"

if [ "$#" -lt 1 ]; then
  sed -n '/^# 使い方/,/^$/p' "$0" >&2
  exit 2
fi

app="$1"
build_dir="${2:-build_stampc5}"
usb_serial="${3:-}"

case "$app" in
  anchor | tag | twr | probe | devtest) ;;
  *) echo "error: 不明な app '$app' / unknown app" >&2; exit 2 ;;
esac

app_dir="${REPO_ROOT}/firmware/${app}"
if [ ! -f "${app_dir}/${build_dir}/flasher_args.json" ]; then
  echo "error: ${app_dir}/${build_dir}/flasher_args.json が無い。先に tools/build.sh ${app} stampc5 build" >&2
  echo "error: no flasher_args.json in ${build_dir}; build first" >&2
  exit 1
fi

if ! command -v openocd >/dev/null 2>&1; then
  idf_export="${IDF_PATH:-$HOME/esp/esp-idf}/export.sh"
  # shellcheck disable=SC1090
  [ -f "$idf_export" ] && . "$idf_export" >/dev/null 2>&1 || true
fi
if ! command -v openocd >/dev/null 2>&1; then
  echo "error: openocd が見つからない。ESP-IDF の環境を読み込むこと / openocd not found" >&2
  exit 1
fi

cd "$app_dir"
args=()
if [ -n "$usb_serial" ]; then
  args+=(-c "adapter serial ${usb_serial}")
fi
args+=(-f board/esp32c5-builtin.cfg -c "program_esp_bins ${build_dir} flasher_args.json verify exit")

echo "+ (cd firmware/${app} && openocd ${args[*]})"
if openocd "${args[@]}" 2>&1 | grep -E "esp_usb_jtag: serial|Flashing \"|Verify OK|Verify failed|Error|Flashing done"; then
  :
fi
echo "書き込み完了。USB を抜き差しして起動する（リセットでは起動しない） / done: re-plug USB to boot"
