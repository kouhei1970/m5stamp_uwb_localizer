# tools/

ベンチマークと補助スクリプトの置き場です。**ホスト側テストは
[`tests/`](../tests/) を見てください**（`tests/host/loc` / `tests/host/pipeline` /
`tests/host/survey`、`make -C tests test strict float` で一括実行）。

| ディレクトリ | 内容 |
|---|---|
| [`build.sh`](build.sh) | M5StampS3A / M5Stamp C5 のどちらでも同じ書式で build/flash する共通ラッパー（下記） |
| [`flash_jtag.sh`](flash_jtag.sh) | M5Stamp C5 を JTAG（OpenOCD）経由で書き込むスクリプト。電源投入以外のリセットで ROM のダウンロード待ちに入ったまま戻らない配線上の問題（`docs/PLAN_STAMPC5.md` §5.1）があるときに使う（下記） |
| [`bench_loc/`](bench_loc/) | 測位ソルバ（`components/uwb_loc`）のマイクロベンチマーク（`make bench`） |
| [`serial/`](serial/) | 実機のシリアルログ採取・集計スクリプト（`capture.py` / `capture_reenum.py` / `twr_stats.py`） |
| [`ekf_sweep.py`](ekf_sweep.py) | タグの EKF（`components/uwb_loc/src/uwb_ekf.c`）を PC 上で再現し、記録済みの WebSocket キャプチャに対して Q（`sigma_a`）・R（`sigma_r`）・棄却ゲートを掃引する。`python3 tools/ekf_sweep.py <raw> --sigma-a 0.2,0.5 --sigma-r 0.05,0.1 --gate 3,4`、`--validate` で実機の lv3 出力と突き合わせ |

## `build.sh`: ボードを跨いだ build/flash

`firmware/<app>/` へ `cd` して素の `idf.py` を使う既存の手順（M5StampS3A 向け）は
そのまま使えます。`build.sh` はそこに M5Stamp C5 向けのビルドを重ねるための
薄いラッパーで、S3 側の挙動は一切変えません。

```
tools/build.sh <app> <board> [idf.py の引数...]
  app   : anchor | tag | twr | probe | devtest
  board : stamps3 | stampc5

例:
  tools/build.sh tag stampc5 build
  tools/build.sh tag stampc5 -p /dev/cu.usbmodem1101 flash monitor
  tools/build.sh anchor stamps3 build        # cd firmware/anchor && idf.py build と同じ
```

- `stamps3` は `cd firmware/<app> && idf.py "$@"` と完全に同一（既存の `build/` と
  `sdkconfig` をそのまま使う）。
- `stampc5` は別ビルドディレクトリ `build_stampc5/` と別 sdkconfig を使い、
  `-D IDF_TARGET=esp32c5` を渡す。ESP-IDF が `sdkconfig.defaults` の後に
  `sdkconfig.defaults.esp32c5`（存在すれば）を自動で読み込む。引数を省略すると
  `build` が既定になる。
- `idf.py` が PATH に無ければ `${IDF_PATH:-$HOME/esp/esp-idf}/export.sh` を
  静かに読み込もうとし、それでも無ければエラーで案内する。
- C5 のビルドをやり直したいときは `idf.py fullclean` するか、`build_stampc5/` を
  削除する（`firmware/*/build_*/` は既に `.gitignore` 済み）。

## `flash_jtag.sh`: M5Stamp C5 を JTAG で書き込む

UWB モジュールを FPC で直結した Stamp-C5 は、電源投入以外のリセット（esptool の
リセット、`idf.py monitor` のリセット、`esp_restart()` など）をすると ROM のダウンロード
待ちに入ったまま戻らなくなり、`idf.py flash`（`build.sh ... flash` も同じ）が失敗します
（起動モードを決めるストラップピンと UWB モジュール側の内部プルダウンが衝突するためです。
原因の詳細は `docs/PLAN_STAMPC5.md` §5.1、`docs/WIRING.md` §4.5.5 を参照してください。
2026-09-07 に実機で確認済みです）。JTAG（Joint Test Action Group。チップ内蔵のデバッグ用
インタフェース）は CPU を停止させてフラッシュに直接書き込むため、この問題の影響を受けません。

```
tools/flash_jtag.sh <app> [build_dir] [usb_serial]
  app        : anchor | tag | twr | probe | devtest
  build_dir  : 既定 build_stampc5（tools/build.sh <app> stampc5 の出力）
  usb_serial : USB JTAG デバイスが複数あるとき対象を選ぶ（例 3C:DC:75:8D:E6:60）。
               M5StampS3A と Stamp-C5 を同時に繋いだときは必須（省略すると
               S3A 側に繋がることがある）

例:
  tools/build.sh anchor stampc5 build && tools/flash_jtag.sh anchor
  tools/flash_jtag.sh twr build_c5anc 3C:DC:75:8D:E6:60
```

- 内部では OpenOCD の `program_esp_bins`（書き込み＋検証）を使う。`openocd` が PATH に
  無ければ `build.sh` と同様に ESP-IDF の `export.sh` を静かに読み込もうとする。
- **書き込み後はアプリが自動で起動しないため、USB を抜き差しして（電源投入で）起動する。**
- シリアルログを取るときは、C5 では `tools/serial/capture.py ... noreset` のように
  `noreset` を指定し、DTR/RTS（USB シリアル変換 IC の制御線を使ったリセットの仕組み）
  によるリセットパルスを使わないようにする（使うと上記と同じ症状になる）。
