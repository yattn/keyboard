"""C4 PALM cap, a non-electrical fit and travel prototype."""
import argparse
import json
from math import cos, pi, radians, tan
from pathlib import Path

from build123d import Box, Cylinder, Pos, Rot

from scripts.layout import ROOT
from scripts.plate import check_solid, coupon, rounded_box, save, settings


def dimensions():
    trial = json.loads((ROOT/"trials/fan-C4.json").read_text(encoding="utf-8"))
    palms = [p for p in trial["candidate"]["parts"] if p["kind"] == "palm"]
    if len(palms) != 2 or any(trial["palm_caps"][p["side"]] != "C" for p in palms):
        raise ValueError("expected paired C4 PALMs with preset C")
    if (palms[0]["width"], palms[0]["height"]) != (palms[1]["width"], palms[1]["height"]):
        raise ValueError("PALM dimensions differ")
    return palms[0]["width"], palms[0]["height"], trial["dimensions"]["palm"], 10


def cap(s):
    w, d, h, angle = dimensions()
    a = radians(angle)
    roof, radius = 1.5, 1.5
    # Reference MX: stem top 10.2mm above plate, housing 15.6x15.6x6.6,
    # travel 4mm. The actual switch and its center opening are unmeasured.
    stem_top, travel, housing_top, housing_half = 10.2, 4, 6.6, 7.8
    # Nominal cross 4.1 x 1.17mm, plus provisional FDM clearance.
    cross, arm, socket_depth, boss_r = 4.2, 1.32, 3.4, 2.75
    base = stem_top-socket_depth
    boss_top = h-roof+boss_r*tan(a)+.2
    if h-roof-travel-housing_top-housing_half*tan(a) <= 0:
        raise ValueError("roof interferes with reference housing")
    if boss_top >= h-boss_r*tan(a) or base >= stem_top or cross/2 >= boss_r:
        raise ValueError("invalid stem boss")
    # CAD +Y is away from the user; the surface falls toward the user.
    roof_shape = (Pos(0, 0, h-roof/2)*Rot(X=angle)*Box(w, d/cos(a)+2, roof*cos(a))
                  & rounded_box(w, d, 40, radius))
    shape = roof_shape + Pos(0, 0, (base+boss_top)/2)*Cylinder(boss_r, boss_top-base)
    z = (base+stem_top-1)/2
    shape -= Pos(0, 0, z)*Box(cross, arm, socket_depth+1)
    shape -= Pos(0, 0, z)*Box(arm, cross, socket_depth+1)
    expected = (w*d-(4-pi)*radius**2)*roof + pi*boss_r**2*(h-roof-base)
    expected -= (2*cross*arm-arm**2)*socket_depth
    # Contact face down, socket up. No skirt or separate spring.
    return check_solid(Pos(0, 0, h*cos(a))*Rot(X=180-angle)*shape, expected, s)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", type=Path, default=ROOT/"design")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/palm-c4")
    args = parser.parse_args()
    s = settings(args.design)
    save(cap(s), args.output/"palm-C4-cap")
    save(coupon(s.cutout, s), args.output/"palm-C4-plate")


if __name__ == "__main__":
    main()
