idf_component_register(
    SRCS
        "main.cpp"
    INCLUDE_DIRS
        "."
        # Repo root, three levels up from firmware/probe/main/, so that
        # #include "boards/stamps3.h" / "boards/stampfly.h" /
        # "boards/stamps3mini.h" resolves.
        "../../.."
    REQUIRES
        # 役割別ハートビート LED (WS2812: タグ=緑 / アンカー=赤、単色 LED: 点滅パターン)
        # Role heartbeat LED (WS2812: tag = green, anchor = red; single-colour
        # LED: blink pattern)
        uwb_status_led
        # L5 (uwb::Qm33120::begin()) 以降の検査に使う
        # Used from L5 (uwb::Qm33120::begin()) onward
        uwb_qm33120
        uwb_port
        qm33120w_sdk
)
