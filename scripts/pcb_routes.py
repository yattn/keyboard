"""Replay C4 carrier copper in millimetres. Track/via sizes follow Torabo Tsuki LP M/L."""
from hashlib import sha256
import json
import math
from pathlib import Path

import pcbnew as pcb

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {"F.Cu": pcb.F_Cu, "B.Cu": pcb.B_Cu}


def placement_sha256(board, edges):
    """Bind tracks to pad geometry, assignments and the CAD boundary, not KiCad UUIDs."""
    # 0.0001 mm absorbs KiCad's nm-scale rounding; OCCT can reverse or reorder edges.
    def xy(point):
        return (round(point.x/100), round(point.y/100))

    pads = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            layers = p.GetLayerSet()
            net = p.GetNetname()
            pads.append((fp.GetReference(), p.GetNumber(), "NC" if net.startswith("unconnected-") else net,
                         layers.Contains(pcb.F_Cu), layers.Contains(pcb.B_Cu), xy(p.GetPosition()),
                         xy(p.GetSize()), xy(p.GetDrillSize()), round(p.GetOrientationDegrees()*10000)%3600000,
                         int(p.GetShape())))
    cuts = []
    for edge in edges:
        points = [(round(x*10000), round(y*10000)) for x, y in edge]
        cuts.append(min(points, points[::-1]))
    return sha256(json.dumps([sorted(pads), sorted(cuts)]).encode()).hexdigest()


def route(board, side, edges, *, dpad_footprint=None):
    path = "routes-dpad-trial.json" if dpad_footprint else f"routes-{side}.json"
    data = json.loads((ROOT/"pcb"/path).read_text())
    if dpad_footprint and data["footprint_sha256"] != sha256(dpad_footprint.read_bytes()).hexdigest():
        raise ValueError("D-pad pad geometry changed; reevaluate before replaying trial copper")
    actual = placement_sha256(board, edges)
    if data["placement_sha256"] != actual:
        raise ValueError(f"{side}: placement changed ({actual}); reroute before replaying copper")

    def trace(net, layer, start, end):
        track = pcb.PCB_TRACK(board)
        track.SetLayer(layer)
        track.SetStart(start)
        track.SetEnd(end)
        track.SetWidth(pcb.FromMM(0.25))
        track.SetNet(net)
        board.Add(track)

    if not dpad_footprint:
        # MX switch and cathode share one underside trace.
        junctions = {}
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetname().endswith("_J"):
                    junctions.setdefault(pad.GetNetname(), []).append(pad.GetPosition())
        for name, pads in junctions.items():
            if len(pads) == 1:  # D-pad cathode: no electrode until trial copper is added.
                continue
            trace(board.FindNet(name), pcb.B_Cu, *pads)

    for name, paths in data["routes"].items():
        net = board.FindNet("/"+name)
        if not net or not net.GetNetCode():
            raise ValueError(f"{side}: unknown route net {name}")
        for layer, *coords in paths:
            points = [pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(y)) for x, y in coords]
            if layer == "via":
                at, = points
                via = pcb.PCB_VIA(board)
                via.SetPosition(at)
                via.SetLayerPair(pcb.F_Cu, pcb.B_Cu)
                via.SetWidth(pcb.FromMM(0.8))
                via.SetDrill(pcb.FromMM(0.4))
                via.SetNet(net)
                board.Add(via)
            else:
                if len(points) < 2:
                    raise ValueError(f"{side}: incomplete trace on {name}")
                for start, end in zip(points, points[1:]):
                    trace(net, LAYERS[layer], start, end)


def verify_supports(board, outlines):
    """Check the actual bearing faces against underside mask openings and drilled holes."""
    if not outlines:
        raise ValueError("missing PCB supports in the CAD report")
    seats = []
    for ring in outlines:
        seat = pcb.SHAPE_POLY_SET()
        seat.NewOutline()
        for x, y in ring:
            seat.Append(pcb.FromMM(x), pcb.FromMM(y))
        if seat.Area() <= 0 or seat.IsSelfIntersecting():
            raise ValueError("invalid PCB support outline")
        seats.append(seat)

    error = pcb.FromMM(.001)

    def check(shape, name):
        if any(seat.Collide(shape) for seat in seats):
            raise ValueError(f"{name} overlaps a bottom PCB support")

    for fp in board.GetFootprints():
        for pad in fp.Pads():
            ref = f"{fp.GetReference()}.{pad.GetNumber()}"
            if pad.IsOnLayer(pcb.B_Mask):
                opening = pcb.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(opening, pcb.B_Mask, pad.GetSolderMaskExpansion(pcb.B_Mask),
                                            error, pcb.ERROR_OUTSIDE)
                check(opening, f"{ref} B.Mask")
            if pad.HasHole():
                hole = pcb.SHAPE_POLY_SET()
                pad.TransformHoleToPolygon(hole, 0, error, pcb.ERROR_OUTSIDE)
                check(hole, f"{ref} hole")
    for via in board.GetTracks():
        if isinstance(via, pcb.PCB_VIA):
            hole = pcb.SHAPE_POLY_SET()
            pcb.SHAPE_CIRCLE(via.GetPosition(), via.GetDrillValue()//2).TransformToPolygon(
                hole, error, pcb.ERROR_OUTSIDE)
            check(hole, f"{via.GetNetname()} via hole")


def verify_contacts(board, inputs, dpad):
    """#136: bound the entire assumed rubber misalignment, not only the four nominal centres."""
    # Photo estimate for this test only; neither a production diameter nor a physical tolerance.
    radius = 5.0/2
    if not (0 <= dpad["sample_yaw_deg"] <= 180 and dpad["sample_offset_mm"] >= 0):
        raise ValueError("invalid trial contact movement")
    offset = math.sqrt(2)*dpad["sample_offset_mm"]
    half_yaw = math.radians(dpad["sample_yaw_deg"])/2
    openings = {}
    for i, item in enumerate(inputs, 1):
        if item["switch"] != "rubber":
            continue
        ref = f"SW{i}"
        electrode = board.FindFootprintByReference(ref)
        diode = board.FindFootprintByReference(f"D{i}")
        xy = dpad["contact_centers_xy_mm"][item["id"].rsplit("_", 1)[1].lower()]
        centre = pcb.VECTOR2I(*(pcb.FromMM(v) for v in xy))
        if electrode.GetPosition() != centre or diode.GetLayer() != pcb.B_Cu:
            raise ValueError(f"{ref}: contact centre or diode face changed")
        pads = [p for p in electrode.Pads() if p.GetNumber()]
        mask, = (p for p in electrode.Pads() if not p.GetNumber())
        if len(pads) != 2 or any(p.HasHole() or set(p.GetLayerSet().Seq()) != {pcb.F_Cu} for p in pads):
            raise ValueError(f"{ref}: expected two front copper contacts without paste or holes")
        size = mask.GetSize()
        if (mask.GetPosition() != centre or mask.GetShape() != pcb.PAD_SHAPE_CIRCLE
                or size.x != size.y or mask.HasHole() or set(mask.GetLayerSet().Seq()) != {pcb.F_Mask}):
            raise ValueError(f"{ref}: expected one centred circular front mask opening")
        openings[ref] = (centre.x, centre.y, size.x)
        junction = "/"+item["id"]+"_J"
        if ({p.GetNumber(): p.GetNetname() for p in pads} != {"1": junction, "2": f'/COL{item["column"]}'}
                or {p.GetNumber(): p.GetNetname() for p in diode.Pads()}
                != {"1": junction, "2": f'/ROW{item["row"]}'}):
            raise ValueError(f"{ref}: expected ROW to anode, cathode to electrode 1, electrode 2 to COL")

        # The inner disk stays under the rubber at every sampled offset and yaw.
        motion = offset + 2*math.dist(xy, dpad["center_xy_mm"])*math.sin(half_yaw)
        if motion >= radius:
            raise ValueError(f"{ref}: no common trial contact area")
        common = pcb.SHAPE_POLY_SET()
        error = pcb.FromMM(.001)
        pcb.SHAPE_CIRCLE(centre, pcb.FromMM(radius-motion)).TransformToPolygon(common, error, pcb.ERROR_INSIDE)
        areas = []
        for pad in pads:
            copper = pcb.SHAPE_POLY_SET()
            pad.TransformShapeToPolygon(copper, pcb.F_Cu, 0, error, pcb.ERROR_INSIDE)
            copper.BooleanIntersection(common)
            areas.append(copper.Area()/pcb.FromMM(1)**2)
            if areas[-1] <= 0:
                raise ValueError(f"{ref}.{pad.GetNumber()}: no copper in common trial contact area")
        print(f"{ref}: common overlap per electrode (mm²) {areas[0]:.3f}, {areas[1]:.3f}")

        # Keep the mask step outside the moving pill. Only the two feeds may enter the opening.
        sweep = radius + motion
        opening = pcb.ToMM(size.x)/2
        if opening - sweep < .20:
            raise ValueError(f"{ref}: insufficient mask clearance around the moving contact")
        limit = math.ceil(size.x/2)
        hole = annulus = math.inf
        for t in board.GetTracks():
            if isinstance(t, pcb.PCB_VIA):
                gap = pcb.ToMM((t.GetPosition()-centre).EuclideanNorm()) - opening
                hole = min(hole, gap-pcb.ToMM(t.GetDrillValue())/2)
                annulus = min(annulus, gap-pcb.ToMM(t.GetWidth(pcb.F_Cu))/2)
            elif t.GetLayer() == pcb.F_Cu and t.HitTest(centre, limit):
                # A feed can consist of several segments. Reject unrelated nets.
                if t.GetNetname() not in {p.GetNetname() for p in pads}:
                    raise ValueError(f"{ref}: stray trace in mask opening")
        if min(hole, annulus) <= 0:
            raise ValueError(f"{ref}: via in mask opening: drill {hole:.4f}, copper {annulus:.4f} mm")
        for fp in board.GetFootprints():
            if fp.GetReference() != ref and any((p.HasHole() or p.IsOnLayer(pcb.F_Cu))
                                                and p.HitTest(centre, limit) for p in fp.Pads()):
                raise ValueError(f"{ref}: pad or hole in mask opening")
        print(f"{ref}: mask radius {opening:.4f} mm, moving contact margin {opening-sweep:.4f} mm, "
              f"mask to via hole/copper {hole:.4f}/{annulus:.4f} mm")
    return openings
