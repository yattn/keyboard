"""Read the saved KiCad board into read-only SVG geometry, in the CAD XY frame."""
from collections import defaultdict

import pcbnew as pcb


def coord(value):
    # The viewer uses millimetres. One micron of rounding is below its resolution.
    return f"{pcb.ToMM(value):.3f}".rstrip("0").rstrip(".")


def xy(point):
    return f"{coord(point.x)} {coord(point.y)}"


def path(polys):
    def loop(chain):
        return "M" + " ".join(xy(chain.CPoint(i)) for i in range(chain.PointCount())) + "Z"

    return "".join(loop(polys.COutline(i)) +
                   "".join(loop(polys.CHole(i, j)) for j in range(polys.HoleCount(i)))
                   for i in range(polys.OutlineCount()))


def artwork(item, layer):
    polygons = pcb.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(polygons, layer, 0, pcb.FromMM(.01), pcb.ERROR_INSIDE)
    return path(polygons)


def board_view(board):
    outlines = pcb.SHAPE_POLY_SET()
    # KiCad 10 added the required infer-outline argument. Always use the board edge.
    args = (False,) if int(pcb.GetBuildVersion().split(".")[0]) >= 10 else ()
    if board.GetCopperLayerCount() != 2 or not board.GetBoardPolygonOutlines(outlines, *args):
        raise ValueError("PCB viewer requires a closed two-layer board")
    if board.Zones():
        raise ValueError("PCB viewer does not yet include filled zones")
    result = {"outline": path(outlines), "layers": {}, "parts": [], "holes": []}
    error = pcb.FromMM(.01)
    footprints = sorted(board.GetFootprints(), key=lambda f: f.GetReference())
    for layer, fab, side in ((pcb.F_Cu, pcb.F_Fab, "front"), (pcb.B_Cu, pcb.B_Fab, "back")):
        traces, lands = defaultdict(list), defaultdict(list)
        for item in board.GetTracks():
            if item.IsOnLayer(layer):
                target = lands if isinstance(item, pcb.PCB_VIA) else traces
                target[item.GetNetname()].append(artwork(item, layer))
        for fp in footprints:
            for pad in fp.Pads():
                if pad.IsOnLayer(layer) and pad.GetAttribute() != pcb.PAD_ATTRIB_NPTH:
                    lands[pad.GetNetname()].append(artwork(pad, layer))
            graphics = "".join(artwork(item, fab) for item in fp.GraphicalItems()
                               if isinstance(item, pcb.PCB_SHAPE) and item.GetLayer() == fab)
            if graphics or fp.GetLayer() == layer:
                p = fp.GetPosition()
                result["parts"].append([side, fp.GetReference(), fp.GetValue(),
                                        float(coord(p.x)), float(coord(p.y)), graphics])
        result["layers"][side] = {
            "traces": {net: "".join(shapes) for net, shapes in sorted(traces.items())},
            "lands": {net: "".join(shapes) for net, shapes in sorted(lands.items())},
        }
    for pad in board.GetPads():
        if pad.HasHole():
            hole = pcb.SHAPE_POLY_SET()
            pad.TransformHoleToPolygon(hole, 0, error, pcb.ERROR_INSIDE)
            result["holes"].append(path(hole))
    for item in board.GetTracks():
        if isinstance(item, pcb.PCB_VIA):
            p = item.GetPosition()
            result["holes"].append([float(coord(p.x)), float(coord(p.y)),
                                    pcb.ToMM(item.GetDrillValue()) / 2])
    return result
