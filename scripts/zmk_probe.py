"""Generate a compile-only C4 bring-up candidate from the preliminary PCB plan."""
import json
import shutil

from scripts.layout import ROOT
from scripts.cad_output import design_hashes
from scripts.pcb_plan import matrix_transform


def matrix_fragments(plan):
    """Render both GPIO overlays and the transform from one matrix snapshot."""
    transform = plan["transform"]
    mapping = " ".join(f'RC({p["row"]},{p["column"]})' for p in transform["map"])
    header = "// Preliminary matrix only; not a verified firmware build.\n"
    common = header + f"""#include <zephyr/dt-bindings/gpio/gpio.h>
#include <dt-bindings/zmk/matrix_transform.h>
/ {{
    c4_transform: c4_matrix_transform {{
        compatible = "zmk,matrix-transform";
        rows = <{transform["rows"]}>;
        columns = <{transform["columns"]}>;
        map = <{mapping}>;
    }};
    c4_kscan: c4_kscan {{
        compatible = "zmk,kscan-gpio-matrix";
        diode-direction = "row2col";
        wakeup-source;
    }};
}};
"""
    fragments = {"matrix.dtsi": common}
    for side, data in plan["sides"].items():
        def gpios(pins, flags):
            return ",\n        ".join(f"<&gpio{port} {pin} ({flags})>" for _, port, pin in pins)
        overlay = header + f"""#include "matrix.dtsi"
&c4_kscan {{
    row-gpios = {gpios(data["rows"], "GPIO_ACTIVE_HIGH")};
    col-gpios = {gpios(data["columns"], "GPIO_ACTIVE_HIGH | GPIO_PULL_DOWN")};
}};
&c4_transform {{
    col-offset = <{data["column_offset"]}>;
}};
"""
        fragments[f"{side}.overlay"] = overlay
    return fragments


def generate(source, config):
    plan = json.loads((source/"matrix.json").read_text(encoding="utf-8"))
    if (plan.get("design_sha256") != design_hashes(ROOT/"design")
            or plan["transform"] != matrix_transform(plan["sides"])):
        raise ValueError("Stale PCB matrix: regenerate matrix.json before building ZMK")
    shield = config/"boards/shields/c4_probe"
    shield.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/"firmware/west.yml", config/"west.yml")
    shutil.copyfile(ROOT/"firmware/c4_probe.keymap", shield/"c4_probe.keymap")
    shutil.copyfile(ROOT/"firmware/c4-probe.patch", config/"c4-probe.patch")
    fragments = matrix_fragments(plan)

    def write(name, text):
        (shield/name).write_text(text, encoding="utf-8")

    write("matrix.dtsi", fragments["matrix.dtsi"])
    write("Kconfig.shield", """config SHIELD_C4_PROBE_LEFT
    def_bool $(shields_list_contains,c4_probe_left)
config SHIELD_C4_PROBE_RIGHT
    def_bool $(shields_list_contains,c4_probe_right)
""")
    write("Kconfig.defconfig", """if SHIELD_C4_PROBE_LEFT || SHIELD_C4_PROBE_RIGHT
config ZMK_KEYBOARD_NAME
    default "C4-probe"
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
        display-name = "C4-probe";
        transform = <&c4_transform>;
        kscan = <&c4_kscan>;
    };
    non_lipo_battery: non_lipo_battery {
        compatible = "zmk,non-lipo-battery";
        io-channels = <&adc 4>;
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
    signals = ", ".join(f"<{psel(s, n)}>" for s, n in (
        ("SPIM_SCK", "sclk"), ("SPIM_MOSI", "sdio"), ("SPIM_MISO", "sdio")))
    pointing = f"""
#include <zephyr/dt-bindings/gpio/nordic-nrf-gpio.h>
&pinctrl {{
    c4_spi_default: c4_spi_default {{
        group1 {{ psels = {signals}; }};
    }};
    c4_spi_sleep: c4_spi_sleep {{
        group1 {{ psels = {signals}; low-power-enable; }};
    }};
}};
&spi0 {{
    status = "okay";
    compatible = "nordic,nrf-spim";
    pinctrl-0 = <&c4_spi_default>;
    pinctrl-1 = <&c4_spi_sleep>;
    pinctrl-names = "default", "sleep";
    cs-gpios = {gpio("cs", "GPIO_ACTIVE_LOW | GPIO_OPEN_DRAIN")};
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
    positions = len(plan["sides"]["left"]["inputs"])
    for side, data in plan["sides"].items():
        overlay = fragments[f"{side}.overlay"]
        write(f"c4_probe_{side}.overlay", overlay+battery+(pointing if side=="right" else ""))
        # One full scan can release every switch. The split link carries the left side.
        role = "CENTRAL" if side == "right" else "PERIPHERAL"
        count = len(data["inputs"])
        conf = ("CONFIG_ZMK_NON_LIPO_ADV_SLEEP_TIMEOUT=0\n"
                "CONFIG_ZMK_SLEEP=n\n"
                f"CONFIG_ZMK_KSCAN_EVENT_QUEUE_SIZE={count}\n"
                f"CONFIG_ZMK_SPLIT_BLE_{role}_POSITION_QUEUE_SIZE={positions}\n")
        if side == "right":
            conf += "CONFIG_ZMK_POINTING=y\nCONFIG_PAW3222=y\n"
        else:
            conf += "CONFIG_ZMK_USB=n\nCONFIG_USB_DEVICE_STACK=y\n"
        write(f"c4_probe_{side}.conf", conf)


if __name__ == "__main__":
    generate(ROOT/"generated/pcb-plan", ROOT/"generated/zmk-probe/config")
