"""Horizontal sensor fit and optical test fixture; not a production holder."""
import argparse
from math import cos, sin, pi, radians
from pathlib import Path

from build123d import Box, Cylinder, Pos, Rot, Sphere

from scripts.layout import ROOT, number, read_yaml
from scripts.orbit_support import geometry, ring
from scripts.plate import check_solid, save, settings


def name(prefix, value):
    return f"{prefix}-{value:.2f}mm".replace(".", "p")


def dimensions(data):
    lists = {}
    for key in ("sensor_tray_widths_mm", "sensor_edge_gaps_mm", "sensor_shims_mm"):
        values = tuple(number(v, key, True) for v in data[key])
        if not values or len({f"{v:.2f}" for v in values}) != len(values):
            raise ValueError(f"invalid or duplicate {key}")
        lists[key] = values
    lift = number(data["sensor_test_lift_mm"], "sensor lift", True)
    if lift < 3:
        raise ValueError("insufficient space beneath ring")
    if any(not 4 <= w <= 16 for w in lists["sensor_tray_widths_mm"]):
        raise ValueError("tray width outside test range")
    if any(not .5 <= v <= 2.5 for v in lists["sensor_edge_gaps_mm"]):
        raise ValueError("edge gap outside test range")
    return (*lists.values(), lift)


def tray(width, s):
    # Open ends and top; PCB edges rest on 1mm shelves at Z=1.8.
    # Center relief keeps underside protrusions clear. No clamping on lens.
    wall, length, height, shelf, floor = 1.2, 10, 3, 1.8, .6
    outer = width + 2*wall
    shape = Pos(0, 0, height/2)*Box(outer, length, height)
    shape -= Pos(0, 0, (height+shelf+1)/2)*Box(width, length+2, height-shelf+1)
    shape -= Pos(0, 0, (shelf+floor+1)/2)*Box(width-2, length+2, shelf-floor+1)
    expected = outer*length*height - width*length*(height-shelf) - (width-2)*length*(shelf-floor)
    return check_solid(shape, expected, s)


def edge_gauge(gaps, s):
    # Open-top slots, to compare a bare PCB edge without forcing it.
    pitch, length, height, depth = 5, 8, 5, 3
    width = pitch*len(gaps)
    shape = Pos(0, 0, height/2)*Box(width, length, height)
    for i, gap in enumerate(gaps):
        x = (i+.5)*pitch-width/2
        shape -= Pos(x, 0, height-depth/2+.5)*Box(gap, length+2, depth+1)
    return check_solid(shape, width*length*height-sum(gaps)*length*depth, s)


def shim(thickness, s):
    return check_solid(Pos(0, 0, thickness/2)*Box(20, 14, thickness), 280*thickness, s)


def stand(g, lift, s):
    # Ring underside is Z=2+lift, not the final case bottom.
    # Existing three mounting holes provide loose alignment, not fasteners.
    base, post, pin, pin_height = 2, 3.5, 1.4, 1
    radius = max(g["outer"], g["mount_r"]+post)+1
    if pin >= g["mount"] or post <= g["mount"] or g["mount_r"]-post <= g["opening"]:
        raise ValueError("stand does not fit the support ring")
    shape = Pos(0, 0, base/2)*Cylinder(radius, base)
    for i in range(3):
        a = pi/3 + i*2*pi/3
        x, y = g["mount_r"]*cos(a), g["mount_r"]*sin(a)
        shape += Pos(x, y, base+lift/2-.05)*Cylinder(post, lift+.1)
        shape += Pos(x, y, base+lift+pin_height/2-.05)*Cylinder(pin, pin_height+.1)
    expected = pi*radius**2*base + 3*pi*(post**2*lift+pin**2*pin_height)
    return check_solid(shape, expected, s)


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


def reference_holder(s):
    """Previously printed and fit-tested holder."""
    shape, cuts = holder_parts()
    for cut in cuts:
        shape -= cut
    expected = 15.2*16*7.7 - 13.7*16*2.8 - 7.8*16*2.5 - 5*12*1.2
    # Print on the insertion end; put the optical aperture upwards in use.
    return check_solid(Pos(0, 7.7, 8)*Rot(90, 0, 0)*shape, expected, s)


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
    widths, gaps, shims, lift = dimensions(data)
    for width in widths:
        save(tray(width, s), args.output/name("sensor-tray", width))
    save(edge_gauge(gaps, s), args.output/"sensor-edge-gauge")
    for thickness in shims:
        save(shim(thickness, s), args.output/name("sensor-shim", thickness))
    save(stand(g, lift, s), args.output/"sensor-stand")
    save(reference_holder(s), args.output/"orbit40-sensor-holder")
    save(integrated_holder(data, g, s), args.output/"orbit40-integrated-56deg")


if __name__ == "__main__":
    main()
