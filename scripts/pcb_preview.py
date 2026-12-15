"""Check transient KiCad exports of a routed draft. Never retain an order package."""
import csv
import math
from pathlib import Path
import re
import tempfile

import pcbnew as pcb

from scripts.kicad_probe import run


def rows(path, key):
    with path.open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    index = {r[key]: r for r in records}
    if len(index) != len(records):
        raise ValueError(f"{path.name}: duplicate references")
    return index


def verify(path, board, footprints, unplaced, mx):
    # The key centre is *not* a top-side pick point for the underside socket.
    paste = {"top": set(), "bottom": set()}
    copper = {"F.Cu": set(), "B.Cu": set()}
    sockets = set()
    for ref, fp in footprints.items():
        if fp.GetFPIDAsString() == "C4:"+mx:
            sockets.add(ref)
            if not fp.IsExcludedFromPosFiles():
                raise ValueError(f"{ref}: MX centre must not appear in placement CSV")
        for pad in fp.Pads():
            if not pad.GetNumber():
                continue
            for side, cu, stencil in (("top", pcb.F_Cu, pcb.F_Paste), ("bottom", pcb.B_Cu, pcb.B_Paste)):
                if pad.IsOnLayer(cu):
                    copper["F.Cu" if side == "top" else "B.Cu"].add((ref, pad.GetNumber()))
                if pad.IsOnLayer(stencil):
                    paste[side].add(ref)
                if ref in sockets and (pad.IsOnLayer(cu) != (side == "bottom")
                                       or pad.IsOnLayer(stencil) != (side == "bottom")):
                    raise ValueError(f"{ref}: MX solder lands and paste must be on B")

    with tempfile.TemporaryDirectory(prefix="c4-check-") as tmp:
        out = Path(tmp)
        layers = "F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts"
        run("pcb", "export", "gerbers", "--no-protel-ext", "--layers", layers, "-o", tmp+"/", path)
        run("pcb", "export", "drill", "-o", tmp+"/", path)
        run("sch", "export", "bom", "-o", out/"bom.csv", path.with_suffix(".kicad_sch"))
        run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", out/"pos.csv", path)

        for layer in layers.split(","):
            plot = (out/f"{path.stem}-{layer.replace('.', '_')}.gbr").read_text()
            if not plot.rstrip().endswith("M02*"):
                raise ValueError(f"{layer}: incomplete Gerber")
            if layer in copper:
                lands = set(re.findall(r"%TO\.P,([^,]+),([^,*]+)", plot))
                if lands != copper[layer]:
                    raise ValueError(f"{layer}: Gerber lands differ from board")
            if layer.endswith(".Paste"):
                refs = set(re.findall(r"%TO\.C,([^*]+)\*%", plot))
                if refs != paste["top" if layer == "F.Paste" else "bottom"]:
                    raise ValueError(f"{layer}: stencil references differ from board")
        holes = sum(p.HasHole() for fp in footprints.values() for p in fp.Pads())
        holes += sum(isinstance(t, pcb.PCB_VIA) for t in board.GetTracks())
        drill = (out/f"{path.stem}.drl").read_text()
        if not drill.rstrip().endswith("M30") or drill.count("\nX") != holes:
            raise ValueError("drill count differs from board")

        bom = rows(out/"bom.csv", "Refs")
        pos = rows(out/"pos.csv", "Ref")
        if paste["top"] & paste["bottom"]:
            raise ValueError("a single component has paste on both sides")
        if set(bom) != set(footprints).union(unplaced) or set(pos) != (paste["top"] | paste["bottom"])-sockets:
            raise ValueError("unexpected schematic BOM or solder placement references")
        for ref, fp in footprints.items():
            if (bom[ref]["Footprint"] != fp.GetFPIDAsString() or bom[ref]["Qty"] != "1"
                    or bom[ref]["Value"] != fp.GetValue() or bom[ref]["DNP"]):
                raise ValueError(f"{ref}: BOM differs from board")
            if ref not in pos:
                continue
            p = pos[ref]
            xy = fp.GetPosition()
            side = "top" if fp.GetLayer() == pcb.F_Cu else "bottom"
            if (p["Side"] != side or ref not in paste[side] or p["Val"] != fp.GetValue()
                    or p["Package"] != fp.GetFPIDAsString().split(":")[1]
                    or abs(float(p["PosX"])-pcb.ToMM(xy.x)) > 1e-6
                    or abs(float(p["PosY"])+pcb.ToMM(xy.y)) > 1e-6
                    or abs(math.remainder(float(p["Rot"])-fp.GetOrientationDegrees(), 360)) > 1e-6):
                raise ValueError(f"{ref}: placement differs from KiCad origin, rotation or paste side")
        print(f"{path.name}: transient preview, {holes} holes, {len(bom)} BOM, {len(pos)} positions, "
              f"{len(sockets)} underside MX sockets excluded; not for manufacture")
