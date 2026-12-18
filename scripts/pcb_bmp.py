"""BMP Boost carrier signal assignments and module/footprint validation."""
from collections import Counter
from pathlib import Path

import pcbnew as pcb

LIB = Path(__file__).resolve().parents[1]/"pcb"
# Physical row order when viewed from the component side, USB towards the top.
ROWS = ((26, *range(1, 13)), tuple(range(25, 12, -1)))


def connections(data):
    """Use the matrix plan's physical pin numbers, not the LP reference's numbering."""
    nets = {3: "GND", 4: "GND", 23: "GND", 26: "GND", 25: "BAT+", 22: "BOOT"}
    for group, prefix in (("rows", "ROW"), ("columns", "COL")):
        for i, (pin, _, _) in enumerate(data[group]):
            nets[pin] = f"{prefix}{i}"
    for name, (pin, _, _) in data["sensor"].items():
        nets[pin] = "PAW_"+name.upper()
    return nets


def verify(xml, data):
    """Check the parsed symbol against the GPIO plan and its real KiCad footprint."""
    if xml.findtext("./components/comp[@ref='U1']/footprint") != "C4:BMP_Boost":
        raise ValueError("wrong BMP footprint assignment")
    pins = {int(p.get("num")): p.get("name")
            for p in xml.findall("./libparts/libpart[@part='BMP_Boost']/pins/pin")}
    expected = {3: "GND", 4: "GND", 21: "VCC", 22: "BOOT", 23: "GND",
                24: "5V", 25: "BAT+", 26: "GND"}
    for pin, port, gpio in (*data["rows"], *data["columns"], *data["sensor"].values()):
        expected[pin] = f"P{port}.{gpio:02d}"
    if any(pins.get(pin) != name for pin, name in expected.items()):
        raise ValueError("BMP symbol pin disagrees with the physical connector or GPIO plan")

    fp = pcb.FootprintLoad(str(LIB/"C4.pretty"), "BMP_Boost")
    if fp is None:
        raise ValueError("missing BMP Boost footprint")
    pads = {int(p.GetNumber()): p for p in fp.Pads()}
    if len(list(fp.Pads())) != 26 or pins.keys() != pads.keys() or set(pads) != set(range(1, 27)):
        raise ValueError("BMP requires exactly two 13-contact headers")
    for x, column in zip((-7.62, 7.62), ROWS):
        for row, pin in enumerate(column):
            pad = pads[pin]
            if (pad.GetAttribute() != pcb.PAD_ATTRIB_PTH
                    or pad.GetPosition() != pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(1.28)+pcb.FromMM(2.54)*row)
                    or pad.GetDrillSize() != pcb.VECTOR2I(pcb.FromMM(.85), pcb.FromMM(.85))):
                raise ValueError(f"BMP header: incorrect pad {pin}")


def antenna_copper(board, routed):
    """The provisional antenna rule forbids pours, not signal tracks or pads."""
    zone, = board.FindFootprintByReference("U1").Zones()
    # KiCad 10 renamed the same keepout flag exposed by KiCad 9.
    excludes_pours = getattr(zone, "GetDoNotAllowZoneFills", None)
    if excludes_pours is None:
        excludes_pours = zone.GetDoNotAllowCopperPour
    if not (zone.GetIsRuleArea() and excludes_pours()
            and all(zone.GetLayerSet().Contains(layer) for layer in (pcb.F_Cu, pcb.B_Cu))):
        raise ValueError("BMP antenna area must exclude pours on both copper layers")

    area = zone.Outline()
    pads = sorted(f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}"
                  for pad in board.GetPads() if pad.GetAttribute() != pcb.PAD_ATTRIB_NPTH
                  and any(pad.IsOnLayer(layer) and area.Collide(pad.GetEffectiveShape(layer))
                          for layer in (pcb.F_Cu, pcb.B_Cu)))
    copper = Counter(item.GetNetname() for item in board.GetTracks()
                     if area.Collide(item.GetEffectiveShape()))
    return {"pads": pads, "tracks_and_vias_by_net": dict(sorted(copper.items())) if routed else None}
