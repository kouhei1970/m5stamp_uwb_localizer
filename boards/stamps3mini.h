/**
 * @file stamps3mini.h
 * @brief Board pin definition for M5Stack Stamp-S3 Mini DIP (SKU S018-DIP,
 *        ESP32-S3-PICO-1-N8R8) driving a M5Stamp UWB Module with FPC
 *        (SKU S017-F, QM33120W) over the module's bundled 0.5 mm 12-pin FPC.
 *
 * ============================================================
 * 確認状況 (2026-12-25): 公式資料と照合済み。実機 1 台で probe に合格
 * (SPI 16 MHz・RSTn・IRQ)。WAKEUP は信号の到達のみ確認、GP7 と測距は未確認。
 * Checked against official documents; probe passed on one board (16 MHz SPI,
 * RSTn, IRQ). WAKEUP only seen to reach the chip; GP7 and ranging unverified.
 * 受け入れ手順は docs/STAMPS3_MINI_DIP.md。
 * ============================================================
 *
 * ■ 接続: FPC 1 本で直結。両コネクタの 1〜12 番がそのまま 1 対 1 で対応する
 *
 * | FPC | UWB モジュール J1 | Stamp-S3 Mini DIP JP3 | 備考 |
 * |----:|-------------------|-----------------------|------|
 * | 1,2 | VCC_3V3           | V3V3_EXT              | 専用 LDO U5 の出力。下記参照 |
 * | 3   | DW_GP7            | G38                   | 未使用 |
 * | 4   | DW_IRQ            | G21                   | モジュール側 10kΩ プルアップ |
 * | 5   | DW_WAKEUP         | G39 (MTCK)            | |
 * | 6   | DW_RSTn           | G40 (MTDO)            | モジュール側 10kΩ プルアップ |
 * | 7   | GND               | GND                   | |
 * | 8   | DW_CDO (MISO)     | G41 (MTDI)            | |
 * | 9   | DW_CDI (MOSI)     | G42 (MTMS)            | |
 * | 10  | DW_CSn            | G43 (UART0 TXD)       | 基板上に 499Ω 直列 (R3) |
 * | 11  | GND               | GND                   | |
 * | 12  | DW_CLK (SCK)      | G44 (UART0 RXD)       | |
 *
 * 出典 / sources:
 *   Stamp_S3_Mini_SCH_V0.2_20260709.pdf (JP3, U5, R3, D1)
 *   https://docs.m5stack.com/ja/core/Stamp-S3_Mini_DIP (EXT.FPC)
 *   https://docs.m5stack.com/ja/stamp/Stamp_UWB_F (EXT.FPC)
 *
 * ■ ケーブルの向きを間違えると壊れる
 * JP3 は公式写真で挿入口の上下両面に接点が見える。ケーブルを裏返しに挿しても
 * 導通し、番号が 1<->12 で反転して 3.3V 出力 (2 番) がモジュールの GND
 * (11 番) に当たる。必ず docs/STAMPS3_MINI_DIP.md の導通確認をしてから通電する。
 *
 * ■ FPC の 3.3V は「3V3」パッドとは別の電源
 * FPC 1,2 番は V3V3_EXT (U5 = SSP7615-33、最大 400 mA の LDO) で、入力は
 * USB (VUSB) か電池 (VBAT) を U1 で切り替えた VBUS。3V3 パッド (VSYS_3V3) へ外部から給電しただけでは
 * V3V3_EXT は出ず、UWB モジュールに電源が入らない。
 *
 * ■ コンソールは USB-Serial/JTAG 必須
 * UART0 の TXD/RXD (G43/G44) が CS/SCK と重なる。UART0 をコンソールにすると
 * ログ出力が CS を駆動してしまうので、下の #error で防いでいる。
 *
 * ■ 起動設定 (strapping) ピンとは重ならない
 * ESP32-S3 の strapping ピンは GPIO0/3/45/46 (ESP32-S3-PICO-1 データシート
 * §2.3)。FPC の信号 (G21, G38-G44) には含まれない。内蔵 Octal PSRAM が使う
 * GPIO33-37 とも重ならない。
 *
 * ■ M5StampS3A 用のバイナリをこの基板に書き込まないこと
 * boards/stamps3.h は G21 を LED のデータ出力として駆動するが、この基板の
 * G21 はモジュールの IRQ 出力に繋がっており、出力どうしがぶつかる。
 */
#pragma once

#include "sdkconfig.h"
#include "uwb_port.h"

#if !defined(CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG) || !CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
#error "Stamp-S3 Mini DIP: G43/G44 (UART0) are UWB CS/SCK. Set CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y (use tools/build_stamps3mini.sh)."
#endif

/*
 * 青色 LED (D1): VSYS_3V3 -> LED -> 1kΩ -> G0。G0 が Low で点灯する単色 LED。
 * G0 は BOOT 用の strapping ピンでもあるが、リセットで入力に戻り、基板上の
 * 10kΩ プルアップ (R5) で High になる。
 * Single-colour blue LED on G0, lit when Low. The role is shown by the blink
 * pattern (components/uwb_status_led).
 *
 * 動作中は G0 を出力にするので、**通電中に G0 パッドを GND へ短絡しないこと**
 * (書き込みモードへ入れるときは、USB を抜いた状態で短絡してから挿す)。
 */
#define BOARD_STAMPS3MINI_STATUS_LED_GPIO 0
#define BOARD_STAMPS3MINI_STATUS_LED_KIND UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW

/*
 * SCK/MOSI/MISO は FSPI の IO_MUX 専用ピンではないので GPIO マトリクス経由に
 * なる。16 MHz での連続通信は firmware/probe で確認する。
 * CS は uwb_port がソフトウェア制御する (他ボードと同じ)。
 */
#define BOARD_STAMPS3MINI_UWB_PORT_CONFIG                                \
    {                                                                    \
        .spi_host     = SPI2_HOST,                                      \
        .pin_sck      = 44, /* FPC 12 = DW_CLK */                       \
        .pin_mosi     = 42, /* FPC 9  = DW_CDI */                       \
        .pin_miso     = 41, /* FPC 8  = DW_CDO */                       \
        .pin_cs       = 43, /* FPC 10 = DW_CSn, 499Ω series (R3) */     \
        .pin_rst      = 40, /* FPC 6  = DW_RSTn */                      \
        .pin_irq      = 21, /* FPC 4  = DW_IRQ */                       \
        .pin_wakeup   = 39, /* FPC 5  = DW_WAKEUP */                    \
        /* FPC 3 = DW_GP7 は G38 に配線済みだが、どのファームも読まない */ \
        .pin_gp7      = UWB_PORT_PIN_UNUSED,                            \
        .spi_slow_hz  = 2000000,                                        \
        .spi_fast_hz  = 16000000,                                       \
        .init_spi_bus = true,                                           \
    }
