"""Generate one isolated AA / boot switch circuit per half, not a shared supply."""


SWITCH = {"left": ("SW101", "1", "3"), "right": ("SW201", "3", "1")}


def connections(side):
    """Connect the two throws in opposite order for mirrored operation (Torabo LP M/L)."""
    sw, on, off = SWITCH[side]
    return {("BT1", "1"): "BAT+", ("BT1", "2"): "BAT_NEG",
            (sw, "2"): "GND", (sw, on): "BAT_NEG", (sw, off): "BOOT"}
