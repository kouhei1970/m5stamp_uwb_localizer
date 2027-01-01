/**
 * @file uwb_status_led.c
 * @brief Heartbeat LED, two physical backends behind one API: WS2812/SK6812
 *        over the ESP-IDF built-in RMT TX driver (M5StampS3A), or a plain
 *        single-colour LED driven directly by a GPIO level (M5Stamp C5).
 *        See uwb_status_led.h for the rationale.
 *
 * ハートビート表示の実装。1 つの API の裏に 2 種類の物理バックエンドを
 * 持つ: ESP-IDF 内蔵 RMT ドライバによる WS2812/SK6812（M5StampS3A）と、
 * GPIO のレベルだけで駆動する単色 LED（M5Stamp C5）。意図は
 * uwb_status_led.h を参照。
 */
#include "uwb_status_led.h"

#include <stdbool.h>

#include "driver/gpio.h"
#include "driver/rmt_encoder.h"
#include "driver/rmt_tx.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "status_led";

/* WS2812 bit waveform at a 10 MHz resolution (1 tick = 0.1 us):
 *   T0H = 0.3us / T0L = 0.9us, T1H = 0.6us / T1L = 0.6us.
 * These are the values common to WS2812B and SK6812; both parts tolerate
 * +-150ns, so the same table drives either.
 *
 * WS2812 のビット波形。分解能 10MHz なので 1 tick = 0.1us。
 * WS2812B / SK6812 の共通値（どちらも +-150ns の許容がある）。 */
#define LED_RMT_RESOLUTION_HZ 10000000u
#define LED_T0H_TICKS         3
#define LED_T0L_TICKS         9
#define LED_T1H_TICKS         6
#define LED_T1L_TICKS         6

/* Task that drives the blink. 点滅を駆動するタスク。 */
#define LED_TASK_STACK_BYTES 2560
#define LED_TASK_PRIORITY    1

static bool                  s_initialized = false;
static uwb_status_led_kind_t s_kind        = UWB_STATUS_LED_KIND_WS2812;
static int                   s_gpio_num    = -1; /* GPIO backends only / GPIO 系のみ使用 */

static rmt_channel_handle_t s_chan    = NULL;
static rmt_encoder_handle_t s_encoder = NULL;
static TaskHandle_t         s_task    = NULL;

/* Blink parameters, read by the task and rewritten by
 * uwb_status_led_start_blink(). Each field is written atomically on a 32-bit
 * core and the task only ever reads them, so no lock is needed - the worst
 * case is one blink cycle using a mix of the old and new values.
 *
 * 点滅パラメータ。タスクは読むだけ、書き換えは uwb_status_led_start_blink()
 * だけなので、ロックは要らない（最悪でも1周期だけ新旧が混ざる）。 */
static volatile uint8_t  s_r = 0, s_g = 0, s_b = 0;
static volatile uint32_t s_on_ms = 250, s_off_ms = 250;

/* --- WS2812 backend / WS2812 バックエンド -------------------------------- */

/* The StampS3A powers its RGB LED through a load switch (AW35122) whose enable
 * pin is GPIO38; without this the LED stays dark. GPIO38 goes nowhere else on
 * that module, and the UWB module is powered upstream of the switch.
 * StampS3A の RGB LED の電源は、GPIO38 で入り切りするロードスイッチ (AW35122)
 * を通る。High にしないと LED は点かない。GPIO38 は他に配線されておらず、
 * UWB モジュールの電源はこのスイッチの手前なので影響しない。 */
#define STAMPS3A_LED_POWER_GPIO 38

static esp_err_t stamps3a_led_power_on(void)
{
    esp_err_t err = gpio_reset_pin(STAMPS3A_LED_POWER_GPIO);
    if (err == ESP_OK) {
        err = gpio_set_level(STAMPS3A_LED_POWER_GPIO, 1);
    }
    if (err == ESP_OK) {
        err = gpio_set_direction(STAMPS3A_LED_POWER_GPIO, GPIO_MODE_OUTPUT);
    }
    return err;
}

static esp_err_t ws2812_init(int gpio_num)
{
    /* LED 以外の動作には関係しないので、失敗しても続ける
     * only the LED depends on this, so carry on if it fails */
    const esp_err_t power_err = stamps3a_led_power_on();
    if (power_err != ESP_OK) {
        ESP_LOGW(TAG, "LED power (GPIO %d) failed: %s", STAMPS3A_LED_POWER_GPIO, esp_err_to_name(power_err));
    }

    rmt_tx_channel_config_t chan_cfg = {
        .gpio_num          = gpio_num,
        .clk_src           = RMT_CLK_SRC_DEFAULT,
        .resolution_hz     = LED_RMT_RESOLUTION_HZ,
        .mem_block_symbols = 64,
        .trans_queue_depth = 4,
    };
    esp_err_t err = rmt_new_tx_channel(&chan_cfg, &s_chan);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "rmt_new_tx_channel failed: %s", esp_err_to_name(err));
        s_chan = NULL;
        return err;
    }

    /* MSB first: WS2812 takes each colour byte most-significant bit first.
     * WS2812 は各色バイトを MSB から受け取る。 */
    rmt_bytes_encoder_config_t bytes_cfg = {
        .bit0 = {.level0 = 1, .duration0 = LED_T0H_TICKS, .level1 = 0, .duration1 = LED_T0L_TICKS},
        .bit1 = {.level0 = 1, .duration0 = LED_T1H_TICKS, .level1 = 0, .duration1 = LED_T1L_TICKS},
        .flags = {.msb_first = 1},
    };
    err = rmt_new_bytes_encoder(&bytes_cfg, &s_encoder);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "rmt_new_bytes_encoder failed: %s", esp_err_to_name(err));
        (void)rmt_del_channel(s_chan);
        s_chan = NULL;
        return err;
    }

    err = rmt_enable(s_chan);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "rmt_enable failed: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(TAG, "on-board RGB LED on GPIO %d", gpio_num);
    return ESP_OK;
}

static esp_err_t ws2812_write_rgb(uint8_t r, uint8_t g, uint8_t b)
{
    if ((s_chan == NULL) || (s_encoder == NULL)) {
        return ESP_ERR_INVALID_STATE;
    }

    /* WS2812 wire order is G, R, B - not R, G, B.
     * WS2812 の線上の順序は G, R, B（R, G, B ではない）。 */
    const uint8_t grb[3] = {g, r, b};

    rmt_transmit_config_t tx_cfg = {.loop_count = 0};
    esp_err_t err = rmt_transmit(s_chan, s_encoder, grb, sizeof(grb), &tx_cfg);
    if (err != ESP_OK) {
        return err;
    }
    /* Waiting keeps the >50us reset gap before the next frame implicit in
     * the blink period, and bounds how long the encoder buffer is in use.
     * 送信完了を待つ。次フレームまでの 50us 以上のリセット間隔は
     * 点滅周期そのものが確保する。 */
    return rmt_tx_wait_all_done(s_chan, pdMS_TO_TICKS(100));
}

/* --- Single-colour GPIO backend / 単色 GPIO バックエンド ------------------
 * No 1-Wire protocol involved: the LED is simply the pin driven High or Low
 * through a series resistor, so "writing a colour" is really just choosing
 * on/off and picking which level means "on".
 * 1-Wire のようなプロトコルは無く、直列抵抗を介してピンを H/L するだけの
 * LED なので、「色を書く」は実質 on/off の選択と、どちらのレベルが
 * 「点灯」かの選択でしかない。
 * ---------------------------------------------------------------------- */

static esp_err_t gpio_led_init(int gpio_num, uwb_status_led_kind_t kind)
{
    gpio_reset_pin(gpio_num);
    esp_err_t err = gpio_set_direction(gpio_num, GPIO_MODE_OUTPUT);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "gpio_set_direction failed: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(TAG, "single-colour status LED on GPIO %d (active-%s)", gpio_num,
             (kind == UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW) ? "low" : "high");
    return ESP_OK;
}

static esp_err_t gpio_led_write_rgb(uint8_t r, uint8_t g, uint8_t b)
{
    if (s_gpio_num < 0) {
        return ESP_ERR_INVALID_STATE;
    }

    /* There is no colour to reproduce, only on/off.
     * 再現できる色は無く、on/off だけ。 */
    const bool on          = (r != 0) || (g != 0) || (b != 0);
    const bool active_low  = (s_kind == UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW);
    const uint32_t level   = on ? (active_low ? 0u : 1u) : (active_low ? 1u : 0u);

    return gpio_set_level(s_gpio_num, level);
}

/* --- Dispatch on the stored kind / 保存した種類での振り分け -------------- */

static esp_err_t write_rgb(uint8_t r, uint8_t g, uint8_t b)
{
    switch (s_kind) {
        case UWB_STATUS_LED_KIND_WS2812:
            return ws2812_write_rgb(r, g, b);
        case UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW:
        case UWB_STATUS_LED_KIND_GPIO_ACTIVE_HIGH:
            return gpio_led_write_rgb(r, g, b);
        default:
            return ESP_ERR_INVALID_STATE;
    }
}

esp_err_t uwb_status_led_init_ex(int gpio_num, uwb_status_led_kind_t kind)
{
    if (s_initialized) {
        return ESP_OK; /* already initialized / 初期化済み */
    }

    s_kind     = kind;
    s_gpio_num = gpio_num;

    /* WS2812 keeps its original init exactly (no extra transmit here - the
     * caller decides the first colour); only the GPIO backends need an
     * explicit "off" write, since gpio_set_direction() alone leaves the
     * output level undefined.
     * WS2812 は元の init と完全に同じ（ここでは追加の送信をしない。
     * 最初の色は呼び出し側が決める）。GPIO 系だけ明示的に消灯を書く
     * 必要がある。gpio_set_direction() だけでは出力レベルが不定なので。 */
    switch (kind) {
        case UWB_STATUS_LED_KIND_WS2812: {
            const esp_err_t err = ws2812_init(gpio_num);
            if (err != ESP_OK) {
                return err;
            }
            s_initialized = true;
            return ESP_OK;
        }
        case UWB_STATUS_LED_KIND_GPIO_ACTIVE_LOW:
        case UWB_STATUS_LED_KIND_GPIO_ACTIVE_HIGH: {
            const esp_err_t err = gpio_led_init(gpio_num, kind);
            if (err != ESP_OK) {
                return err;
            }
            s_initialized = true;
            return write_rgb(0, 0, 0); /* sets it OFF / 消灯状態にする */
        }
        default:
            return ESP_ERR_INVALID_ARG;
    }
}

esp_err_t uwb_status_led_init(int gpio_num)
{
    return uwb_status_led_init_ex(gpio_num, UWB_STATUS_LED_KIND_WS2812);
}

esp_err_t uwb_status_led_set(uint8_t r, uint8_t g, uint8_t b)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }
    return write_rgb(r, g, b);
}

static void uwb_status_led_blink_task(void *arg)
{
    (void)arg;
    for (;;) {
        (void)uwb_status_led_set(s_r, s_g, s_b);
        vTaskDelay(pdMS_TO_TICKS(s_on_ms));
        (void)uwb_status_led_set(0, 0, 0);
        vTaskDelay(pdMS_TO_TICKS(s_off_ms));
    }
}

esp_err_t uwb_status_led_start_blink(uint8_t r, uint8_t g, uint8_t b, uint32_t on_ms, uint32_t off_ms)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    s_r      = r;
    s_g      = g;
    s_b      = b;
    s_on_ms  = (on_ms == 0) ? 1 : on_ms;
    s_off_ms = (off_ms == 0) ? 1 : off_ms;

    if (s_task != NULL) {
        return ESP_OK; /* task already running, parameters swapped above */
    }

    BaseType_t ok = xTaskCreate(uwb_status_led_blink_task, "status_led", LED_TASK_STACK_BYTES, NULL, LED_TASK_PRIORITY,
                                &s_task);
    if (ok != pdPASS) {
        s_task = NULL;
        ESP_LOGE(TAG, "xTaskCreate failed");
        return ESP_ERR_NO_MEM;
    }
    return ESP_OK;
}

/* --- Role heartbeat / 役割別のハートビート ------------------------------
 * WS2812: brightness is deliberately low (the LED is a status indicator, not
 * illumination) and green is kept dimmer than red because a WS2812's green
 * die reads as brighter than its red one at the same value, which would
 * otherwise make the tag look much louder than the anchor.
 * WS2812: 輝度は意図的に低くしてある（照明ではなく状態表示なので）。WS2812
 * は同じ値でも緑が赤より明るく見えるため、タグだけが目立たないよう緑を
 * 赤より小さくしてある。
 *
 * Single-colour GPIO LED: there is no colour to tell tag from anchor with,
 * so the role instead picks the blink pattern. TAG keeps the same 250/250
 * rhythm as the WS2812 heartbeat; ANCHOR and NONE use progressively shorter
 * flashes so the three are easy to tell apart by eye without a color cue.
 * 単色 GPIO LED: 色でタグとアンカーを区別できないので、代わりに役割が
 * 点滅パターンを決める。TAG は WS2812 ハートビートと同じ 250/250 のリズム
 * を保ち、ANCHOR と NONE は色が無くても見分けやすいよう、より短い点灯に
 * している。
 * ---------------------------------------------------------------------- */
#define ROLE_HEARTBEAT_ON_MS  250
#define ROLE_HEARTBEAT_OFF_MS 250

#define MONO_HEARTBEAT_TAG_ON_MS     250 /* 2 Hz, same rhythm as the WS2812 heartbeat / 2Hz、WS2812 と同じリズム */
#define MONO_HEARTBEAT_TAG_OFF_MS    250
#define MONO_HEARTBEAT_ANCHOR_ON_MS  100 /* 1 Hz short flash / 1Hz の短い点灯 */
#define MONO_HEARTBEAT_ANCHOR_OFF_MS 900
#define MONO_HEARTBEAT_NONE_ON_MS    50 /* 1 Hz very short flash / 1Hz のごく短い点灯 */
#define MONO_HEARTBEAT_NONE_OFF_MS   950

esp_err_t uwb_status_led_start_role_heartbeat_ex(int gpio_num, uwb_status_led_kind_t kind, uwb_status_led_role_t role)
{
    const esp_err_t err = uwb_status_led_init_ex(gpio_num, kind);
    if (err != ESP_OK) {
        return err;
    }

    if (kind == UWB_STATUS_LED_KIND_WS2812) {
        uint8_t r = 12, g = 8, b = 0; /* UWB_STATUS_LED_ROLE_NONE: amber / 琥珀色 */
        switch (role) {
            case UWB_STATUS_LED_ROLE_TAG:
                r = 0;
                g = 10;
                b = 0;
                break;
            case UWB_STATUS_LED_ROLE_ANCHOR:
                r = 14;
                g = 0;
                b = 0;
                break;
            default:
                break;
        }
        return uwb_status_led_start_blink(r, g, b, ROLE_HEARTBEAT_ON_MS, ROLE_HEARTBEAT_OFF_MS);
    }

    /* Single-colour GPIO kinds: colour collapses to on/off, so the role
     * picks the blink pattern instead - see the table in uwb_status_led.h.
     * 単色 GPIO 系: 色は on/off に潰れるので、代わりに役割が点滅パターンを
     * 決める（表は uwb_status_led.h 参照）。 */
    uint32_t on_ms = MONO_HEARTBEAT_NONE_ON_MS, off_ms = MONO_HEARTBEAT_NONE_OFF_MS;
    switch (role) {
        case UWB_STATUS_LED_ROLE_TAG:
            on_ms  = MONO_HEARTBEAT_TAG_ON_MS;
            off_ms = MONO_HEARTBEAT_TAG_OFF_MS;
            break;
        case UWB_STATUS_LED_ROLE_ANCHOR:
            on_ms  = MONO_HEARTBEAT_ANCHOR_ON_MS;
            off_ms = MONO_HEARTBEAT_ANCHOR_OFF_MS;
            break;
        default:
            break;
    }
    /* Any non-zero colour reads as "on" on a mono LED - 1,1,1 is just a
     * readable stand-in for "lit".
     * 単色 LED では 0 以外の色はすべて「点灯」を意味する。1,1,1 は
     * 「点灯」を表すための読みやすい値に過ぎない。 */
    return uwb_status_led_start_blink(1, 1, 1, on_ms, off_ms);
}

esp_err_t uwb_status_led_start_role_heartbeat(int gpio_num, uwb_status_led_role_t role)
{
    return uwb_status_led_start_role_heartbeat_ex(gpio_num, UWB_STATUS_LED_KIND_WS2812, role);
}
