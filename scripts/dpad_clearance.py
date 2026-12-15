"""Unpowered #110 desk gauge: central rubber clearance and a separate plate-key fit."""
import argparse
from pathlib import Path

from build123d import Box, Face, Pos, Wire, extrude

from scripts.cad_output import fresh_output
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, save, settings


def outline(points, thickness):
    return extrude(Face(Wire.make_polygon([(x, y, 0) for x, y in points], close=True)),
                   amount=thickness, dir=(0, 0, 1))


# Accepted plate-key coupon. Z=0 is the PCB contact plane in the fixture.
STOP = 4.4
HEAD_THICKNESS = 2.0


def keyway(d, x, y, depth):
    """The face key's straight square fit, with both parts printed flat."""
    width = d["socket_width_mm"]
    offset = (d["peg_width_mm"]-HEAD_THICKNESS)/2
    return Pos(x, y-offset, depth/2)*Box(width, width, depth+2)


def plate_key(d):
    """Keep the T head and shoulder; use the proven square face peg."""
    side = [(4.60, 2.), (4.60, 3.05), (2.50, 3.15), (2.32, 3.33), (2.32, STOP)]
    head = outline([(a, -b) for a, b in side+[(-x, z) for x, z in reversed(side)]], HEAD_THICKNESS)
    width, length = d["peg_width_mm"], d["face_pin_length_mm"]
    return head + Pos(0, -STOP-length/2, width/2)*Box(width, length, width)


def models(design):
    d = read_yaml(design/"dpad-test.yaml")
    s = settings(design)
    # X = left/right. The gauge prints on its side, so Y is height above
    # the desk and Z spans the 4.4 mm wide strip. The V points at centre.
    outer, inner = d["fixture_width_mm"]/2, d["gauge_diameter_mm"]/2+.5
    rail = d["trial_membrane_height_mm"]+1.4
    half, depth, gap = 5.55, 4.4, 1.2
    right = [(0, rail+1.4), (.8, rail+2.2), (outer, rail+2.2),
             (outer, 0), (inner, 0), (inner, rail), (half, rail), (half, gap)]
    gauge = outline(right + [(-x, y) for x, y in reversed(right[1:])], depth)

    gauge -= keyway(d, -(outer+inner)/2, 3.8, depth)
    parts = {"gauge": gauge, "pin": plate_key(d)}
    for p in parts.values():
        check_solid(p, None, s)
    return parts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/dpad-clearance")
    args = p.parse_args()
    parts = models(args.design)
    with fresh_output(args.output) as out:
        for name, part in parts.items():
            save(part, out/f"dpad-{name}")


if __name__ == "__main__":
    main()
