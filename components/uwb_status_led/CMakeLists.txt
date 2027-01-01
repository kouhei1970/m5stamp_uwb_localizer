idf_component_register(
    SRCS
        "src/uwb_status_led.c"
    INCLUDE_DIRS
        "include"
    REQUIRES
        # WS2812 の 1-Wire 波形を ESP-IDF 内蔵 RMT ドライバだけで作る。
        # 外部コンポーネント (espressif/led_strip) は使わない。
        # The WS2812 waveform is generated with the built-in RMT driver only.
        esp_driver_rmt
        # 単色 GPIO LED バックエンド (M5Stamp C5 の G28 等) が使う
        # gpio_reset_pin/gpio_set_direction/gpio_set_level のため。
        # For the single-colour GPIO LED backend (e.g. M5Stamp C5's G28):
        # gpio_reset_pin/gpio_set_direction/gpio_set_level.
        esp_driver_gpio
)
