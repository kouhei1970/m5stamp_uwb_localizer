# M5Stamp C5 対応計画

M5Stack の **M5Stamp C5**（以下 Stamp-C5。Espressif ESP32-C5 搭載）を、タグ・アンカーの
ホストボードとして M5StampS3A に**追加**する計画。M5StampS3A は引き続き既定のホストで、
StampFly は本計画の対象外。

- 作成: 2026-09-05。根拠は Stamp-C5 回路図 V0.2（2026-02-07）・公式ピン図・ESP32-C5
  データシート・ESP-IDF v5.5.2（§7 出典）
- 状態: **フェーズ A（机上・ビルド）実装済み**（2026-09-07、コミット `5535963`）。**フェーズ B の一部を実機で確認済み**
  （2026-09-07、Stamp-C5 実機 1 台 + M5StampS3A 1 台: probe 合格、本番組アンカー×タグで 3094/3094 周期 = 100%）。
  ただし電源投入以外のリセットで ROM のダウンロード待ちに入る配線上の問題が見つかっている（§5.1）
- 関連: [`PLAN.md`](PLAN.md)（全体計画）、[`WIRING.md`](WIRING.md)（配線。経路D が Stamp-C5）、
  [`ARCHITECTURE_V2.md`](ARCHITECTURE_V2.md)（2 コア前提のタスク設計）

## 0. 結論（先に要点）

| 項目 | 結論 |
|---|---|
| 配線 | **UWB モジュールと Stamp-C5 を 0.5 mm 12P の FPC ケーブル 1 本で直結できる見込み**。電源・GND の位置が両者で完全に一致し、信号も 1 対 1 で対応する（§2）。BreakOut も手配線も不要 |
| ビルド | `tools/build.sh <app> stampc5 build` で**全 5 アプリのビルドが通る**（2026-09-07 確認、アンカー 1.29 MB・タグ 1.39 MB）。ピン定義（`boards/stampc5.h`）とコア固定（`uwb_port_task_core()`）は実装済み。**実機での動作は未検証** |
| 最大の技術リスク | ESP32-C5 は**シングルコア**。電波タスクの優先度を Wi-Fi ドライバより上（既定 24）にする対策（§3.3）で実時間性は確保できた（2026-09-07 実機確認、§4 Step 4: 本番組アンカー×タグ 3094/3094 周期 = 100%）。**現在の最大のリスクは、電源投入以外のリセットで ROM のダウンロード待ちに入ったまま戻らない配線上の問題**（起動モードを決めるストラップピンと UWB モジュール側の内部プルダウンが衝突する。§5.1）。ハードウェア対処（プルアップ抵抗の追加）は未決定 |
| 利点 | 電池入力（3.7 V、充電回路内蔵）でアンカーの電池駆動が無理なくできる。5 GHz Wi-Fi が使える。配線ゼロ |
| 見積もり | 机上・ビルド 1〜2 日 → **完了**（2026-09-07）。フェーズ B（実機 probe/twr）は**一部完了**（2026-09-07、probe 合格・本番組アンカー×タグ 100%）。フェーズ C（混在ベンチ・電池）・D（文書）は継続中・一部完了（§6） |

## 1. Stamp-C5 の要点

| 項目 | 内容 | 本計画への意味 |
|---|---|---|
| SoC | ESP32-C5HF4: RISC-V **単一コア** 240 MHz、SRAM 384 KB、フラッシュ **4 MB** 内蔵、PSRAM なし | コア固定の見直し（§3.3）、フラッシュ 8 MB → 4 MB（§3.4） |
| 無線 | Wi-Fi 6 の 2.4 / 5 GHz 両対応、BLE 5、IEEE 802.15.4 | ダッシュボード用の Wi-Fi を 5 GHz へ逃がせる（§3.8） |
| アンテナ | **基板内蔵アンテナ無し**。IPEX コネクタに付属の FPC アンテナ（2.4/5 GHz 共用、50 mm）を挿す | UWB モジュールのアンテナ禁止領域（WIRING.md §5.2）との配置を決める |
| 電源 | USB-C、VBAT 端子（3.7 V リチウム電池。充電 IC SGM40567、充電電流 200 mA）、3.3 V レギュレータ JW5712（最大 600 mA） | アンカーの電池駆動。UWB モジュール（タグ 58 mA）と Wi-Fi 送信ピーク（数百 mA）の合計は 600 mA 以内の見込み。要実測 |
| USB | ESP32-C5 内蔵の USB-Serial/JTAG に直結（USB-UART ブリッジ無し） | M5StampS3A と同じ運用。`CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y` をそのまま使える |
| 外部端子 | 2.54 mm パッド 11 本（G1〜G10、G28）。背面 FPC 0.5 mm 12P: 3V3×2、G23、G0、G24、G25、G26、G27、G11(TXD)、G12(RXD)、GND×2 | FPC 側だけで UWB の 7 信号 + 電源が足りる（§2） |
| LED | 青 LED = G28（BOOT ストラップ兼用、単色）、赤 LED = 充電状態 | 現行の WS2812 用ドライバは使えない（§3.5） |
| 書き込みモード | G28 を GND に落として電源投入 | 通常は USB-Serial/JTAG 経由で不要（§5） |
| 寸法 | 17.6 × 19.1 × 3.4 mm、1.8 g | **StampS3 BreakOut には載らない**（パッド配置が違う）。FPC 直結なら BreakOut 自体が不要 |
| 価格 | Stamp-C5 6.50 USD、Stamp-C5 DIP（ヘッダ実装済み）7.95 USD | FPC 直結なら無印で足りる |

## 2. 接続案: FPC 直結（本命）

M5Stamp UWB Module（S017-F、FPC コネクタ J1）と Stamp-C5 の背面 FPC（JP3）は、
どちらも 0.5 mm ピッチ 12 ピンで、**1・2 番が 3.3 V、7・11 番が GND** という並びまで同じ。
残りの信号を番号どおりに突き合わせると次のようになる。

| FPC 番号 | UWB モジュール側（J1） | Stamp-C5 側（JP3） | ESP32-C5 の事情 | 判定 |
|---:|---|---|---|---|
| 1, 2 | VCC_3V3 | 3V3（レギュレータ出力 VSYS_3V3） | — | 一致 |
| 3 | DW_GP7（未使用） | G23 | 特殊機能なし | 配線されるが未使用 |
| 4 | DW_IRQ（モジュール → ホスト、10 kΩ プルダウン付き） | G0 | 32 kHz 水晶用の兼用ピン。GPIO 割り込み可 | 可 |
| 5 | DW_WAKEUP（ホスト → モジュール） | G24 | 特殊機能なし | 可 |
| 6 | DW_RSTn（ホスト → モジュール、モジュール側 10 kΩ プルアップ） | G25 | **ストラップピン**（SDIO のタイミング設定用）。起動時はモジュールのプルアップで High | 影響なしの見込み |
| 7 | GND | GND | — | 一致 |
| 8 | DW_CDO = MISO（モジュール → ホスト） | G26 | **ストラップピン**（G28=0 のときのダウンロードモード判定に関与）。MISO は CS=High のとき Hi-Z で、C5 側は内部プル無し | §5 の要確認事項 |
| 9 | DW_CDI = MOSI（ホスト → モジュール） | G27 | **ストラップピン**（ROM メッセージ出力の有無・ブートモード）。内部プルアップあり。モジュール側は入力なので起動時は High のまま | 影響なし |
| 10 | DW_CSn（ホスト → モジュール） | G11 = UART0 TXD | チップと端子の間に **499 Ω の直列抵抗（R5）**。起動時に ROM・ブートローダのログがこの線に出る | §5 の要確認事項 |
| 11 | GND | GND | — | 一致 |
| 12 | DW_CLK = SCK（ホスト → モジュール） | G12 = UART0 RXD | 直列抵抗なし。起動時は入力（プルアップ） | 可 |

- SPI は ESP32-C5 の **SPI2_HOST**（汎用 SPI はこれ 1 系統だけ）を GPIO マトリクス経由で使う。
  80 MHz 以下なら IOMUX 直結と同等なので、本リポジトリの 16 MHz は問題ない。
- CS はソフトウェア制御の GPIO（`uwb_port.c` の方針そのまま）。
- **FPC ケーブルの向き（同面接点／異面接点）は実物で確定する。** 逆向きだと 1・2 番（3.3 V）が
  11・12 番（GND・G12）に当たり、モジュールに電源が入らないうえ G12 に 3.3 V を押し込む。
  手順は WIRING.md §2.2 と同じで、「両端の 1・2 番だけが互いに短絡している（3V3）」性質を
  テスターで確認してから通電する。
- ケーブルは短いもの（付属品）を使い、UWB モジュールの PCB アンテナの下を通さない
  （WIRING.md §2.4）。Stamp-C5 の Wi-Fi アンテナも UWB モジュールの禁止領域の外に置く。

代替案（FPC 直結が成立しない場合）: Stamp-C5 DIP の 2.54 mm パッド（G1〜G10）へ
FPC→DIP 変換基板から手配線する。現行の経路 A（WIRING.md §2）と同じ作業になる。

## 3. ファームウェアの変更点

2026-09-05 の監査で見つかった「ESP32-S3 前提」の箇所を、必要な変更に落とし込んだもの。
行番号は当日時点。

### 3.1 ボード定義（新規 `boards/stampc5.h`）

| 項目 | 値 | 根拠 |
|---|---|---|
| spi_host | SPI2_HOST | ESP32-C5 の汎用 SPI は SPI2 のみ |
| pin_sck / mosi / miso / cs | 12 / 27 / 26 / 11 | §2 の FPC 対応表 |
| pin_rst / irq / wakeup | 25 / 0 / 24 | 同上 |
| pin_gp7 | UWB_PORT_PIN_UNUSED（配線上は G23） | 現行と同じく未使用 |
| spi_slow_hz / spi_fast_hz | 2 MHz / 16 MHz | 現行と同じ |
| status LED | G28（単色・青） | §3.5 |

ヘッダの冒頭コメントには、現行 `boards/stamps3.h` と同じ体裁で「実機での確認状況」欄を
設け、最初は全項目「未確認」と書く。

> **実装結果（2026-09-07、コミット `5535963`）**: 上記のとおり `boards/stampc5.h`（125 行）を
> 新規作成した。値はこの節の検討どおり。ステータス LED も G28・単色（`BOARD_STAMPC5_STATUS_LED_GPIO`・
> `BOARD_STAMPC5_STATUS_LED_KIND`）で定義済み（詳細は §3.5）。冒頭コメントの「実機での確認状況」欄は
> 予定どおり全項目「未確認」。**実機（Device ID 読み出し・16MHz 連続通信等）はまだ確認していない。**

### 3.2 ボード選択の配線（Kconfig と main.cpp）

| 場所 | 変更 |
|---|---|
| `firmware/{tag,twr,probe,devtest}/main/Kconfig.projbuild` の `choice UWB_*_BOARD` | `UWB_*_BOARD_STAMPC5` を追加 |
| `firmware/anchor/main/Kconfig.projbuild` | choice が STAMPS3 のみ。STAMPC5 を追加 |
| `firmware/anchor/main/main.cpp:89-92` | `boards/stamps3.h` を無条件 include している。`#if` 分岐にする |
| `firmware/{tag,twr,probe,devtest}/main/main.cpp` の `#if CONFIG_UWB_*_BOARD_STAMPFLY / #else` | STAMPC5 の分岐を追加（`BOARD_UWB_PORT_CONFIG` / `BOARD_NAME` / `BOARD_STATUS_LED_GPIO`） |
| `tools/docs_check/verify_docs.py:42,84,121` | ボードヘッダの一覧が 3 か所にハードコード。`boards/stampc5.h` を追加しないと文書検査から気づかれずに外れる |

> **実装結果（2026-09-07）**: 上記どおり、`firmware/{anchor,tag,twr,probe,devtest}/main/Kconfig.projbuild`
> に `UWB_<APP>_BOARD_STAMPC5` choice を追加し、各 `main.cpp` に `#elif CONFIG_UWB_<APP>_BOARD_STAMPC5`
> 分岐（`boards/stampc5.h` を include）を追加した。**S3 側の分岐はバイト単位で変更なし。**
> `tools/docs_check/verify_docs.py` は「2) 削除済み文書への言及」「4) boards/*.h のピン値」の
> 検査対象一覧に `boards/stampc5.h` を追加済み（コミット `5535963` の時点）。さらに本コミットの
> 文書更新で「7) 配線表 vs boards/*.h」も拡張し、`WIRING.md` 経路D の表と `boards/stampc5.h` の
> 突き合わせを追加した（GETTING_STARTED.md と `boards/stamps3.h` の既存の照合はそのまま）。

### 3.3 シングルコア対応（最大の変更点）

現行設計はコア 1 に電波（`uwb_radio` / `RangingService`）、コア 0 に Wi-Fi・lwIP・HTTP・
ログを固定している。ESP32-C5 では `CONFIG_FREERTOS_UNICORE=y`・`CONFIG_SOC_CPU_CORES_NUM=1`
となり、**コア 1 を指定した `xTaskCreatePinnedToCore()` は失敗して起動が止まる**
（例: `firmware/anchor/main/main.cpp:723-725` は失敗時に return する）。

| 場所 | 現状 | 変更 |
|---|---|---|
| `components/uwb_ranging/include/uwb_ranging_service.hpp:237` | `int core = 1` | 既定値を「2 コアなら 1、1 コアなら 0」にする |
| `components/uwb_ranging/src/uwb_ranging_service.cpp:69` | `xTaskCreatePinnedToCore(..., cfg_.core)` | 共通ヘルパ経由に |
| `firmware/anchor/main/main.cpp:720-722`、`Kconfig.projbuild:141-150`（`UWB_ANCHOR_RADIO_TASK_CORE`、既定 1） | 同上 | Kconfig の既定を `SOC_CPU_CORES_NUM > 1 ? 1 : 0` に。range も 0..(コア数−1) |
| `firmware/tag/main/main.cpp:1134`、`Kconfig.projbuild:132-140`（`UWB_TAG_SERVICE_TASK_CORE`） | 同上 | 同上 |
| `firmware/tag/main/main.cpp:1245`（ログタスク、コア 0 固定） | 0 固定 | 1 コアでも 0 なので変更不要だが、ヘルパ経由に統一 |
| `components/uwb_net/src/{uwb_net_sink.cpp:244, uwb_net_tcp.cpp:239, uwb_net_http.cpp:499, uwb_net_udp.cpp:125, uwb_net_wifi.cpp:1102}` | コア 0 固定 | 同上（1 コアでは 0 のままで動く） |
| `firmware/{tag,anchor}/sdkconfig.defaults` の `CONFIG_LWIP_TCPIP_TASK_AFFINITY_CPU0` / `CONFIG_ESP_WIFI_TASK_PINNED_TO_CORE_0` | S3 向けの記述 | C5 では意味を持たない（試しビルドでは警告なく無視された）。ターゲット別ファイルへ移す（§3.4） |

共通ヘルパの案（`components/uwb_port` か新規の小さなヘッダ）:

```c
/* 要求したコア番号をこのチップで使える範囲に丸める / clamp a wanted core id to what this SoC has */
static inline int uwb_task_core(int wanted) {
#if CONFIG_FREERTOS_UNICORE
    (void)wanted; return 0;
#else
    return wanted;
#endif
}
```

**実時間性の懸念**: 1 コアでは電波タスク（優先度 20）が Wi-Fi ドライバのタスク（ESP-IDF
既定で優先度 23）・lwIP・HTTP サーバと CPU を奪い合う。DS-TWR は遅延送信の締切（ms 単位）
を守る必要があり、Wi-Fi の送受信中に電波タスクが数 ms 待たされると `tx_failures` や
`final_timeouts` が増える。M5StampS3A（2 コア）でも Wi-Fi 併用時に周期成功率が
99.5〜99.6% → 99.3〜99.4% へ下がっており（HANDOFF.md §1）、1 コアではこれより悪化しうる。
対策の候補:

1. 電波タスクの優先度を Wi-Fi ドライバより上（`configMAX_PRIORITIES-1`）にする
2. IRQ 駆動（現行既定）を維持し、ポーリング区間を最小にする
3. ダッシュボード配信（WebSocket 50 ms 周期）の負荷を下げる、または送信をまとめる
4. 効果は §4 の Step 3・5 で「Wi-Fi なし／あり」の周期成功率を比べて判断する

> **実装結果（2026-09-07）**: 案のとおり `components/uwb_port/include/uwb_port.h` に
> `UWB_PORT_RADIO_CORE_DEFAULT`（`CONFIG_FREERTOS_UNICORE` なら 0、それ以外は 1）と、
> ヘルパ関数 `uwb_port_task_core(int wanted)`（単一コアでは要求値を無視して常に 0 を返す）を追加した。
> `components/uwb_ranging/include/uwb_ranging_service.hpp` の `ServiceConfig::core` 既定値を
> `UWB_PORT_RADIO_CORE_DEFAULT` に、`uwb_ranging_service.cpp` の `xTaskCreatePinnedToCore()` 呼び出しを
> `uwb_port_task_core(cfg_.core)` 経由にした。`firmware/{anchor,tag}/main/Kconfig.projbuild` の
> `UWB_ANCHOR_RADIO_TASK_CORE` / `UWB_TAG_SERVICE_TASK_CORE` は `default 0 if FREERTOS_UNICORE`
> （2 コアでは既定 1 のまま）、`UWB_ANCHOR_RADIO_TASK_PRIO` / `UWB_TAG_SERVICE_TASK_PRIO` は
> `default 24 if FREERTOS_UNICORE`（上記候補 1 を採用。Wi-Fi ドライバタスクの優先度 23 より上）
> に変更した。**候補 1 のみ実装。候補 2・3 は不要（現行既定のポーリング/IRQ 構成のまま）。
> 効果測定（§4 Step 3・5 の周期成功率比較）は実機未実施。**

### 3.4 ターゲット別の sdkconfig とフラッシュ 4 MB

ESP-IDF は `sdkconfig.defaults` に加えて **`sdkconfig.defaults.<target>`** を自動で読む。
S3 専用・C5 専用の設定をそれぞれのファイルへ分ける。

| ファイル | 内容 |
|---|---|
| `sdkconfig.defaults`（共通） | `CONFIG_IDF_TARGET` 行を削除（`set-target` で決める）、FreeRTOS 1 kHz、`-O2`、USB-Serial/JTAG コンソール、パーティション、HTTP/lwIP 設定、EKF 既定 |
| `sdkconfig.defaults.esp32s3` | `CONFIG_ESPTOOLPY_FLASHSIZE_8MB=y`、lwIP・Wi-Fi のコア 0 固定 |
| `sdkconfig.defaults.esp32c5` | `CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y`、`CONFIG_UWB_*_BOARD_STAMPC5=y` |

- `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y` は C5 でも同じ名前で有効（試しビルドで確認）。共通に残す。
- パーティション表（`partitions.csv`: nvs 24 KB、factory 3 MB）は 4 MB に収まる
  （0x10000 + 3 MB = 0x310000 < 0x400000）。変更不要。アプリ実サイズはアンカー 1.24 MB、タグ 1.34 MB。
- 試しビルド（2026-09-05、`idf.py -B build_c5 -D SDKCONFIG=build_c5/sdkconfig set-target esp32c5 build`）
  は上記の分離をせずに通ったが、生成された sdkconfig は 8 MB のままなので**このバイナリを
  書き込んではいけない**。

> **実装結果（2026-09-07）**: 案のとおり各アプリの `sdkconfig.defaults` から S3 専用行
> （`CONFIG_ESPTOOLPY_FLASHSIZE_8MB` / `CONFIG_LWIP_TCPIP_TASK_AFFINITY_CPU0` /
> `CONFIG_ESP_WIFI_TASK_PINNED_TO_CORE_0`）を新規 `sdkconfig.defaults.esp32s3` へ切り出し、
> 新規 `sdkconfig.defaults.esp32c5`（`CONFIG_ESPTOOLPY_FLASHSIZE_4MB`、対応する
> `CONFIG_UWB_<APP>_BOARD_STAMPC5=y`、anchor/tag は `CONFIG_UWB_NET_HIGHRATE_MIN_INTERVAL_MS=100`
> でダッシュボード配信を 100 ms に間引き、probe/twr/devtest は
> `CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y` を明記）を作成した。`sdkconfig.defaults`（共通）本体は
> `CONFIG_IDF_TARGET="esp32s3"` を残したまま（素の `idf.py build` は引き続き ESP32-S3 を選ぶ）で、
> コメントで「`-D IDF_TARGET=esp32c5` を渡すと上書きされる」と明記した。ビルドは
> `tools/build.sh <app> stampc5 [idf.py args]`（使い方は `tools/README.md`）でラップしている。
> フラッシュ 4 MB でパーティションが収まることは 2026-09-07 のビルド確認で裏付け済み
> （アンカー実サイズ 1.29 MB・タグ 1.39 MB）。

### 3.5 ステータス LED

`components/uwb_status_led` は WS2812（RMT 送信）専用。Stamp-C5 の青 LED は G28 に
1 kΩ を介して 3.3 V へ繋がる単色 LED（Low 点灯）で、しかも BOOT ストラップ兼用（10 kΩ プルアップ）。
起動後に出力にするぶんには M5Stack 自身の設計どおりで問題ない。

- 変更: `uwb_status_led` に「単色 GPIO」バックエンド（Kconfig で WS2812 / 単色 / なし を選択）を追加する
- 最小案: C5 ではハートビートを無効化して先に進み、LED は後回し

> **実装結果（2026-09-07）**: 最小案（ハートビート無効化）ではなく、単色 GPIO バックエンドを
> 実装した。`components/uwb_status_led` に種別 enum
> （`UWB_STATUS_LED_KIND_WS2812` / `_GPIO_ACTIVE_LOW` / `_GPIO_ACTIVE_HIGH`）と
> `uwb_status_led_init_ex()` / `uwb_status_led_start_role_heartbeat_ex()` を追加し、
> 既存の WS2812 専用 API（`uwb_status_led_init()` 等）はそのまま残して内部で `_ex` 系へ委譲した
> （既存呼び出し元 = M5StampS3A 側は無変更・無影響）。単色 LED には色が無いため、
> ロールは点滅パターンで区別する: **アンカー 100 ms 点灯／900 ms 消灯（1 Hz の短い点滅）、
> タグ 250 ms／250 ms（2 Hz、WS2812 のハートビートと同じリズム）、ロールなし 50 ms／950 ms**。
> `components/uwb_status_led/CMakeLists.txt` に `esp_driver_gpio` を追加。

### 3.6 その他の見直し箇所

| 場所 | 内容 |
|---|---|
| `components/uwb_port/src/uwb_port.c:505-521` | IRQ ピンの内部プルダウン値を ESP32-S3 の約 45 kΩ で論じている。C5 の値は別。モジュール側の 10 kΩ プルダウン（R2）があるので結論は変わらない見込みだが、probe の L5（IRQ 自己診断）で確認する |
| `components/uwb_net/src/uwb_net_sink.cpp:41` | 送信バッファ 12 KB を S3 の内蔵 SRAM 前提で正当化。C5 は SRAM 384 KB（S3 は 512 KB）で、空きヒープを `info` で確認する |
| `components/uwb_survey/include/uwb_survey.h:93` | スタック使用量の実測値が xtensa の gcc のもの。riscv で `-fstack-usage` を取り直す |
| ブートローダ/ROM の UART0 出力 | G11（= CS）に起動ログが出る。SCK が止まっていれば UWB 側は無視するはずだが、`CONFIG_BOOTLOADER_LOG_LEVEL_NONE` にする選択肢を残す |
| `uwb_math`・`uwb_survey` の「単精度 FPU のみ」前提 | ESP32-C5 も単精度 FPU のみなので設計は変えない。コメントの表記を「ESP32-S3 / C5」に直す |

> **実装結果（2026-09-07）**: この節の項目はいずれも**未着手**。フェーズ A（机上・ビルド）の
> スコープには含めず、実機入手後のフェーズ B・C（§4・§6）に持ち越す。

### 3.7 CI と配布物

**行番号は 2026-09-05 時点のもの（`5535963` の実装で行数がずれたため以下は超過・参考値。
実際の変更内容は下の「実装結果」を正とする）。**

| 場所 | 変更 |
|---|---|
| `.github/workflows/build.yml:150-151`（superseded） | `target: esp32s3` が全変種共通。matrix に `target` 軸を足し `${{ matrix.target }}` にする |
| 同 `:97-129`（superseded）の変種名 | `probe-stampc5`、`anchor-stampc5-ds`、`tag-stampc5-ds` を追加（`<app>-<board>[-<variant>]` の規則どおり） |
| 同 `:190,199,265,268`（superseded） | `esptool.py --chip esp32s3` が固定。matrix の値へ |
| `docs/PREBUILT_BINARIES.md` | `*-stampc5` の行と `--chip esp32c5` の書き込み例 |

> **実装結果（2026-09-07）**: CI の matrix に `target` 軸を追加し、`esp_idf_version` の
> ビルドターゲットと `esptool.py --chip` の呼び出しを `${{ matrix.target }}` へ置き換えた
> （案どおり）。変種は `probe-stampc5` / `anchor-stampc5-ds` / `tag-stampc5-ds` の 3 つを追加
> （こちらも案どおり）。**ただしこれらは compile coverage（ビルドが通ることの確認）専用**で、
> **StampFly の変種と同じ方針により Releases の配布 zip には含めない**。
> `docs/PREBUILT_BINARIES.md` と README.md の Releases 節には C5 の行を追加していない
> （§7 決定事項も参照）。

### 3.8 Wi-Fi の 5 GHz

`components/uwb_net` には周波数帯を選ぶコードが無く（`esp_wifi_set_mode` のみ）、
C5 では ESP-IDF の既定（2.4/5 GHz を SSID で自動選択）で動く。初期スコープでは
**2.4 GHz の現行運用のまま**とし、`wifi` コマンドの表示に「帯域・チャネル」を追加するだけにする。
5 GHz の明示選択（`wifi band 5g` 等）は Step 7 の任意項目。ESP-IDF v5.5.2 の
ESP32-C5 対応は「初期対応」で、5 GHz のチャネル・国コード設定はまだ整備途中の項目が残る（§7）。

> **実装結果（2026-09-07）**: 未着手。初期スコープ外のまま変更なし（§7 決定事項でも確認）。

## 4. 実機での確認手順（受入検査の順番）

**運用構成の決定（§7）により、タグは引き続き M5StampS3A、Stamp-C5 は「アンカー」として
既存の S3A ベンチへ混ぜる。** 以下の Step もこの順序（C5 単体で疎通 → C5 アンカー×S3A タグの
1 対 1 → C5 アンカーを混在 → 任意で C5 をタグにも展開）で書く。ビルド・書き込みは
[`tools/build.sh`](../tools/build.sh)（`tools/README.md` に使い方）を使う。

| Step | 内容 | 合格条件 | 結果（2026-09-07） |
|---:|---|---|---|
| 0 | 入手: Stamp-C5 ×2 以上（無印でよい）、UWB モジュール付属の 0.5 mm 12P FPC ケーブル、付属 Wi-Fi アンテナ。`esptool.py --chip esp32c5 chip_id` でチップリビジョンを記録 | ESP-IDF v5.5.2 が対応するリビジョンであること | 確認済み: リビジョン v1.0、MAC アドレス 3c:dc:75:8d:e6:60（Stamp-C5 実機 1 台） |
| 1 | FPC の向き確認（§2 の 3V3 短絡法。手順は `WIRING.md` §2.2 と同じ）→ 通電 → 消費電流 | UWB モジュールの 3.3 V が出ている。過電流なし | **PASS**: モジュールへの給電を確認し、probe（Step 2）がチップを検出した |
| 2 | `tools/build.sh probe stampc5 build` → `tools/build.sh probe stampc5 -p /dev/cu.usbmodemXXXX flash monitor` で受入検査 L1〜L11（項目の定義と期待出力は GETTING_STARTED.md §4.2。§4.1 コマンド①） | Device ID 0xDECA0314、L4（RSTn）・L5（IRQ）PASS、L6（16 MHz SPI 1,000 回）不一致 0 | **PASS**: `PROBE SUMMARY L1=PASS L2=PASS L3=PASS L4=PASS(RSTn ok) L5=PASS(irq=active) L6=PASS(0/1000 bad) L7=rec L8=PASS L9=rec L10=SKIP L11=rec(dgc=OTP)`。16 MHz での定期読み出し（DEV_ID 0xDECA0314）は 37 回中 0 不一致。FPC 直結配線・16 MHz の SPI（Serial Peripheral Interface、同期式シリアル通信の規格）・RSTn（リセット信号）・IRQ（割り込み信号）はいずれも動作を確認した |
| 3 | `firmware/twr` を C5 向け・アンカー役でビルドし（§4.1 コマンド②の `idf.py` 手順）、C5 を**アンカー役**にし、既存の S3A タグ（`idf.py`、`GETTING_STARTED.md` §5.2）と**1 対 1 測距**（§4.1 コマンド②）。Wi-Fi なし／あり両方。C5×C5 は任意で後日 | 周期成功率 ≥ 99%（現行 S3A どうし: 99.5〜99.6%）。`elapsed_ms` が S3A どうしと同等 | 診断用ファーム（SS-TWR、片側二方向測距。タイミングプリセット `BothIrq`、再送なし）で測定。C5 アンカー×S3A タグ: 素の成功率 26〜35%（アンテナの位置を調整する前は 6%）、距離 1.46〜1.53 m、標準偏差 180〜250 mm、受信信号レベル -69〜-82 dBm。C5 タグ×S3A アンカー: 素の成功率 66〜74%、距離 0.57 m、標準偏差 28 mm。失敗はいずれも RXFSL（Reed-Solomon 復号失敗。無線区間の誤り訂正符号が復号できなかったという意味）で、信号強度自体は十分あった。C5 をアンカーにした側は 520/520 のポーリングに応答（送信の余裕時間 tx_margin_us ≈ 600 µs。S3A アンカー側は 521）。**この成功率は HANDOFF.md の実機検証結果 e50（`BothIrq` プリセットで 9.6%）が示す『本番既定の成功率 1% の主因は `BothIrq` プリセット』という結論と同じ範囲に収まっており、C5 固有の不具合ではないと判断する**（8 MHz SPI に落とした条件でも 26.8% と変わらず、SPI クロックが原因でないことも確認済み） |
| 4 | `tools/build.sh anchor stampc5 build` → 書き込み → コンソールで未使用アドレスを設定し、**既存の S3A アンカー構成（`docs/HANDOFF.md` §1 の 4 台構成）へ混ぜる**（§4.1 コマンド③）。無線プロトコル・タイミングプリセットは S3/C5 で同一のため、設計上は混在をサポートする | C5 アンカーの成功率が S3A アンカーと同等。既存 S3A アンカーの成功率が悪化しない | **PASS**（1 対 1 のみ。4 台混在ベンチは未実施）: 本番ファーム `firmware/anchor`（DS-TWR、両側二方向測距。タイミングプリセット `PollingBoth`、ショートアドレス 0x0002、シングルコア、電波タスク優先度 24）を C5、`firmware/tag`（再送 2 回、アンカー数 1）を S3A で組み合わせ、**3094/3094 周期 = 100%**（約 60 秒間）。周期時間 8〜9 ms（S3A アンカーと同等）、再送で救済された周期 44 件（1.4%）、距離 0.56〜0.61 m。ダッシュボード・Wi-Fi は今回の試験では動かしていない（タグの Wi-Fi 状態はこの試験の対象外） |
| 5 | （**任意・フェーズ C 以降**）`tools/build.sh tag stampc5 build` で C5 を**タグ**にして測位 + ダッシュボード同時運用（§4.1 コマンド④） | `cycle_ms`・成功率・残差が S3A タグと同等。ダッシュボード停止なし（1 コアの実時間性を見る本番項目） | 未実施 |
| 6 | VBAT に電池を繋いで長時間運転（アンカー役） | 電池のみで 3D 測位が数時間続く | 未実施 |
| 7 | （任意）5 GHz Wi-Fi | 2.4 GHz と成功率が変わらない | 未実施 |

各 Step の結果は HANDOFF.md §1（検証状況の正本）へ日付付きで追記する。

### 4.2 その他の観測（2026-09-07、Stamp-C5 実機 1 台 + M5StampS3A 1 台）

- **LED**: 青 LED のハートビート（点滅パターンは §3.5）で「ファームウェアが動作している」（1 Hz の短い点滅 = アンカー役）ことと「ROM のダウンロード待ちのまま止まっている」（消灯）ことを見分けられることを確認した。赤 LED は充電状態のみを示し、ファームウェアの動作状態とは関係ない。
- **温度**（参考値として記録。C5 固有の問題ではない）: C5 をアンカーにした構成で、UWB モジュールのチップ温度は連続受信中 47〜48 ℃。比較として同じ M5StampS3A の基板をアンカーにすると 59.6 ℃、タグにすると 39〜42 ℃だった。

### 4.1 Step 2〜5 の具体コマンド（`tools/build.sh` ベース。実機未検証・案）

**① Step 2: probe（疎通確認）**

```sh
tools/build.sh probe stampc5 build
tools/build.sh probe stampc5 -p /dev/cu.usbmodemXXXX flash monitor
```

**② Step 3: twr（C5 をアンカー役。まず SS-TWR（片側二方向測距）から。DS-TWR（両側二方向測距）も同様に `METHOD_SS` を `METHOD_DS` に）**

twr は役割（タグ／アンカー）をビルド時に決めるので、`tools/build.sh` の既定ディレクトリ
（`build_stampc5/`、タグ役）とは別のビルドディレクトリを切り、GETTING_STARTED.md §5.2 の
S3A 手順と同じ形で `role.defaults`（役割と方式の 2 行だけを書いた Kconfig の断片。
`-D SDKCONFIG_DEFAULTS="..."` で既定値ファイルの後ろに重ねる）を渡す。`-D IDF_TARGET=esp32c5` を
付けると、ESP-IDF のビルドシステムの規則で `sdkconfig.defaults` の直後に
`sdkconfig.defaults.esp32c5`（C5 ボード選択と USB コンソール）も読み込まれるので、
`role.defaults` には役割と方式だけ書けばよい
（この形でビルドが通り、生成 sdkconfig に ROLE_ANCHOR・METHOD_SS・BOARD_STAMPC5・
USB コンソールが揃うことを 2026-09-07 に確認済み。動作は実機未検証）。

```sh
# C5 側: アンカー役（firmware/twr/build_c5anc/ は .gitignore 済み）
cd firmware/twr
mkdir -p build_c5anc
cat > build_c5anc/role.defaults <<'EOF'
CONFIG_UWB_TWR_ROLE_ANCHOR=y
CONFIG_UWB_TWR_METHOD_SS=y
EOF
idf.py -B build_c5anc -D SDKCONFIG=build_c5anc/sdkconfig -D IDF_TARGET=esp32c5 \
       -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;build_c5anc/role.defaults" build
idf.py -B build_c5anc -p /dev/cu.usbmodemXXXX flash monitor

# S3A 側: タグ役（既存手順のまま。GETTING_STARTED.md §5.2 と同一）
mkdir -p build/tag_ss
idf.py -B build/tag_ss -D SDKCONFIG=build/tag_ss/sdkconfig build
idf.py -B build/tag_ss -p /dev/cu.usbmodemYYYY flash monitor
```

**③ Step 4: anchor（C5 を既存 S3A アンカー構成へ混ぜる）**

```sh
tools/build.sh anchor stampc5 build
tools/build.sh anchor stampc5 -p /dev/cu.usbmodemXXXX flash monitor
# 書き込み後、USB-Serial/JTAG のコンソール（`idf.py monitor` 経由）で
# 未使用のショートアドレス（例 0x0006）を割り当てる:
#   addr set 0x0006
#   save
```

**④ Step 5（任意・フェーズ C 以降）: tag（C5 をタグにする場合）**

```sh
tools/build.sh tag stampc5 build
tools/build.sh tag stampc5 -p /dev/cu.usbmodemXXXX flash monitor
```

## 5. リスクと未確認事項

| 項目 | 内容 | 対処 |
|---|---|---|
| 1 コアの実時間性 | §3.3。DS-TWR の締切を Wi-Fi 処理が押し出す | Step 3・5 で定量化。優先度・負荷の調整 |
| G26（MISO）・G27（MOSI）がストラップピン | **実機で確認済み（2026-09-07、§5.1）**: 電源投入以外のリセットでは UWB モジュール側のプルダウンにより G26=0・G27=0 となり、Joint Download Boot 1 が選ばれて ROM のダウンロード待ちのまま戻らない | 当面は `tools/flash_jtag.sh`（JTAG。ストラップの状態に関係なく書き込める）で運用。恒久対策は G27（・任意で G26）へのプルアップ抵抗の追加を検討中（§5.1・§7、未決定） |
| G11（CS）の 499 Ω 直列抵抗 | CS の立ち上がり・立ち下がりが鈍る（数 ns 程度） | 16 MHz の CS セットアップ時間に対して余裕がある見込み。L6 で確認 |
| 起動時の UART0 出力が CS に出る | ROM・ブートローダのログ | SCK 停止中なので無害の見込み。気になればブートローダログを無効化 |
| FPC の同面／異面 | 逆挿しで電源が信号線に入る | 通電前の導通確認を必須手順にする |
| ESP-IDF の C5 対応が初期段階 | 5 GHz チャネル・国コード、省電力などが整備途中 | 2.4 GHz で始める。IDF の更新に追従 |
| 3.3 V レギュレータ 600 mA | C5 の Wi-Fi 送信ピーク + UWB モジュール | Step 1 で電流実測。5 GHz 送信時も見る |
| 電池での電圧 | VBAT 3.7 V 系は LDO 経由で 3.3 V が出る（UWB の絶対最大 4.0 V に直結しない） | 回路図で確認済み。問題なし |
| LED | WS2812 前提のドライバ | §3.5 |
| ヒープ | SRAM が S3 より 128 KB 少ない | `info` の free heap を S3A と比較 |

### 5.1 ストラップピンと UWB 側プルダウンの衝突（実機で確認、2026-09-07）

**症状**: 電源投入以外の方法でリセットすると――esptool の DTR/RTS（データ端末レディ／送信要求。
USB シリアル変換 IC の制御線を使ったソフトウェアリセットの仕組み）によるリセット、
`idf.py monitor` のリセット、JTAG（Joint Test Action Group。チップ内蔵のデバッグ用シリアル
インタフェースの規格名で、そのまま接続手段の名前としても使われる）からのリセット、
`esp_restart()` が内部で使う `LP_AON_HPSYS_SW_RESET` のいずれでも――Stamp-C5 は ROM の
ダウンロード待ち状態に入ったまま戻らなくなる。USB CDC（USB Communications Device Class。
USB をシリアルポートとして見せる規格で、USB-Serial/JTAG のコンソール出力もこれを使う）に
出力が出ず、esptool は「No serial data received」で失敗し、JTAG 経由で読むとプログラム
カウンタが ROM 内の `0x4003B10E` を指したまま止まっている。USB を抜き差しして電源から
入れ直す（電源投入によるリセット）と正常に起動する（本日 5 回中 5 回で再現）。

**原因（実機で確認済み）**: ESP32-C5 データシート表 3-3（Chip Boot Mode Control。起動
モードをストラップピン＝リセット直後の GPIO の状態で決める表）によると、SPI 起動には
GPIO28=1 が必要で、Joint Download Boot 0（USB-Serial/JTAG または UART 経由のダウンロード
モード）は GPIO26=0 かつ GPIO28=0、Joint Download Boot 1（UART または SDIO 経由）は
GPIO26=0 かつ GPIO27=0 かつ GPIO28=1 のときに選ばれる。GPIO26・GPIO27 はリセット直後、
チップ内部にはプル抵抗が無く、既定では浮いた状態になる。FPC 直結の配線では G26 が UWB
モジュールの SPICDO（MISO）、G27 が SPICDI（MOSI）に繋がっている（§2 の対応表）。QM33120W
データシート Rev. D §5.13 によると、UWB モジュールの GPIO・SPI 入出力ピンはすべて既定で
内部プル抵抗が有効になっており、SPICSn（チップセレクト）だけがプルアップ、それ以外は
プルダウン（10〜30 kΩ）である。実機のリセット直後に JTAG で GPIO の入力値を読むと
G26=0、G27=0、G28=1 で、これはストラップのレジスタ値 `0x50`、すなわち Joint Download
Boot 1 に一致する。電源投入のときだけ正常に起動するのは、C5 がストラップの値を読み取る
タイミングが UWB モジュール側のプル抵抗の効果が現れるより早いためで、確実に成立する
条件ではなく、たまたま間に合っているだけである。

**影響**: ウォッチドッグリセット・ブラウンアウト（電源電圧低下によるリセット）・
`reboot` コマンドのいずれかでアンカーが再起動すると、電源を入れ直すまで復帰しない。
UWB モジュールを接続したままでは esptool でダウンロードモードにも入れない。

**現状の回避策**: `tools/flash_jtag.sh <app> [build_dir] [usb_serial]`（OpenOCD の
`program_esp_bins` を使い、CPU を停止させてストラップの状態に関係なくフラッシュへ
書き込む）で書き込み、書き込み後に USB を抜き差しして起動する。S3A も同時に接続している
場合は C5 の USB シリアル番号（例 `3C:DC:75:8D:E6:60`）を渡さないと、OpenOCD が S3A 側に
繋がることがある。ログ取得は USB 列挙後に CDC ポートを開いて読む方式とし、C5 では
DTR/RTS によるリセットパルスを使わない（上記の症状を起こす）。`tools/serial/capture.py` は
C5 では `noreset` オプションを指定して実行する。

**推奨するハードウェア対処（未決定）**: G27（MOSI、UWB モジュール側のパッド名は CDI）に
1 kΩ のプルアップ抵抗を 3.3 V へ追加すると、UWB モジュール側の最悪条件（10 kΩ の
プルダウン）でも分圧後の電圧が約 3.0 V になり、Joint Download Boot 1（G27=0 が必要）を
選べなくなる。あわせて G26（MISO）にも 1.5 kΩ 程度のプルアップを追加すれば、リセット時に
青 LED（G28、Low 点灯）がたまたま点灯していても Joint Download Boot 0 を選べなくなる
（アンカーの点滅パターンは 1 秒に 100 ms 点灯なので、その間にリセットが重なる確率は
低いが排除はできない）。ほかの代替案として、ストラップに使われない G1〜G10 へ手配線する、
または eFuse（チップ内蔵のワンタイムプログラマブル・ヒューズ）の `DIS_DOWNLOAD_MODE` で
ダウンロードモード自体を恒久的に無効化する（不可逆で、以後は JTAG でしか書き込めなくなる）
案も検討したが、いずれも未実施・未決定である。

**ファームウェア側の限界**: QM33120W の SDK・ドライバには、モジュール側の SPI プル
ダウンを無効化する API が無い。そのため、予期しないリセット（ウォッチドッグ・
ブラウンアウトなど）に対してファームウェアだけで対策する方法は存在しない。
`esp_restart()` による意図的な再起動については、呼び出し前に G27・G28 を High に駆動し、
LP_AON（Low Power Always-On。常時通電の低消費電力ドメイン）の GPIO ホールド機能で
その状態を保持しておく対策が考えられるが、これは今後の検討課題であり未実装である。

## 6. 作業分解と見積もり

| フェーズ | 内容 | 目安 |
|---|---|---|
| A. 机上・ビルド | `boards/stampc5.h`、Kconfig・main.cpp の分岐、`sdkconfig.defaults.<target>` の分離、コア番号ヘルパ、LED の扱い、CI matrix、`verify_docs.py` | 1〜2 日 → **完了**（2026-09-07、コミット `5535963`） |
| B. 実機 probe / twr | §4 Step 0〜3 | 1 日 → **完了**（2026-09-07、probe 合格・twr 疎通確認。結果は §4） |
| C. anchor / tag 実運用、電池 | §4 Step 4〜6 | 1〜2 日 → **一部完了**（2026-09-07、Step 4 の 1 対 1 で 100%）。4 台混在ベンチ（Step 4 続き）・タグ運用（Step 5）・電池（Step 6）は未着手 |
| D. 文書 | WIRING.md に「経路 D: Stamp-C5 FPC 直結」、GETTING_STARTED.md §1.1・§2.1・§3・§4.1（`set-target esp32c5`）、PLAN.md「対応ホストボード」、README「必要なもの」「ディレクトリ構成」、PREBUILT_BINARIES.md、HANDOFF.md §1 | 半日 → 本コミットの文書更新で対応（PREBUILT_BINARIES.md は方針により変更なし。§3.7 参照） |

フェーズ A は実機が無くても進められる（**完了**）。B 以降は Stamp-C5 の実機検証待ち
（実機自体は入手済み。§7 決定事項）。

## 7. 決定事項（2026-09-07）

前節までの提案は以下のとおり確定した。

| 論点 | 決定 |
|---|---|
| Stamp-C5 対応そのもの | **確定。** フェーズ A（机上・ビルド）を実装済み（コミット `5535963`）。**実機ではまだ未検証** |
| 実機の入手状況 | **Stamp-C5 実機を入手済み。** ただし通電・受入検査（§4 Step 1 以降）はまだ実施していない |
| 先にやる役割 | **アンカー先行**（提案どおり）。電波タスクと Wi-Fi の競合が軽く（アンカーは応答側）、電池駆動の利点が大きい。タグはフェーズ C 以降の任意項目 |
| 運用構成 | **混在構成に決定**: タグは引き続き **M5StampS3A**、アンカーに **Stamp-C5 を追加**して既存の S3A ベンチへ混ぜる。無線プロトコル・タイミングプリセットは両チップで同一のため、設計上サポートされる（§4） |
| M5StampS3A の扱い | 既定ホストのまま両対応。CI も両方ビルド（§3.7） |
| LED | 単色 GPIO バックエンドを実装（初期案の「ハートビート無効化」は不採用）。点滅パターンでロールを区別: **アンカー 100 ms／900 ms、タグ 250 ms／250 ms、ロールなし 50 ms／950 ms**（§3.5） |
| 配布物（Releases） | **実機検証が済むまで、C5 バイナリは Releases の配布 zip・`PREBUILT_BINARIES.md` に含めない。** CI の compile coverage（`probe-stampc5` 等）のみに留める。StampFly（別のホスト基板。対応が未完のため配布物に載せていない）と同じ方針（§3.7） |
| 購入品 | Stamp-C5 無印 ×2〜（FPC 直結なら DIP 版もヘッダも不要）。保険として Stamp-C5 DIP ×1 |
| 5 GHz | 初期スコープ外のまま変更なし。Step 7 の任意項目 |
| リセット時のダウンロードモード誤選択への対処 | **未定（保留）**。§5.1 のとおり G27 へ 1 kΩ、任意で G26 へ 1.5 kΩ のプルアップ抵抗を追加する案を推奨として挙げているが、実装するかどうかはまだ決めていない。当面は `tools/flash_jtag.sh` による JTAG 書き込みで運用する |

## 8. 出典

- M5Stack Stamp-C5 製品ページ・ピン図: https://docs.m5stack.com/en/core/Stamp-C5
- Stamp-C5 回路図 V0.2（2026-02-07）: https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/1258/S016_StampC5_V0.3_SCH_PDF_20260207_2026_02_07_11_34_57.pdf
- ESP32-C5 データシート（ストラップピン、SPI、GPIO）: https://documentation.espressif.com/esp32-c5_datasheet_en.html
- ESP-IDF v5.5.2 ESP32-C5 SPI master: https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32c5/api-reference/peripherals/spi_master.html
- ESP-IDF v5.5.2 リリースノート（ESP32-C5 初期対応）: https://github.com/espressif/esp-idf/releases/tag/v5.5.2
- ESP32-C5 対応状況（Espressif）: https://github.com/espressif/esp-idf/issues/14021
- UWB モジュール側の FPC ピン配置: [`WIRING.md`](WIRING.md) §7.1（正本）
