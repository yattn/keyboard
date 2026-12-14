"""B3, an unpowered C4 closure trial. Neither latch is used in the enclosure yet."""
import argparse
import json
from math import asin, degrees, radians, sin
from pathlib import Path

from build123d import Compound, Face, Plane, Pos, Rot, Wire, extrude

from scripts.c4_latch import block
from scripts.cad_output import fresh_output
from scripts.layout import ROOT
from scripts.plate import check_solid, empty, save, settings, volume_intersection

# Fixed physical coupon, in mm. u is measured inward from each outer wall.
WIDTH, LENGTH, HEIGHT = 44, 44, 8.4
FLOOR, ROOF, WALL = 1.2, 1.5, 2.0
SHOULDER_U, NOSE_U, SHELF_Z, FACE_Z = 3.0, 1.45, 3.0, 3.2
GUIDE_GAP, PUSH = .24, 2.1
HEEL_Z, BRIDGE_Z = 2.0, 2.4
RETRACTION_PROBE = .4
FIXED_Y, RELEASE_Y = 12, 32
FIXED_HALF, RELEASE_HALF = 2.6, 3.5


def position(part, x, y, inside):
    return Pos(x, y, 0)*(part if inside == 1 else part.mirror(Plane.YZ))


def section(points, y0, y1):
    profile = Face(Wire.make_polygon([(u, y0, z) for u, z in points], close=True))
    return extrude(profile, amount=y1-y0, dir=(0, 1, 0))


def pocket(half):
    """The retained tooth bears down on the flat floor of this recess."""
    patch = block(WALL-.2, SHOULDER_U, -half-.9, half+.9, FLOOR, 6.1)
    cut = block(1.05, SHOULDER_U+.2, -half-.3, half+.3, SHELF_Z, 5.25)
    # The ends are relieved below the shoulder for the tooth's print braces.
    lip = half-1.25
    for start, end in ((-half-.3, -lip), (lip, half+.3)):
        cut += block(1.05, SHOULDER_U+.2, start, end, FLOOR-.1, SHELF_Z+.1)
    return patch, cut


def tooth(half):
    """Use the ramp for insertion only; the loaded underside is horizontal."""
    shape = section(((3.75, 0), (5.35, 0), (5.35, 4.8), (3.4, 4.8),
                     (NOSE_U, 3.9), (NOSE_U, FACE_Z), (3.75, FACE_Z)), -half, half)
    for lo, hi in ((-half, -half+.85), (half-.85, half)):
        shape += section(((3.75, 1.1), (3.75, FACE_Z), (NOSE_U, FACE_Z)), lo, hi)
    return shape.clean()


def release():
    """In-plane release beam; two fixed bridges take the heel's pull in Z."""
    head = tooth(RELEASE_HALF)
    stem = block(3.75, 5.35, -28.5, -3.3, 0, HEEL_Z)
    heel = block(3.75, 5.35, 3.3, 6.25, 0, HEEL_Z)
    # A recessed nail-access bay and a wider flush pad for a positive
    # release stop. This does not open an exposed slot in the outer wall.
    pad = block(3.75, 6.18, -3.5, 3.5, 0, FLOOR)
    slot = block(3.50, 8.30, -27, 7.05, -.1, FLOOR+.1)
    slot += block(.95, 3.60, -3.05, 3.05, -.1, FLOOR+.1)
    bridges = []
    for lo, hi in ((-6.45, -4.95), (4.95, 6.45)):
        bridge = block(2.4, 9.5, lo, hi, BRIDGE_Z, 3.8)
        bridge += block(2.4, 3.5, lo, hi, FLOOR, BRIDGE_Z)
        bridge += block(8.3, 9.5, lo, hi, FLOOR, BRIDGE_Z)
        bridges.append(bridge)
    head = head+pad
    return head+stem+heel, slot, bridges, Compound(children=[head, heel,
        block(3.75, 5.35, -6.5, -3.4, 0, HEEL_Z)])


def models():
    upper = block(0, WIDTH, 0, LENGTH, FLOOR, HEIGHT)-block(
        WALL, WIDTH-WALL, WALL, LENGTH-WALL, 0, HEIGHT-ROOF)
    floor = block(0, WIDTH, 0, LENGTH, 0, FLOOR)
    for x, y, sign, half in ((0, FIXED_Y, 1, FIXED_HALF), (WIDTH, RELEASE_Y, -1, RELEASE_HALF)):
        patch, cut = pocket(half)
        upper = (upper+position(patch, x, y, sign))-position(cut, x, y, sign)
    # Corner guides define XY play and are not retaining teeth.
    lead = WALL+GUIDE_GAP
    for x, sign in ((0, 1), (WIDTH, -1)):
        for y in (lead, LENGTH-lead-3.4):
            floor += position(block(lead, lead+2, 0, 3.4, FLOOR, 2.6), x, y, sign)
    fixed = position(tooth(FIXED_HALF), 0, FIXED_Y, 1)
    mobile, slot, bridges, moving = release()
    moving = position(moving, WIDTH, RELEASE_Y, -1)
    braces = [position(b, WIDTH, RELEASE_Y, -1) for b in bridges]
    floor = floor-position(slot, WIDTH, RELEASE_Y, -1)
    rigid = floor+fixed
    for brace in braces:
        rigid += brace
    bottom = (rigid+position(mobile, WIDTH, RELEASE_Y, -1)).clean()
    return upper.clean(), bottom, rigid.clean(), fixed, moving, braces


def removal_positions(width=WIDTH):
    """Sample a hook-first path at the release edge, not a flex simulation."""
    # Swing the release side down before the fixed tongue leaves its shelf.
    # Preserve the edge drop rather than the coupon angle on a wider case.
    path = ((0, 0, 0), (3.2, .15, 0), (4, .35, 0), (4.5, .65, 0),
            (5, 1.05, 0), (5.7, 1.35, 0), (6, 1.55, 0), (6, 1.55, 6))
    for stroke in (0, .35, .7, 1.05, 1.4, 1.75, PUSH):
        yield Pos(), stroke
    for (a0, x0, z0), (a1, x1, z1) in zip(path, path[1:]):
        for i in range(1, 7):
            a, x, z = (lo+(hi-lo)*i/6 for lo,hi in ((a0,a1),(x0,x1),(z0,z1)))
            angle = degrees(asin(WIDTH/width*sin(radians(a))))
            yield Pos(X=x, Z=FLOOR-z)*Rot(Y=angle)*Pos(Z=-FLOOR), PUSH


def validate(upper, bottom, rigid, fixed, moving, braces):
    """Verify planar bearing, guide play and a nominal service route."""
    fixed_min = moving_min = float("inf")
    for x in (-GUIDE_GAP, 0, GUIDE_GAP):
        for y in (-GUIDE_GAP, 0, GUIDE_GAP):
            shift = Pos(x, y, 0)
            empty(upper, shift*bottom, "B3 does not seat at a guide limit")
            lowered = shift*Pos(Z=-.4)
            fixed_min = min(fixed_min, volume_intersection(upper, lowered*fixed))
            moving_min = min(moving_min, volume_intersection(upper, lowered*Pos(X=-RETRACTION_PROBE)*moving))
    if min(fixed_min, moving_min) <= 1e-6:
        raise ValueError("B3 releases at a guide limit or before the release stroke")
    for x0, sign, head in ((0, 1, Pos(X=-RETRACTION_PROBE)*moving), (WIDTH, -1, fixed)):
        peel = Pos(x0, 0, FLOOR)*Rot(Y=sign*.5)*Pos(-x0, 0, -FLOOR)
        for x in (-GUIDE_GAP, GUIDE_GAP):
            for y in (-GUIDE_GAP, GUIDE_GAP):
                if volume_intersection(upper, Pos(x, y, 0)*peel*head) <= 1e-6:
                    raise ValueError("B3 peels clear of a shoulder")
    if volume_intersection(rigid, Pos(X=-PUSH-.1)*moving) <= 1e-6:
        raise ValueError("B3 release pad lacks a rigid travel stop")
    # A heel can react into both rigid bridges even with no beam restoring force.
    for brace in braces:
        if volume_intersection(brace, Pos(Z=.5)*moving) <= 1e-6:
            raise ValueError("B3 release heel lacks a rigid bearing stop")
    poses = list(removal_positions())
    for i, (pose, stroke) in enumerate(poses):
        retracted = Pos(X=-stroke)*moving
        empty(retracted, rigid, f"B3 moving head hits the floor at sample {i}")
        empty(pose*rigid, upper, f"B3 fixed tongue or floor obstructed at sample {i}")
        empty(pose*retracted, upper, f"B3 moving head obstructed at sample {i}")
    return {
        "candidate_only": True,
        "print_dimensions_mm": [WIDTH, LENGTH, HEIGHT],
        "nominal_closed_shoulder_overlap_mm": SHOULDER_U-NOSE_U,
        "closed_xy_guide_play_each_direction_mm": GUIDE_GAP,
        "nominal_closed_vertical_shoulder_gap_mm": round(FACE_Z-SHELF_Z, 6),
        "nominal_release_stroke_mm": PUSH,
        "nominal_heel_vertical_gap_mm": round(BRIDGE_Z-HEEL_Z, 6),
        "min_shoulder_probe_mm3": {"fixed": round(fixed_min, 6), "release": round(moving_min, 6)},
        "shoulder_probe_down_mm": .4,
        "shoulder_probe_residual_retraction_mm": RETRACTION_PROBE,
        "assembly_removal_pose_count": len(poses),
        "geometry_only_not_a_force_or_fatigue_test": True,
        "physical_retention_verified": False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT/"generated/latch-coupon-b3")
    args = p.parse_args()
    parts = models()
    report = validate(*parts)
    upper, bottom = parts[:2]
    with fresh_output(args.output) as out:
        setup = settings(ROOT/"design")
        roof_down = Pos(0, LENGTH, HEIGHT)*Rot(X=180)*upper
        for name, shape in (("upper-roof-down", roof_down), ("bottom", bottom)):
            save(check_solid(shape, None, setup), out/f"c4-latch-coupon-b3-{name}")
        (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
