"""C4 enclosure clearance CAD; not release-ready manufacturing geometry."""
import argparse
import json
from dataclasses import replace
from itertools import combinations
from math import cos, pi, sin
from pathlib import Path

from build123d import Box, Cylinder, Face, Pos, Rot, Sphere, Wire, extrude

from scripts.candidate import default_shape, validate_candidate
from scripts.layout import ROOT, corners, overlaps, read_yaml
from scripts.orbit_sensor import integrated_holder
from scripts.orbit_support import geometry
from scripts.plate import check_solid, save, settings


def hull(points):
    points = sorted(set(points))

    def chain(items):
        out = []
        for x, y in items:
            while len(out) > 1:
                (a, b), (c, d) = out[-2:]
                if (c-a)*(y-b)-(d-b)*(x-a) > 1e-9:
                    break
                out.pop()
            out.append((x, y))
        return out[:-1]

    return chain(points) + chain(reversed(points))


def outline(parts, axis, margin, side):
    """Same symmetric convex envelope and 20-segment round margin as C4 mock."""
    points = []
    for p in parts:
        if p.kind == "ball":
            q = [(p.x+p.width/2*cos(i*pi/32), p.y+p.width/2*sin(i*pi/32))
                 for i in range(64)]
        else:
            q = corners(p)
        points.extend((x if p.side == side else axis-x, -y) for x, y in q)
    return hull((x+margin*cos(i*pi/10), y+margin*sin(i*pi/10))
                for x, y in hull(points) for i in range(20))


def prism(points, z, height):
    face = Face(Wire.make_polygon([(x, y, z) for x, y in points], close=True))
    return extrude(face, amount=height, dir=(0, 0, 1))


def volume_intersection(a, b):
    return (a & b).volume


def empty(a, b, reason):
    if volume_intersection(a, b) > 1e-6:
        raise ValueError(reason)


def window(ball, radius, bounds, z0, z1):
    """Connected circular ball clearance and rectangular sensor-side relief."""
    h = z1-z0
    x0, x1, y0, y1 = bounds
    center = (z0+z1)/2
    circle = Pos(ball.x, -ball.y, center)*Cylinder(radius, h)
    slot = Pos(ball.x+(x0+x1)/2, -ball.y+(y0+y1)/2, center)*Box(x1-x0, y1-y0, h)
    return circle + slot


def switch_box(p, width, z0, z1):
    return (Pos(p.x, -p.y, (z0+z1)/2)*Rot(Z=-p.angle)
            *Box(width, width, z1-z0))


def models(design=ROOT/"design"):
    data = default_shape(design)
    parts, diameter = validate_candidate(data["candidate"], design)
    d = data["dimensions"]
    s = settings(design)
    orbit = read_yaml(design/"orbit40-test.yaml")
    g = geometry(orbit)
    h = d["height"]
    floor = orbit["sensor_case_floor_mm"]
    wall = 2
    if d["front"] != d["side"] or d["back"] != d["side"]:
        raise ValueError("this C4 clearance design requires equal margins")
    if d["side"] <= wall or diameter != orbit["ball_diameter_mm"]:
        raise ValueError("unexpected C4 envelope")
    if h != orbit["sensor_case_height_mm"] or h+d["exposure"]-diameter/2 != g["ball_center_z"]:
        raise ValueError("C4 ball height changed")
    axis = 5*read_yaml(design/"layout.yaml")["pitch_mm"][0]
    ball = next(p for p in parts if p.kind == "ball")
    sphere = Pos(ball.x, -ball.y, g["ball_center_z"])*Sphere(diameter/2)
    unit = Pos(ball.x, -ball.y, 0)*integrated_holder(orbit, g, s)
    deck_z = h-s.thickness
    # Trial dimensions: PCB top 5 mm below deck top, board thickness 1.6 mm.
    pcb_top, pcb_bottom = h-5, h-5-1.6
    # Conservative windows derived from the actual 56-degree STEP sections.
    # The extra top relief is provisional FPC access, not a cable bend specification.
    deck_cut = window(ball, diameter/2+.5, (18, 26.5, -9.2, 8), deck_z-1, h+1)
    pcb_cut = window(ball, 18.5, (16, 30.1, -9.2, 8), pcb_bottom, pcb_top)
    slab = Pos(ball.x, -ball.y, (pcb_top+pcb_bottom)/2)*Box(100, 100, pcb_top-pcb_bottom)
    for object_ in (unit, sphere):
        if ((object_ & slab) - pcb_cut).volume > 1e-6:
            raise ValueError("PCB keepout does not cover the ball or sensor")

    result = {}
    report = {"status": "clearance CAD only; do not print for assembly",
              "case_height_mm": h, "floor_mm": floor, "nominal_wall_mm": wall,
              "plate_mm": s.thickness, "ball_center_z_mm": g["ball_center_z"],
              "sensor_tilt_deg": orbit["sensor_tilt_deg"],
              "right_pcb_keepout": {"center_xy_mm": [ball.x, -ball.y],
                                    "z_mm": [pcb_bottom, pcb_top],
                                    "circle_radius_mm": 18.5,
                                    "rectangle_relative_xy_mm": [16, 30.1, -9.2, 8]},
              "unresolved": ["PCB and sockets", "battery and BMP Boost mounting",
                             "USB/FPC routing", "case fasteners", "ball retention",
                             "printability and physical tests"]}
    for side in ("left", "right"):
        outer = outline(parts, axis, d["side"], side)
        inner = outline(parts, axis, d["side"]-wall, side)
        keys = [p for p in parts if p.side == side and p.kind != "ball"]
        expanded = [replace(p, width=s.cutout+s.web, height=s.cutout+s.web) for p in keys]
        if any(overlaps(a, b) for a, b in combinations(expanded, 2)):
            raise ValueError("switch holes too close")
        deck = prism(outer, deck_z, s.thickness)
        floor_shape = prism(outer, 0, floor)
        outside = prism(outer, 0, deck_z)
        cavity = prism(inner, floor, deck_z-floor+1)
        bottom = outside - cavity
        expected = outside.volume-volume_intersection(outside, cavity)
        for p in keys:
            cut = switch_box(p, s.cutout, deck_z-1, h+1)
            if abs(volume_intersection(deck, cut)-s.cutout**2*s.thickness) > 1e-5:
                raise ValueError("switch hole outside deck")
            deck -= cut
            # Conservative MX body envelope, not a verified socket footprint.
            body = switch_box(p, 15.6, floor, h)
            empty(bottom-floor_shape, body, "MX envelope meets case wall")
            if side == "right":
                empty(unit, body, "MX envelope meets sensor unit")
                empty(pcb_cut, body, "PCB keepout meets MX envelope")
                empty(deck_cut, switch_box(p, s.cutout+2*s.web, deck_z-1, h+1),
                      "insufficient web near trackball window")
        expected_deck = prism(outer, deck_z, s.thickness).volume-len(keys)*s.cutout**2*s.thickness
        if side == "right":
            expected_deck -= volume_intersection(deck, deck_cut)
            deck -= deck_cut
            empty(deck, unit, "sensor intersects deck")
            empty(deck, sphere, "ball intersects deck")
            empty(bottom-floor_shape, unit, "unit intersects case wall")
            overlap = volume_intersection(bottom, unit)
            if overlap <= 0 or abs(overlap-volume_intersection(floor_shape, unit)) > 1e-5:
                raise ValueError("unexpected floor/unit overlap")
            expected += unit.volume-overlap
            bottom += unit
            empty(bottom, sphere, "ball intersects bottom")
        check_solid(deck, expected_deck, s)
        check_solid(bottom, expected, s)
        empty(deck, bottom, "top and bottom overlap")
        result[f"c4-{side}-plate"] = deck
        result[f"c4-{side}-bottom"] = bottom
        bb = deck.bounding_box()
        report[side] = {"switch_count": len(keys), "size_mm": [bb.size.X, bb.size.Y, h]}
    return result, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"generated/c4-integration")
    args = parser.parse_args()
    shapes, report = models()
    for name, shape in shapes.items():
        save(shape, args.output/name)
    (args.output/"integration-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
