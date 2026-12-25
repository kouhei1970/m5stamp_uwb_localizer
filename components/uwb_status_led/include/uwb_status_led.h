/**
 * @file uwb_status_led.h
 * @brief On-board status LED heartbeat, so that a board running without a
 *        serial monitor attached still shows whether it is alive. Two
 *        physical LED kinds are supported: an addressable WS2812/SK6812 RGB
 *        LED driven over RMT (M5StampS3A), and a plain single-colour LED
 *        driven directly by a GPIO level (M5Stamp C5).
 *
 * シリアルモニタを繋いでいないときでも「基板が起動して動いているか」を
 * 目視で確認するための、内蔵 LED によるハートビート表示。2 種類の物理的な
 * LED に対応する: RMT で駆動するフルカラー WS2812/SK6812 LED（M5StampS3A）と、
 * GPIO のレベルだけで駆動する単色 LED（M5Stamp C5）。
 *
 * ESP-IDF 内蔵の RMT ドライバ (esp_driver_rmt) だけで WS2812 の 1-Wire
 * 波形を作る。外部コンポーネント (espressif/led_strip) のダウンロードは不要。
 * 単色 LED 側は esp_driver_gpio の gpio_set_level() だけで駆動する。
 *
 * On the single-colour GPIO LED there is no colour to show, so the role
 * heartbeat (see uwb_status_led_start_role_heartbeat_ex()) tells tag from
 * anchor by blink pattern instead of colour:
 *
 *   role                   | on / off        | roughly
 *   -----------------------|------------------|------------------------
 *   UWB_STATUS_LED_ROLE_TAG    | 250 ms / 250 ms | 2 Hz, same rhythm as the WS2812 heartbeat
 *   UWB_STATUS_LED_ROLE_ANCHOR | 100 ms / 900 ms | 1 Hz short flash
 *   UWB_STATUS_LED_ROLE_NONE   |  50 ms / 950 ms | 1 Hz very short flash
 *
 * 単色 GPIO LED では色を出せないので、役割別ハートビート
 * (uwb_status_led_start_role_heartbeat_ex() 参照) は色の代わりに点滅の
 * パターンでタグとアンカーを見分ける（上表）。WS2812 側はこれまでどおり
 * 250ms/250ms 一定で、色だけが役割ごとに変わる。
 */
#pragma once

#include <stdint.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Physical kind of the status LED / ステータス LED の種類 */
typedef enum {
    UWB_STATUS_LED_KIND_WS2812 = 0,           /**< addressable RGB LED driven by RMT (M5StampS3A GPIO21) */
    UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW = 1,  /**< single-colour LED, on when the pin is Low (M5Stamp C5 G28) */
    UWB_STATUS_LED_KIND_GPIO_ACTIVE_HIGH = 2, /**< single-colour LED, on when the pin is High */
} uwb_status_led_kind_t;

/**
 * @brief Initialize the on-board status LED, WS2812 or plain GPIO.
 *        内蔵ステータス LED を初期化する（WS2812 / 単色 GPIO 共通）。
 *
 * For UWB_STATUS_LED_KIND_WS2812 this sets up the RMT channel that drives
 * the addressable LED's 1-Wire waveform. For the GPIO kinds it merely
 * configures gpio_num as a plain push-pull output with no pull resistor and
 * drives it to the "off" level - no RMT involved.
 * UWB_STATUS_LED_KIND_WS2812 ではフルカラー LED の 1-Wire 波形を送る RMT
 * チャネルを用意する。GPIO 系ではプルなしのプッシュプル出力に設定して
 * 消灯レベルを出すだけで、RMT は使わない。
 *
 * @param gpio_num GPIO the LED is on (M5StampS3A WS2812: 21; M5Stamp C5
 *                 single-colour LED: 28)
 *                 LED が繋がっている GPIO（M5StampS3A の WS2812 は 21、
 *                 M5Stamp C5 の単色 LED は 28）
 * @param kind     Which physical LED is wired to gpio_num.
 *                 gpio_num に繋がっている LED の種類。
 */
esp_err_t uwb_status_led_init_ex(int gpio_num, uwb_status_led_kind_t kind);

/**
 * @brief uwb_status_led_init_ex(gpio_num, UWB_STATUS_LED_KIND_WS2812).
 *        Kept for existing WS2812 callers (M5StampS3A); behaviour unchanged.
 *        既存の WS2812 呼び出し元 (M5StampS3A) 向けにそのまま残してある。
 *        動作は変更していない。
 */
esp_err_t uwb_status_led_init(int gpio_num);

/**
 * @brief Set the LED colour immediately (0,0,0 turns it off).
 *        LED の色を即座に設定する（0,0,0 で消灯）。
 *
 * On a single-colour GPIO LED there is no colour to reproduce: the LED is
 * turned on if any of r, g, b is non-zero, off only when all three are zero.
 * 単色 GPIO LED には色を再現できないので、r, g, b のいずれかが 0 でなければ
 * 点灯、3 つとも 0 のときだけ消灯として扱う。
 */
esp_err_t uwb_status_led_set(uint8_t r, uint8_t g, uint8_t b);

/**
 * @brief Start a background task blinking the given colour forever.
 *        指定色で点滅し続ける背景タスクを起動する。
 *
 * Calling it a second time replaces the colour/period of the running task
 * rather than creating another one.
 * 2 回目以降の呼び出しはタスクを増やさず、色と周期を差し替える。
 */
esp_err_t uwb_status_led_start_blink(uint8_t r, uint8_t g, uint8_t b, uint32_t on_ms, uint32_t off_ms);

/**
 * @brief Which UWB role this board is running, for the heartbeat colour.
 *        ハートビートの色を決めるための、この基板の役割。
 *
 * The colour is how you tell an anchor from a tag once the boards are placed
 * around a room and no serial monitor is attached. The heartbeat only means
 * "powered and running" - it says nothing about whether ranging succeeds.
 * 部屋に設置してシリアルモニタを繋いでいない状態で、アンカーとタグを
 * 見分けるための色分け。ハートビートは「通電して動いている」ことだけを
 * 示し、測距が成立しているかどうかとは無関係。
 */
typedef enum {
    UWB_STATUS_LED_ROLE_NONE = 0,  //!< 役割を持たないファーム (probe / devtest)。琥珀色
    UWB_STATUS_LED_ROLE_TAG,       //!< タグ (initiator)。緑 / green
    UWB_STATUS_LED_ROLE_ANCHOR,    //!< アンカー (responder)。赤 / red
} uwb_status_led_role_t;

/**
 * @brief Initialize the LED and start the heartbeat for this role, WS2812
 *        or plain GPIO.
 *        LED を初期化し、その役割のハートビートを開始する
 *        （WS2812 / 単色 GPIO 共通）。
 *
 * Convenience wrapper around uwb_status_led_init_ex() +
 * uwb_status_led_start_blink(). Returns the init error without starting the
 * blink if the LED could not be set up, so a board with no status LED simply
 * carries on without one.
 * init_ex と start_blink をまとめただけのもの。LED を初期化できなければ
 * 点滅を始めずにそのエラーを返すので、ステータス LED を持たない基板でも
 * そのまま動き続ける。
 *
 * On UWB_STATUS_LED_KIND_WS2812 the role picks a colour and the blink stays
 * 250 ms on / 250 ms off, same as before. On the single-colour GPIO kinds
 * there is no colour, so the role instead picks the blink pattern - see the
 * table at the top of this file.
 * UWB_STATUS_LED_KIND_WS2812 では役割が色を決め、点滅は従来どおり 250ms
 * on / 250ms off のまま変わらない。単色 GPIO 系では色を出せないので、
 * 代わりに役割が点滅パターンを決める（本ファイル冒頭の表を参照）。
 *
 * @param gpio_num GPIO the LED is on / LED の GPIO
 * @param kind     Which physical LED is wired to gpio_num.
 *                 gpio_num に繋がっている LED の種類。
 * @param role     TAG / ANCHOR / NONE - see the role heartbeat table above.
 */
esp_err_t uwb_status_led_start_role_heartbeat_ex(int gpio_num, uwb_status_led_kind_t kind, uwb_status_led_role_t role);

/**
 * @brief uwb_status_led_start_role_heartbeat_ex(gpio_num,
 *        UWB_STATUS_LED_KIND_WS2812, role). Kept for existing WS2812 callers
 *        (M5StampS3A); behaviour unchanged (250ms/250ms, colour per role).
 *        既存の WS2812 呼び出し元 (M5StampS3A) 向けにそのまま残してある。
 *        動作は変更していない（250ms/250ms、色は役割ごと）。
 *
 * @param gpio_num GPIO the LED data line is on / LED のデータ線の GPIO
 * @param role     TAG -> green, ANCHOR -> red, NONE -> amber
 */
esp_err_t uwb_status_led_start_role_heartbeat(int gpio_num, uwb_status_led_role_t role);

#ifdef __cplusplus
}
#endif
