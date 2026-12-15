"""Unpowered #110 assembly trial. Straight square press fit, with the original T head and common stand and face."""
import argparse
from math import cos, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Pos, Rot, Sphere

from scripts import dpad_clearance, dpad_common
from scripts.cad_output import fresh_output
from scripts.enclosure import cylinder
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, empty, save, settings


def geometry(design):
    d = read_yaml(design/"dpad-test.yaml")
    deck = read_yaml(design/"electronics.yaml")["c4_placement"]["pcb_top_below_plate_mm"]
    s = settings(design)
    parts, feet, tip, pivot = dpad_common.geometry(d, s, deck, d["common_foot_extension_mm"])
    cap, upper = parts["cap"], parts["upper"]

    # Replace only the bearing, preserving the common pivot and four feet.
    # The full-height spherical contact band must remain above the cut face
    # of the shoulder even at the nearest edge of the offset, tilted rim.
    rim = 3.4
    radius = hypot(rim, pivot-deck)
    stop, h = dpad_clearance.STOP, d["trial_membrane_height_mm"]
    theta = radians(d["trial_tilt_deg"])
    near = rim-d["trial_offset_mm"]
    contact = near*cos(theta)-sqrt(radius**2-near**2)*sin(theta)
    flat = sqrt(radius**2-(pivot-stop)**2)
    if not (flat < contact and deck-h >= s.web and
            d["contact_radius_mm"]-d["common_foot_opening_mm"]/2-rim >= s.web and
            rim > d["common_bearing_diameter_mm"]/2 and radius+d["foot_diameter_mm"]/2 < d["contact_radius_mm"]):
        raise ValueError("plate-key trial lacks bearing contact or support")
    upper -= cylinder(d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]/2, 0, h)
    upper -= cylinder(rim, 0, deck+1)
    cap -= cylinder(radius, 0, pivot)
    cap += (Pos(0, 0, pivot)*Sphere(radius, arc_size1=-90, arc_size2=0, align=None)
            & cylinder(radius+.1, stop, pivot+.1))
    top = cap.bounding_box().max.Z
    cap -= Pos(0, 0, top)*Rot(X=180)*dpad_clearance.keyway(d, 0, 0, top-stop)

    key = dpad_clearance.plate_key(d)
    key = Pos(0, -dpad_clearance.HEAD_THICKNESS/2, 0)*Rot(X=-90)*key
    parts.update(upper=upper, cap=cap, pin=key)
    for part in (upper, cap, key):
        check_solid(part, None, s)
    for name in ("cap", "upper", "face", "base"):
        empty(key, parts[name], f"plate key meets {name}")
    return {**d, "common_bearing_diameter_mm": 2*rim}, parts, feet, tip, pivot


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/dpad-plate-key")
    args = p.parse_args()
    _, parts, *_ = geometry(args.design)
    with fresh_output(args.output) as out:
        for name in ("cap", "upper"):
            save(dpad_common.print_pose(name, parts[name]), out/f"dpad-plate-{name}")
        pin = Rot(X=90)*Pos(0, dpad_clearance.HEAD_THICKNESS/2, 0)*parts["pin"]
        save(pin, out/"dpad-plate-pin")


if __name__ == "__main__":
    main()
