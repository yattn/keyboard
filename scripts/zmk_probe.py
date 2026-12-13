"""Generate an unflashable-by-default compile probe from the preliminary PCB plan."""
import json
import shutil
from pathlib import Path

from scripts.layout import ROOT

def main():
    source = ROOT/"generated/pcb-plan"
    plan = json.loads((source/"matrix.json").read_text(encoding="utf-8"))
    config = ROOT/"generated/zmk-probe/config"
    shield = config/"boards/shields/c4_probe"
    shield.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/"firmware/west.yml", config/"west.yml")
    shutil.copyfile(source/"matrix.dtsi", shield/"matrix.dtsi")

    def write(name, text):
        (shield/name).write_text(text, encoding="utf-8")

    write("Kconfig.shield", """config SHIELD_C4_PROBE_LEFT
    def_bool $(shields_list_contains,c4_probe_left)
config SHIELD_C4_PROBE_RIGHT
    def_bool $(shields_list_contains,c4_probe_right)
""")
    write("Kconfig.defconfig", """if SHIELD_C4_PROBE_LEFT || SHIELD_C4_PROBE_RIGHT
config ZMK_KEYBOARD_NAME
    default "C4 compile probe"
config ZMK_SPLIT
    default y
endif
if SHIELD_C4_PROBE_RIGHT
config ZMK_SPLIT_ROLE_CENTRAL
    default y
endif
""")
    battery = """
/ {
    chosen {
        zmk,kscan = &c4_kscan;
        zmk,physical-layout = &c4_layout;
        zmk,battery = &non_lipo_battery;
    };
    c4_layout: c4_layout {
        compatible = "zmk,physical-layout";
        display-name = "C4 compile probe";
        transform = <&c4_transform>;
        kscan = <&c4_kscan>;
    };
    non_lipo_battery: non_lipo_battery {
        compatible = "zmk,non-lipo-battery";
        io-channels = <&adc 4>;
    };
    bootloader_trigger: bootloader_trigger {
        compatible = "zmk,cdc-acm-bootloader-trigger";
    };
};
&vbatt { status = "disabled"; };
"""
    pins = plan["sides"]["right"]["sensor"]
    def gpio(name, flags):
        _, port, pin = pins[name]
        return f"<&gpio{port} {pin} ({flags})>"
    def psel(signal, name):
        _, port, pin = pins[name]
        return f"NRF_PSEL({signal}, {port}, {pin})"
    signals = ", ".join(psel(s, n) for s, n in (
        ("SPIM_SCK", "sclk"), ("SPIM_MOSI", "sdio"), ("SPIM_MISO", "sdio")))
    pointing = f"""
#include <zephyr/dt-bindings/gpio/nordic-nrf-gpio.h>
&pinctrl {{
    c4_spi_default: c4_spi_default {{
        group1 {{ psels = <{signals}>; }};
    }};
    c4_spi_sleep: c4_spi_sleep {{
        group1 {{ psels = <{signals}>; low-power-enable; }};
    }};
}};
&spi0 {{
    status = "okay";
    compatible = "nordic,nrf-spim";
    pinctrl-0 = <&c4_spi_default>;
    pinctrl-1 = <&c4_spi_sleep>;
    pinctrl-names = "default", "sleep";
    cs-gpios = {gpio("cs", "GPIO_ACTIVE_LOW")};
    c4_paw: pointing_device@0 {{
        compatible = "pixart,paw3222";
        reg = <0>;
        spi-max-frequency = <2000000>;
        irq-gpios = {gpio("motion", "GPIO_ACTIVE_LOW")};
        power-gpios = {gpio("power", "GPIO_ACTIVE_HIGH | NRF_GPIO_DRIVE_H0H1")};
    }};
}};
/ {{
    c4_listener: c4_listener {{
        compatible = "zmk,input-listener";
        device = <&c4_paw>;
    }};
}};
"""
    for side in ("left", "right"):
        overlay = (source/f"{side}.overlay").read_text(encoding="utf-8")
        write(f"c4_probe_{side}.overlay", overlay+battery+(pointing if side=="right" else ""))
        conf = "CONFIG_ZMK_CDC_ACM_BOOTLOADER_TRIGGER=y\n"
        # Non-LiPo driver selects ZMK_SLEEP. Do not claim motion wake works.
        conf += "CONFIG_ZMK_IDLE_SLEEP_TIMEOUT=9000000\n"
        if side == "right":
            conf += "CONFIG_ZMK_POINTING=y\nCONFIG_PAW3222=y\n"
        else:
            conf += "CONFIG_ZMK_USB=n\n"
        write(f"c4_probe_{side}.conf", conf)

    # No host actions on a compile-only probe; keymap length is generated.
    bindings = " ".join("&none" for _ in plan["transform"]["map"])
    write("c4_probe.keymap", f"""#include <behaviors.dtsi>
/ {{
    keymap {{
        compatible = "zmk,keymap";
        default_layer {{
            bindings = <{bindings}>;
        }};
    }};
}};
""")

if __name__ == "__main__":
    main()
