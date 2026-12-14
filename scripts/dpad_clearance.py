"""Unpowered #110 desk gauge: central rubber clearance and a separate plate-key fit."""
import argparse
from pathlib import Path

from build123d import Face, Wire, extrude

from scripts.cad_output import fresh_output
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, save, settings


def outline(points, thickness):
    return extrude(Face(Wire.make_polygon([(x, y, 0) for x, y in points], close=True)),
                   amount=thickness, dir=(0, 0, 1))


# Accepted plate-key coupon. Z=0 is the PCB contact plane in the fixture.
STOP = 4.4
HALF_WIDTH = 1.60


def keyway(x, y, depth):
    """Open socket in print coordinates, lead-in on the last layer."""
    mouth, flank = 1.825, 1.2
    side = [(HALF_WIDTH, -1), (HALF_WIDTH, depth-.34), (mouth, depth), (mouth, depth+1)]
    hole = Face(Wire.make_polygon([(x+u, y-flank, v) for u, v in
                                   side+[(-a, b) for a, b in reversed(side)]], close=True))
    return extrude(hole, amount=2*flank, dir=(0, 1, 0))


def plate_key():
    """Print flat: each layer runs from the head into the full-width stem."""
    side = [(4.60, 2.), (4.60, 3.05), (2.50, 3.15), (2.32, 3.33),
            (2.32, STOP), (HALF_WIDTH, STOP), (HALF_WIDTH, STOP+1.65), (1.10, STOP+2.15)]
    return outline([(a, -b) for a, b in side+[(-x, z) for x, z in reversed(side)]], 2.0)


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

    gauge -= keyway(-(outer+inner)/2, 3.8, depth)
    parts = {"gauge": gauge, "pin": plate_key()}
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
