/**
 * @file stampc5.h
 * @brief Board pin definition for M5Stamp C5 (ESP32-C5HF4, single-core
 *        RISC-V, no PSRAM, 4MB on-package flash) as the host board driving a
 *        Qorvo QM33120W/DW3720 (M5Stamp UWB Module) module via
 *        components/uwb_port.
 *
 * ============================================================
 * 実機での確認状況 (2026-09-07, 実機未検証 — Stamp-C5 本体は未入手。
 * docs/PLAN_STAMPC5.md の机上検討のみに基づく)
 *
 *   未確認 SCK=G12 / MOSI=G27 / MISO=G26 / CS=G11
 *          FPC 直結案（下表）どおりの番号。実機での Device ID 0xDECA0314
 *          読み出し・16MHz 連続通信は未検証。
 *
 *   未確認 RST=G25 / IRQ=G0
 *          RSTn 機能検査 (probe L4)・IRQ 自己診断 (probe L5) とも未実施。
 *
 *   未確認 WAKEUP=G24
 *          WAKEUP 検査 (probe L10) は未実施。未配線時と同じ CS パルス
 *          フォールバック経路でしか裏付けが取れていない。
 * ============================================================
 *
 * ■ 接続案: FPC 直結 (docs/PLAN_STAMPC5.md §2、本命)
 * M5Stamp UWB Module (S017-F, FPC コネクタ J1) と Stamp-C5 背面 FPC (JP3) は
 * どちらも 0.5mm ピッチ 12 ピンで、1・2 番が 3.3V、7・11 番が GND という
 * 並びまで一致する。BreakOut も手配線も不要で、番号どおりに 1 本の FPC
 * ケーブルで直結できる見込み（回路図 V0.2 上の検討であり、FPC の
 * 同面/異面や実測はすべて未確認）。
 *
 * | FPC番号 | UWBモジュール側(J1)        | Stamp-C5側(JP3) | 備考 |
 * |---:|---|---|---|
 * |  1, 2 | VCC_3V3                    | 3V3 (VSYS_3V3)   | 一致 |
 * |  3    | DW_GP7 (未使用)            | G23              | 配線されるが未使用 (pin_gp7 = UWB_PORT_PIN_UNUSED) |
 * |  4    | DW_IRQ (module→host, 10kΩ pull-down 付き) | G0   | 32kHz水晶と兼用のピンだがGPIO割り込み可 |
 * |  5    | DW_WAKEUP (host→module)    | G24              | 特殊機能なし |
 * |  6    | DW_RSTn (host→module, module側10kΩ pull-up) | G25 | **ストラップピン**(SDIOタイミング設定用)。起動時はmodule側pull-upでHigh |
 * |  7    | GND                        | GND              | 一致 |
 * |  8    | DW_CDO = MISO (module→host)| G26              | **ストラップピン**(G28=0時のダウンロードモード判定に関与)。CS=Highの間はHi-Z |
 * |  9    | DW_CDI = MOSI (host→module)| G27              | **ストラップピン**(ROMメッセージ出力有無・ブートモード)。内部pull-up、module側入力なので起動時はHighのまま |
 * | 10    | DW_CSn (host→module)       | G11 = UART0 TXD  | チップ-端子間に499Ω直列抵抗(R5)。起動時ROM/ブートローダのログがこの線に出る |
 * | 11    | GND                        | GND              | 一致 |
 * | 12    | DW_CLK = SCK (host→module) | G12 = UART0 RXD  | 直列抵抗なし。起動時は入力(pull-up) |
 *
 * ■ G11/G12 が UART0 と重なることの帰結 (重要)
 * G11 = UART0 TXD、G12 = UART0 RXD。ブートローダ/ROM の起動ログは UART0
 * (=G11=CS) に出る。したがって本ボードのコンソールは **UART0 を使えず、
 * 必ず USB-Serial/JTAG (`CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y`) にすること**
 * （firmware/{probe,twr,devtest}/sdkconfig.defaults.esp32c5 で設定）。
 * SCK (G12) が停止していれば UWB モジュール側は無視するはずだが未検証。
 *
 * ■ ストラップピンの扱い (G0 / G25 / G26 / G27)
 * - G0: 32kHz 水晶用の兼用ピン。GPIO 割り込み(IRQ)として使うのは問題ない
 *   見込みだが、水晶を実装した個体では要再確認。
 * - G25 / G26 / G27: いずれも ESP32-C5 のブートストラップピン
 *   (SDIO タイミング / ダウンロードモード判定 / ROM メッセージ出力)。
 *   書き込みは USB-Serial/JTAG 経由（G28 の BOOT ストラップ操作のみで足りる）
 *   で行い、これら 3 本のストラップには依存しない運用を前提とする。
 *
 * ■ 実機構成 (Stamp-C5 単体、BreakOut 相当品は存在しない)
 * Stamp-C5 は StampS3 BreakOut のような変換基板が無いため、UWB モジュールの
 * FPC ケーブルを Stamp-C5 背面 JP3 へ直結する運用のみを想定する。
 * 出典: https://docs.m5stack.com/en/core/Stamp-C5、docs/PLAN_STAMPC5.md §2
 */
#pragma once

#include "uwb_port.h"

/*
 * 対象ボード: M5Stamp C5 (ESP32-C5HF4)。RISC-V 単一コア 240MHz、SRAM
 * 384KB、内蔵フラッシュ 4MB (M5StampS3A は 8MB)、PSRAM なし。
 *
 * SPI は ESP32-C5 の汎用 SPI が SPI2_HOST の 1 系統のみのため、GPIO
 * マトリクス経由で SCK/MOSI/MISO を配線する (IOMUX ネイティブ結線は
 * 使わない)。80MHz 以下では GPIO マトリクス経由でも IOMUX 直結と同等の
 * 信号品質になるため、本リポジトリの 16MHz 動作には問題ない見込み。
 * 出典: ESP-IDF v5.5.2 esp32c5 SPI master ドキュメント (docs/PLAN_STAMPC5.md §8)。
 *
 * CS はソフトウェア制御の GPIO (uwb_port.c の方針そのまま、他ボードと同じ)。
 */
/*
 * ステータス LED: G28 の単色青 LED (active-Low、1kΩ 直列で 3.3V へ)。
 * Single-colour blue LED on G28, active-Low through a 1kΩ series resistor to
 * 3.3V. **この G28 は BOOT ストラップと兼用** (書き込みモードへ入れるには
 * G28 を GND に落として電源投入する)。起動が完了しGPIO出力に切り替える
 * ぶんにはM5Stack自身の設計どおりで問題ない見込みだが、起動シーケンス中の
 * 誤点灯・誤操作の余地がある点は他ボードのステータスLEDと異なる。
 * WS2812 (フルカラー、components/uwb_status_led の既定バックエンド) ではない
 * ので、uwb_status_led の「単色 GPIO (Low 点灯)」バックエンドを使う。色が
 * 無いぶん役割は点滅パターンで見分ける (アンカー 100 ms 点灯/900 ms 消灯、
 * タグ 250/250 ms。uwb_status_led.h 参照)。
 * Not a WS2812, so the single-colour active-Low GPIO backend of
 * uwb_status_led is used; without colour the role is told apart by the
 * blink pattern (anchor 100 ms on / 900 ms off, tag 250/250 ms).
 * BOARD_STAMPC5_STATUS_LED_KIND は uwb_status_led.h の列挙子名をそのまま
 * 置くだけのトークンで、このヘッダは uwb_status_led.h に依存しない。
 * BOARD_STAMPC5_STATUS_LED_KIND is only a token naming the enumerator in
 * uwb_status_led.h; this header does not depend on that component.
 */
#define BOARD_STAMPC5_STATUS_LED_GPIO 28
#define BOARD_STAMPC5_STATUS_LED_KIND UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW

#define BOARD_STAMPC5_UWB_PORT_CONFIG                                   \
    {                                                                    \
        .spi_host     = SPI2_HOST,                                      \
        .pin_sck      = 12, /* G12 = UART0 RXD。FPC#12 = DW_CLK, docs/PLAN_STAMPC5.md §2 */ \
        .pin_mosi     = 27, /* G27: ストラップピン(ROMメッセージ出力)。FPC#9 = DW_CDI, docs/PLAN_STAMPC5.md §2 */ \
        .pin_miso     = 26, /* G26: ストラップピン(ダウンロードモード判定)。FPC#8 = DW_CDO, docs/PLAN_STAMPC5.md §2 */ \
        /* G11: FPC#10 = DW_CSn。UART0 TXD と共用で、499Ω直列抵抗(R5)経由。
         * 本ドライバはCSを素のGPIOとしてソフトウェア制御するので、UART0との
         * 共用自体はCS制御に影響しない（ただしコンソールはUSB-Serial/JTAG
         * 必須。本ヘッダ冒頭コメント参照）。 */ \
        .pin_cs       = 11, /* G11 = UART0 TXD, docs/PLAN_STAMPC5.md §2 */ \
        .pin_rst      = 25, /* G25: ストラップピン(SDIOタイミング)。FPC#6 = DW_RSTn, docs/PLAN_STAMPC5.md §2 */ \
        .pin_irq      = 0,  /* G0: 32kHz水晶と兼用。FPC#4 = DW_IRQ, docs/PLAN_STAMPC5.md §2 */ \
        .pin_wakeup   = 24, /* G24: 特殊機能なし。FPC#5 = DW_WAKEUP, docs/PLAN_STAMPC5.md §2 */ \
        /* GP7 (モジュール pin 5, FPC#3) は G23 へ配線されるが、本ドライバの
         * どのファームからも読まない (uwb_port_read_gp7() の呼び出し箇所が
         * 無い。boards/stamps3.h の同コメント参照)。UWB_PORT_PIN_UNUSED の
         * ままにしておく。 */ \
        .pin_gp7      = UWB_PORT_PIN_UNUSED, \
        .spi_slow_hz  = 2000000,                                        \
        .spi_fast_hz  = 16000000,                                       \
        .init_spi_bus = true,                                           \
    }
