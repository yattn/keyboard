"""Replay C4 carrier copper in millimetres. Track/via sizes follow Torabo Tsuki LP M/L."""
from hashlib import sha256
import json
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
        for name, (start, end) in junctions.items():
            trace(board.FindNet(name), pcb.B_Cu, start, end)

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
