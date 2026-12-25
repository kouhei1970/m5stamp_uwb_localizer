idf_component_register(
    SRCS
        "main.cpp"
    INCLUDE_DIRS
        "."
        # Repo root, three levels up from firmware/devtest/main/, so that
        # #include "boards/stamps3.h" / "boards/stampfly.h" /
        # "boards/stamps3mini.h" resolves (same convention as firmware/probe/main/CMakeLists.txt).
        "../../.."
    REQUIRES
        # 役割別ハートビート LED (WS2812: タグ=緑 / アンカー=赤、単色 LED: 点滅パターン)
        # Role heartbeat LED (WS2812: tag = green, anchor = red; single-colour
        # LED: blink pattern)
        uwb_status_led
        uwb_qm33120
        uwb_port
        qm33120w_sdk
)
