"""Fit-tested tilted sensor holder and bearing-seat test parts."""
import argparse
from math import cos, sin, pi, radians
from pathlib import Path

from build123d import Box, Cylinder, Pos, Rot, Sphere

from scripts.layout import ROOT, number, read_yaml
from scripts.orbit_support import geometry, ring, seat_coupon, coupon_diameters, seat_name
from scripts.plate import check_solid, save, settings


def holder_parts():
    """Shared blank and stepped clearances in the optical coordinate system."""
    # x: cross-slot, y: insertion, z: optical axis. Both insertion ends open.
    # Common reference recesses: 2.8mm, 2.5mm, 7.8mm, aperture 5x12mm.
    # New floor and roof 1.2mm, open cable side and provisional stop position.
    def block(x0, x1, y0, y1, z0, z1):
        return Pos((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)*Box(x1-x0, y1-y0, z1-z0)

    return block(-7, 8.2, -8, 8, 0, 7.7), (
        block(-8, 6.7, -9, 9, 1.2, 4.0),
        block(-3.9, 3.9, -9, 9, 4.0, 6.5),
        block(-2.5, 2.5, -6, 6, 6.5, 8.7),
    )


def integrated_holder(data, g, s):
    """One-piece angled ring/holder, dry-fit prototype; +X points to PALM."""
    angle = number(data["sensor_tilt_deg"], "sensor tilt", True)
    gap = number(data["sensor_roof_gap_mm"], "roof gap", True)
    floor = number(data["sensor_case_floor_mm"], "floor", True)
    case_height = number(data["sensor_case_height_mm"], "case height", True)
    a = radians(angle)
    radius = g["ball_center_z"] - data["ball_bottom_clearance_mm"]
    distance = radius + gap
    place = (Pos(distance*sin(a), 0, g["ball_center_z"]-distance*cos(a))
             * Rot(Z=-90) * Rot(X=angle) * Pos(0, 0, -7.7))
    blank, cuts = holder_parts()
    blank = place * blank
    bb = blank.bounding_box()
    if bb.min.Z < floor+.5-1e-6 or bb.max.Z > case_height-.5+1e-6:
        raise ValueError("sensor holder exceeds provisional case clearance")
    base = Pos(0, 0, g["height"]/2)*ring(g, s)
    overlap = (base & blank).volume
    if overlap <= 0:
        raise ValueError("holder must join ring")
    expected = base.volume + blank.volume - overlap
    shape = base + blank
    for cut in cuts:
        cut = place * cut
        expected -= (shape & cut).volume
        shape -= cut
    shape = check_solid(shape, expected, s)
    # Do not cut the existing bearing seats or obstruct the original holes.
    def clear(other):
        if (shape & other).volume > 1e-6:
            raise ValueError("sphere or mounting hole interference")
    clear(Pos(0, 0, g["ball_center_z"])*Sphere(radius))
    for i in range(3):
        a = i*2*pi/3
        x, y = g["contact_r"]*cos(a), g["contact_r"]*sin(a)
        clear(Pos(x, y, g["contact_z"])*Sphere(g["bearing"]))
        guard = Pos(x, y, g["height"]-g["depth"]/2)*Cylinder(g["pocket"]+data["min_web_mm"], g["depth"])
        if ((base & guard) - shape).volume > 1e-6:
            raise ValueError("bearing seat wall reduced")
        a += pi/3
        clear(Pos(g["mount_r"]*cos(a), g["mount_r"]*sin(a), g["height"]/2)
              * Cylinder(g["mount"], g["height"]+2))
    return shape


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/orbit-support")
    args = p.parse_args()
    data = read_yaml(args.design/"orbit40-test.yaml")
    g, s = geometry(data), settings(args.design)
    for diameter in coupon_diameters(data, g):
        save(seat_coupon(g, diameter, s), args.output/seat_name(diameter))
    save(integrated_holder(data, g, s), args.output/"orbit40-integrated-56deg")


if __name__ == "__main__":
    main()
