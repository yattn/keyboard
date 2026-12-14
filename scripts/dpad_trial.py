"""Unpowered REQ-038 coupon. No membrane or production PCB geometry."""
import argparse
import json
from math import cos, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Box, Compound, Face, Pos, Rot, Sphere, Wire, extrude

from scripts.cad_output import fresh_output
from scripts.enclosure import cylinder
from scripts.layout import ROOT, dpad_face_outline, number, read_yaml
from scripts.plate import check_solid, save, settings, volume_intersection


HEIGHT_LIFTS = (4, 8, 12)  # tenths of a millimetre


def yaw_stop(d, roof, x, y):
    post = d["post_width_mm"]
    p = d["arm_width_mm"]/2 + d["stop_gap_mm"] + post/2
    bottom = d["trial_membrane_height_mm"] + d["foot_height_mm"] + d["arm_thickness_mm"]/2
    return Pos(x*p, y*p, (bottom+roof)/2)*Box(post, post, roof-bottom)


def guides(d):
    gauge = d["gauge_diameter_mm"]/2 + d["guide_clearance_mm"]
    t = d["plate_thickness_mm"]
    for angle in range(0, 360, 90):
        yield Rot(Z=angle)*Pos(gauge+t/2, 0, t/2)*Box(t, 2*d["post_width_mm"], t)


def stand(d, lift=0):
    """Same roof registration, with an optional higher rubber seat for measurement."""
    gap, t = d["guide_clearance_mm"], d["plate_thickness_mm"]
    inside = d["fixture_width_mm"]+2*gap
    outside = inside+2*t
    base = Box(outside, outside, 2*t) - Pos(0, 0, t)*Box(inside, inside, 2*t)
    if lift:
        gauge = d["gauge_diameter_mm"]/2+gap
        radius = hypot(gauge+t, d["post_width_mm"])+gap
        if not (0 < lift < d["trial_membrane_height_mm"] and radius < inside/2):
            raise ValueError("D-pad test seat outside the fixture")
        base += cylinder(radius, 0, lift)
    for guide in guides(d):
        base += Pos(0, 0, lift)*guide
    return base


def frame(d, seat, t, bore, *, stops):
    width, post = d["fixture_width_mm"], d["post_width_mm"]
    roof = seat-t
    # Flat roof on the bed. Its four corners and the yaw stops grow vertically.
    upper = Pos(0, 0, roof+t/2)*Box(width, width, t) - cylinder(bore, roof-1, seat+1)
    for x in (-1, 1):
        for y in (-1, 1):
            p = (width-post)/2
            upper += Pos(x*p, y*p, roof/2)*Box(post, post, roof)
            if stops:
                upper += yaw_stop(d, roof, x, y)
    return upper


def add_face(d, cap, seat):
    disk = d["cap_diameter_mm"]/2
    peg, socket = d["peg_width_mm"], d["socket_width_mm"]
    # Keep the complete original disk. Only the additional layer has sockets.
    top = seat + d["cap_protrusion_mm"]
    depth, pin = d["face_socket_depth_mm"], d["face_pin_length_mm"]
    offset, face_t = d["face_pin_offset_mm"], d["face_thickness_mm"]
    face_outline = dpad_face_outline(d)
    if not (0 < pin < depth and socket/2 < offset
            and hypot(offset+socket/2, socket/2) < disk-d["face_edge_margin_mm"]
            and socket < d["face_arm_width_mm"]):
        raise ValueError("invalid D-pad face pin dimensions")
    layer = cylinder(disk, top, top+depth)
    face = extrude(Face(Wire.make_polygon([(x, y, top+depth) for x, y in face_outline],
                                          close=True)), amount=face_t, dir=(0, 0, 1))
    for x in (-offset, offset):
        layer -= Pos(x, 0, top+depth/2)*Box(socket, socket, depth+2)
        face += Pos(x, 0, top+depth-pin/2)*Box(peg, peg, pin)
    cap += layer
    if volume_intersection(cap, face) > 1e-6:
        raise ValueError("D-pad face pin interferes")
    return cap, face


def geometry(data, s):
    d = {k: number(v, k, True) for k, v in data.items()}
    t, width, post = d["plate_thickness_mm"], d["fixture_width_mm"], d["post_width_mm"]
    clearance = d["guide_clearance_mm"]
    gauge = d["gauge_diameter_mm"]/2 + clearance
    disk = d["cap_diameter_mm"]/2
    rise = d["cap_protrusion_mm"] - d["cap_thickness_mm"]
    bore, neck = d["opening_diameter_mm"]/2, d["neck_diameter_mm"]/2
    peg, socket = d["peg_width_mm"], d["socket_width_mm"]
    arm, thick, gap = d["arm_width_mm"]/2, d["arm_thickness_mm"], d["arm_clearance_mm"]
    stop = arm + d["stop_gap_mm"]
    contact, foot = d["contact_radius_mm"], d["foot_diameter_mm"]/2
    # Assembly datum: top of the stand is Z=0. No post goes through the rubber.
    feet_z = d["trial_membrane_height_mm"]
    lo = feet_z + d["foot_height_mm"]
    hi = lo + thick
    tip = lo + d["peg_recess_mm"]
    roof = hi + gap
    seat = roof + t
    pivot_z = seat + rise
    radius = hypot(bore, rise)
    if not (peg <= socket < arm*2 and socket/sqrt(2) < neck < bore-d["trial_offset_mm"]
            and 0 < rise and radius < disk < d["surface_envelope_mm"]/2 <= width/2
            and 0 < foot <= arm < contact and contact+arm < gauge
            and stop < contact < stop+post and stop+post < gauge
            and gauge+t < width/2 and tip < hi and t < feet_z
            and pivot_z-radius > hi
            and d["trial_tilt_deg"] <= 15 and d["trial_yaw_deg"] < 45):
        raise ValueError("invalid D-pad trial dimensions")

    upper = frame(d, seat, t, bore, stops=True)

    # Face down: the hemisphere shrinks towards the neck. Its equator
    # meets the disk; the opening rim touches the sphere in neutral.
    cap = cylinder(disk, pivot_z, seat+d["cap_protrusion_mm"])
    cap += Pos(0, 0, pivot_z)*Sphere(radius, arc_size2=0, align=None)
    cap += cylinder(neck, hi, pivot_z)
    cap += Pos(0, 0, (tip+hi)/2)*Box(peg, peg, hi-tip)

    cap, face = add_face(d, cap, seat)

    # The broad cross lies flat. Four pads grow on it, not below it.
    actuator = Pos(0, 0, (lo+hi)/2)*Box(2*contact, 2*arm, thick)
    actuator += Rot(Z=90)*actuator
    feet = ((contact, 0), (-contact, 0), (0, contact), (0, -contact))
    for x, y in feet:
        actuator += Pos(x, y, 0)*cylinder(arm, lo, hi)
        actuator += Pos(x, y, 0)*cylinder(foot, feet_z, lo)
    actuator -= Pos(0, 0, (lo+hi)/2)*Box(socket, socket, thick+2)
    parts = {"upper": upper, "base": stand(d), "cap": cap, "face": face, "actuator": actuator}
    for part in parts.values():
        check_solid(part, None, s)
    return parts, feet, feet_z, pivot_z


def models(d, s):
    parts, feet, feet_z, pivot_z = geometry(d, s)
    if (volume_intersection(parts["upper"], parts["base"]) > 1e-6
            or volume_intersection(parts["cap"], parts["actuator"]) > 1e-6):
        raise ValueError("D-pad trial fit interferes")
    report = check_motion(d, parts, feet, feet_z, pivot_z, (parts["upper"], parts["base"]))
    return parts, report


def check_motion(d, parts, feet, feet_z, pivot_z, obstacles, seat=Pos(), travel=None, capture=None):
    """Use the same pivot, eight directions and eccentricity samples in both assemblies."""
    moving = [parts["cap"], parts["face"]]
    if "actuator" in parts:
        moving.append(parts["actuator"])
    if "retainer" in parts:
        moving.append(parts["retainer"])
    rocker = Compound(children=moving)
    bore, offset = d["opening_diameter_mm"]/2, d["trial_offset_mm"]
    rise = d["cap_protrusion_mm"] - d["cap_thickness_mm"]
    # Off-centre, a rigid sphere climbs onto the nearest point of the rim.
    lift = sqrt(rise**2 + offset*(2*bore-offset))-rise

    capture_blocks = []

    def sample(angle, azimuth, shift=None, yaw=0):
        dx, dy, dz = (0, 0, 0) if shift is None else (
            offset*cos(radians(shift)), offset*sin(radians(shift)), lift)
        pose = (Pos(dx, dy, pivot_z+dz)*Rot(Z=azimuth)*Rot(Y=angle)
                *Rot(Z=yaw-azimuth)*Pos(0, 0, -pivot_z))
        tilted = seat*pose*rocker
        if travel is not None and abs(tilted.volume-volume_intersection(tilted, travel)) > 1e-5:
            raise ValueError("D-pad motion leaves the checked window")
        conflict = max(volume_intersection(tilted, obstacle) for obstacle in obstacles)
        if conflict > 1e-6:
            raise ValueError(f"D-pad collision at {angle}°, {azimuth}°, offset {shift}°, yaw {yaw}°")
        if capture is not None:
            head, roof, withdrawal = capture
            blocked = volume_intersection(Pos(0, 0, withdrawal)*seat*pose*head, roof)
            if blocked <= 1e-6:
                raise ValueError("D-pad retainer does not block upward withdrawal")
            capture_blocks.append(blocked)
        points = [(pose*Pos(x, y, feet_z)).position for x, y in feet]
        shift_xy = max(hypot(p.X-x, p.Y-y) for p, (x, y) in zip(points, feet))
        return {"tilt_deg": angle, "azimuth_deg": azimuth,
                "foot_center_drop_mm": [feet_z-p.Z for p in points],
                "max_foot_center_shift_mm": shift_xy, "max_intersection_mm3": conflict}

    directions = range(0, 360, 45)
    tilt, yaw = d["trial_tilt_deg"], d["trial_yaw_deg"]
    samples = [sample(tilt*i/7, az) for i in range(8) for az in directions]
    edge = [sample(tilt, az, shift, spin) for az in directions
            for shift in directions for spin in (-yaw, yaw)]
    # Compare pad centres at maximum tilt only. This is not contact closure.
    selected, idle = [], []
    for pose in samples[-len(directions):]+edge:
        a = radians(pose["azimuth_deg"])
        for (x, y), drop in zip(feet, pose["foot_center_drop_mm"]):
            (selected if x*cos(a)+y*sin(a) > 1e-6 else idle).append(drop)
    if min(selected) <= 0 or max(idle) >= 0:
        raise ValueError("D-pad foot centres do not separate at the trial tilt")
    return {"rigid_sampled_poses": samples, "offset_yaw_poses": len(edge),
            "min_disk_clearance_mm": rise-d["cap_diameter_mm"]/2*sin(radians(tilt)),
            "min_selected_drop_mm": min(selected), "max_idle_drop_mm": max(idle),
            "max_foot_center_shift_mm": max(p["max_foot_center_shift_mm"] for p in samples+edge),
            "membrane_verified": False, "electrical_verified": False,
            "print_verified": False,
            **({"min_capture_intersection_mm3": min(capture_blocks)} if capture_blocks else {})}


def print_pose(name, part):
    if name != "base":
        part = Rot(X=180)*part
    return Pos(0, 0, -part.bounding_box().min.Z)*part


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path)
    p.add_argument("--height-test", action="store_true", help="export just the three unpowered rubber height test stands")
    args = p.parse_args()
    d, s = read_yaml(args.design/"dpad-test.yaml"), settings(args.design)
    target = args.output or ROOT/"generated/cad"/("dpad-height-test" if args.height_test else "dpad-trial")
    if args.height_test:
        parts, feet, feet_z, pivot = geometry(d, s)
        stands = {n: check_solid(stand(d, n/10), None, s) for n in HEIGHT_LIFTS}
        # The tallest stand contains both shorter ones, including their guides.
        largest = stands[max(HEIGHT_LIFTS)]
        if any(abs(part.volume-volume_intersection(part, largest)) > 1e-5 for part in stands.values()):
            raise ValueError("D-pad height stands are not nested")
        if volume_intersection(parts["upper"], largest) > 1e-6:
            raise ValueError("D-pad height stand meets the roof")
        check_motion(d, parts, feet, feet_z, pivot, (parts["upper"], largest))
        with fresh_output(target) as output:
            for n, part in stands.items():
                save(print_pose("base", part), output/f"dpad-base-plus-{n//10}p{n%10}mm")
        return
    parts, report = models(d, s)
    with fresh_output(target) as output:
        for name, part in parts.items():
            save(print_pose(name, part), output/f"dpad-{name}")
        (output/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
