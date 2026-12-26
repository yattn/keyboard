"""Check transient KiCad exports of a routed draft. Never retain an order package."""
import csv
from itertools import combinations
import math
from pathlib import Path
import re
import subprocess
import tempfile


def run(*args):
    subprocess.run(["kicad-cli", *args], check=True)


def rows(path, key):
    with path.open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    index = {r[key]: r for r in records}
    if len(index) != len(records):
        raise ValueError(f"{path.name}: duplicate references")
    return index


def match_geometry(label, expected, actual):
    # Excellon rounds to 1 µm. KiCad also rounds arc coordinates at plot time.
    # Consume each occurrence so a duplicated feature cannot mask a missing one.
    remaining = list(expected)
    matched = []
    for feature in actual:
        for i, ref in enumerate(remaining):
            if len(ref) == len(feature) and all(abs(a-b) <= .0005001 for a, b in zip(ref, feature)):
                matched.append(remaining.pop(i))
                break
        else:
            raise ValueError(f"{label}: unexpected geometry (mm): {feature}")
    if remaining:
        raise ValueError(f"{label}: missing geometry (mm): {remaining[0]}")
    return matched


def profile(plot):
    """Read KiCad's metric Edge.Cuts lines and circular arcs in board coordinates."""
    if "%FSLAX46Y46*%" not in plot or "%MOMM*%" not in plot:
        raise ValueError("unexpected Gerber coordinate format")
    start = None
    mode = "G01*"
    for line in plot.splitlines():
        if line in ("G01*", "G02*", "G03*"):
            mode = line
        elif line.startswith("X"):
            m = re.fullmatch(r"X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([12])\*", line)
            if not m:
                raise ValueError(f"invalid Edge.Cuts command: {line}")
            end = (int(m[1])/1e6, -int(m[2])/1e6)
            if m[5] == "1":
                if start is None or (mode == "G01*") != (m[3] is None):
                    raise ValueError("incomplete Edge.Cuts geometry")
                if mode == "G01*":
                    yield (*min(start, end), *max(start, end))
                else:
                    center = (start[0]+int(m[3])/1e6, start[1]-int(m[4])/1e6)
                    # pcbnew stores clockwise arcs. Reversing the sense swaps the ends.
                    yield (start+end if mode == "G02*" else end+start)+center
            start = end
        elif line.startswith(("Y", "I", "J", "G01", "G02", "G03", "D0")):
            raise ValueError(f"unexpected Edge.Cuts command: {line}")


def drill_hits(drill):
    """Pair every absolute metric hole with its selected Excellon tool."""
    lines = drill.splitlines()
    if not drill.rstrip().endswith("M30") or "METRIC" not in lines or "G90" not in lines:
        raise ValueError("unexpected Excellon format")
    tools = {}
    diameter = None
    for line in lines:
        if m := re.fullmatch(r"T(\d+)C(\d+(?:\.\d+)?)", line):
            if int(m[1]) in tools:
                raise ValueError(f"duplicate Excellon tool: {line}")
            tools[int(m[1])] = float(m[2])
        elif m := re.fullmatch(r"T(\d+)", line):
            diameter = tools.get(int(m[1]))
        elif line.startswith("X"):
            m = re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
            if not m or diameter is None:
                raise ValueError(f"invalid Excellon hit or tool: {line}")
            yield float(m[1]), -float(m[2]), diameter
        elif line.startswith(("T", "Y", "G91", "INCH")):
            raise ValueError(f"unexpected Excellon command: {line}")


def npth_gap(a, b):
    # Excellon uses 1 µm increments. Avoid treating exactly 0.45 mm as below it.
    return round(math.dist(a[:2], b[:2]) - (a[2]+b[2])/2, 12)


def closest_npth(hits):
    """Measure the nominal web in the rounded drill export, independent of fab rules."""
    if len(hits) < 2:
        return None
    gap, a, b = min((npth_gap(a, b), a, b) for a, b in combinations(sorted(hits), 2))
    return {"gap_mm": round(gap, 6), "holes_xy_diameter_mm": [a, b]}


def close_npth_pairs(hits, refs):
    """JLCPCB's pad-hole value is a comparison only, not an NPTH acceptance rule."""
    pairs = []
    for (a, ref_a), (b, ref_b) in combinations(sorted(zip(hits, refs, strict=True)), 2):
        gap = npth_gap(a, b)
        if gap < .45:
            pairs.append({"refs": [ref_a, ref_b], "gap_mm": round(gap, 6),
                          "holes_xy_diameter_mm": [a, b]})
    return pairs


def mx_midpoint(holes):
    """Two locator holes, two socket holes and the larger switch centre hole."""
    holes = sorted(holes, key=lambda h: h[2])
    if len(holes) != 5 or not (holes[0][2] == holes[1][2] < holes[2][2] == holes[3][2] < holes[4][2]):
        raise ValueError("cannot identify the MX socket hole pair")
    a, b = holes[2:4]
    return ((a[0]+b[0])/2, (a[1]+b[1])/2)


def check_contact_mask(plot, expected):
    """Check the circle and its reference in KiCad's metric 4.6 Gerber format (nm)."""
    if "%FSLAX46Y46*%" not in plot or "%MOMM*%" not in plot or "%LPC*%" in plot:
        raise ValueError("unexpected mask format or clear polarity")
    circles = {tool: round(float(d)*1e6)
               for tool, d in re.findall(r"%ADD(\d+)C,(\d+(?:\.\d+)?)\*%", plot)}
    ref = diameter = None
    actual = {}
    for line in plot.splitlines():
        if m := re.fullmatch(r"D(\d+)\*", line):
            diameter = circles.get(m[1])
        elif m := re.fullmatch(r"%TO\.C,([^*]+)\*%", line):
            ref = m[1]
        elif line == "%TD*%":
            ref = None
        elif ref in expected:
            flash = re.fullmatch(r"X(-?\d+)Y(-?\d+)D03\*", line)
            if not flash or not diameter or ref in actual:
                raise ValueError(f"{ref}: expected a single circular mask flash")
            actual[ref] = (int(flash[1]), -int(flash[2]), diameter)
    if actual != expected:
        raise ValueError("front mask differs from trial contact openings")


def verify(path, board, footprints, unplaced, mx, electrodes, openings):
    import pcbnew as pcb

    def xy(p):
        return pcb.ToMM(p.x), pcb.ToMM(p.y)

    # The key centre is *not* a top-side pick point for the underside socket.
    paste = {"top": set(), "bottom": set()}
    masks = {"F.Mask": pcb.F_Mask, "B.Mask": pcb.B_Mask}
    copper = {"F.Cu": set(), "B.Cu": set()}
    sockets = set()
    for ref, fp in footprints.items():
        if fp.IsExcludedFromBOM() != (ref in electrodes):
            raise ValueError(f"{ref}: unexpected footprint BOM setting")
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
        run("pcb", "export", "drill", "--excellon-separate-th", "-o", tmp+"/", path)
        run("sch", "export", "bom", "-o", out/"bom.csv", path.with_suffix(".kicad_sch"))
        run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", out/"pos.csv", path)

        for layer in layers.split(","):
            plot = (out/f"{path.stem}-{layer.replace('.', '_')}.gbr").read_text()
            if not plot.rstrip().endswith("M02*"):
                raise ValueError(f"{layer}: incomplete Gerber")
            if layer == "Edge.Cuts":
                edges = []
                for item in board.GetDrawings():
                    if item.GetLayer() != pcb.Edge_Cuts:
                        continue
                    a, b = xy(item.GetStart()), xy(item.GetEnd())
                    if item.GetShape() == pcb.SHAPE_T_SEGMENT:
                        edges.append(min(a, b)+max(a, b))
                    elif item.GetShape() == pcb.SHAPE_T_ARC:
                        edges.append(a+b+xy(item.GetCenter()))
                    else:
                        raise ValueError("unexpected outline primitive")
                match_geometry(layer, edges, profile(plot))
            if layer in copper:
                lands = set(re.findall(r"%TO\.P,([^,]+),([^,*]+)", plot))
                if lands != copper[layer]:
                    raise ValueError(f"{layer}: Gerber lands differ from board")
            if layer == "F.Mask" and openings:
                check_contact_mask(plot, openings)
            if layer.endswith(".Paste") or layer in masks:
                refs = set(re.findall(r"%TO\.C,([^*]+)\*%", plot))
                if layer in masks:
                    expected = {ref for ref, fp in footprints.items()
                                if any(pad.IsOnLayer(masks[layer]) for pad in fp.Pads())}
                else:
                    expected = paste["top" if layer == "F.Paste" else "bottom"]
                if refs != expected:
                    raise ValueError(f"{layer}: Gerber mask/stencil references differ from board")

        # Keep mounting and socket holes separate from plated headers and vias.
        drills = {"PTH": [(*xy(t.GetPosition()), pcb.ToMM(t.GetDrillValue()))
                          for t in board.GetTracks() if isinstance(t, pcb.PCB_VIA)], "NPTH": []}
        npth_refs = {}
        for pad in board.GetPads():
            if pad.HasHole():
                size = pad.GetDrillSize()
                if size.x != size.y:
                    raise ValueError("expected a round drill")
                kind = "NPTH" if pad.GetAttribute() == pcb.PAD_ATTRIB_NPTH else "PTH"
                hole = (*xy(pad.GetPosition()), pcb.ToMM(size.x))
                drills[kind].append(hole)
                if kind == "NPTH":
                    if hole in npth_refs:
                        raise ValueError(f"duplicate NPTH: {hole}")
                    npth_refs[hole] = pad.GetParentFootprint().GetReference()
        for kind, holes in drills.items():
            drill = (out/f"{path.stem}-{kind}.drl").read_text()
            hits = list(drill_hits(drill))
            matched = match_geometry(kind, holes, hits)
            if kind == "NPTH":
                closest = closest_npth(hits)
                close = close_npth_pairs(hits, [npth_refs[h] for h in matched])

        bom = rows(out/"bom.csv", "Refs")
        pos = rows(out/"pos.csv", "Ref")
        if paste["top"] or paste["bottom"] != footprints.keys() - electrodes - {"BT1", "U1"}:
            raise ValueError("expected all SMT parts and only those parts on the bottom stencil")
        if set(bom) != set(footprints).union(unplaced) - electrodes or set(pos) != paste["bottom"]-sockets:
            raise ValueError("unexpected schematic BOM or solder placement references")
        for ref in footprints.keys() - electrodes:
            fp = footprints[ref]
            if (bom[ref]["Footprint"] != fp.GetFPIDAsString() or bom[ref]["Qty"] != "1"
                    or bom[ref]["Value"] != fp.GetValue() or bom[ref]["DNP"]):
                raise ValueError(f"{ref}: BOM differs from board")
            if ref not in pos:
                continue
            p = pos[ref]
            origin = fp.GetPosition()
            side = "top" if fp.GetLayer() == pcb.F_Cu else "bottom"
            if (p["Side"] != side or ref not in paste[side] or p["Val"] != fp.GetValue()
                    or p["Package"] != fp.GetFPIDAsString().split(":")[1]
                    or abs(float(p["PosX"])-pcb.ToMM(origin.x)) > 1e-6
                    or abs(float(p["PosY"])+pcb.ToMM(origin.y)) > 1e-6
                    or abs(math.remainder(float(p["Rot"])-fp.GetOrientationDegrees(), 360)) > 1e-6):
                raise ValueError(f"{ref}: placement differs from KiCad origin, rotation or paste side")
        # Review in KiCad board coordinates. No machine rotation or pickup point is inferred.
        bottom = {}
        for ref in sorted(paste["bottom"]):
            fp = footprints[ref]
            pads = list(fp.Pads())
            pin1, = (p for p in pads if p.GetNumber() == "1")
            part = {"footprint": fp.GetFPIDAsString(), "pad1_xy_mm": xy(pin1.GetPosition()),
                    "pad1_net": pin1.GetNetname(), "kicad_angle_deg": fp.GetOrientationDegrees()}
            if ref in sockets:
                part["socket_hole_midpoint_mm"] = mx_midpoint(
                    [(*xy(p.GetPosition()), pcb.ToMM(p.GetDrillSize().x)) for p in pads
                     if p.GetAttribute() == pcb.PAD_ATTRIB_NPTH])
            else:
                part["origin_xy_mm"] = xy(fp.GetPosition())
            bottom[ref] = part
        print(f"{path.name}: {len(bottom)} bottom parts, closest NPTH pair: {closest}")
        print(f"{path.name}: transient preview, {len(drills['PTH'])} PTH, {len(drills['NPTH'])} NPTH, "
              f"{len(bom)} BOM, {len(pos)} positions, "
              f"{len(sockets)} underside MX sockets excluded; not for manufacture")
        return {"closest_npth": closest, "npth_below_045_mm": close, "bottom_parts": bottom}
