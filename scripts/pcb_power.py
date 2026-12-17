"""Generate one isolated AA / boot switch circuit per half, not a shared supply."""


SWITCH = {"left": ("SW101", "1", "3"), "right": ("SW201", "3", "1")}


def connections(side):
    """Connect the two throws in opposite order for mirrored operation (Torabo LP M/L)."""
    sw, on, off = SWITCH[side]
    return {("BT1", "1"): "BAT+", ("BT1", "2"): "BAT_NEG",
            (sw, "2"): "GND", (sw, on): "BAT_NEG", (sw, off): "BOOT"}


def verify_isolation(side, pins):
    """Check whole KiCad nets, not just continuity of intended pairs."""
    sw, on, off = SWITCH[side]
    ground = {("U1", p) for p in ("3", "4", "23", "26")} | {(sw, "2")}
    expected = [ground, {("U1", "21")}, {("U1", "24")},  # VCC and 5V each NC
                {("U1", "25"), ("BT1", "1")}, {("BT1", "2"), (sw, on)},
                {("U1", "22"), (sw, off)}]
    if side == "right":
        # Same-face cable: module 1..6 (power, CS, motion, SDIO, clock, GND)
        # land on J201.6..1. Check the actual BMP headers, not net names.
        ground.update({("J201", "1"), ("J201", "MP")})
        for module, header in enumerate(("1", "8", "7", "6", "5"), 1):
            expected.append({("J201", str(7-module)), ("U1", header)})

    nets = {}
    for pin, code in pins.items():
        nets.setdefault(code, set()).add(pin)
    for group in expected:
        if group not in nets.values():
            raise ValueError(f"{side}: broken or shared power/FPC net: {sorted(group)}")
