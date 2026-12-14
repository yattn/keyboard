"""Common-plane rocker geometry, motion checks and unpowered fixture."""
import argparse
import json
from math import acos, atan2, cos, degrees, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Box, Compound, Face, Pos, Rot, Sphere, Wire, extrude

from scripts.cad_output import fresh_output
from scripts.candidate import default_shape
from scripts.enclosure import cylinder
from scripts.layout import ROOT, dpad_face_outline, number, read_yaml
from scripts.plate import check_solid, empty, save, settings, volume_intersection


def guides(d):
    gauge = d["gauge_diameter_mm"]/2 + d["guide_clearance_mm"]
    t = d["plate_thickness_mm"]
    for angle in range(0, 360, 90):
        yield Rot(Z=angle)*Pos(gauge+t/2, 0, t/2)*Box(t, 2*d["post_width_mm"], t)


def stand(d):
    """Flat contact surface with four rubber guides."""
    gap, t = d["guide_clearance_mm"], d["plate_thickness_mm"]
    inside = d["fixture_width_mm"]+2*gap
    outside = inside+2*t
    base = Box(outside, outside, 2*t) - Pos(0, 0, t)*Box(inside, inside, 2*t)
    for guide in guides(d):
        base += guide
    return base


def frame(d, seat, t, bore):
    width, post = d["fixture_width_mm"], d["post_width_mm"]
    roof = seat-t
    # Flat roof on the bed. The four corners grow vertically.
    upper = Pos(0, 0, roof+t/2)*Box(width, width, t) - cylinder(bore, roof-1, seat+1)
    for x in (-1, 1):
        for y in (-1, 1):
            p = (width-post)/2
            upper += Pos(x*p, y*p, roof/2)*Box(post, post, roof)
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


def check_motion(d, parts, feet, feet_z, pivot_z, obstacles, seat=Pos(), travel=None, capture=None):
    """Use the same pivot, eight directions and eccentricity samples in both assemblies."""
    moving = [parts["cap"], parts["face"]]
    if "retainer" in parts:
        moving.append(parts["retainer"])
    rocker = Compound(children=moving)
    bore, offset = d["common_bearing_diameter_mm"]/2, d["trial_offset_mm"]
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
    # At full tilt the flat tip's uphill edge descends less than its centre.
    tip = d["common_tip_flat_mm"]/2
    angle = radians(tilt)
    min_selected_edge = min(selected) - tip*sin(angle)
    # Upper bound for a side foot during a cardinal press. Eccentricity
    # only adds lift, so ignore it for the maximum possible edge drop.
    side = d["contact_radius_mm"]*sin(radians(yaw)) + tip
    lever = pivot_z-feet_z
    adjacent_angle = min(atan2(side, lever), angle)
    adjacent_drop = side*sin(adjacent_angle)-lever*(1-cos(adjacent_angle))
    return {"rigid_sampled_poses": samples, "offset_yaw_poses": len(edge),
            "min_disk_clearance_mm": rise-d["cap_diameter_mm"]/2*sin(radians(tilt)),
            "min_selected_drop_mm": min(selected), "max_idle_drop_mm": max(idle),
            "min_selected_edge_drop_mm": min_selected_edge, "max_adjacent_edge_drop_mm": adjacent_drop,
            "max_foot_center_shift_mm": max(p["max_foot_center_shift_mm"] for p in samples+edge),
            "membrane_verified": False, "electrical_verified": False,
            "print_verified": False,
            **({"min_capture_intersection_mm3": min(capture_blocks)} if capture_blocks else {})}


def print_pose(name, part):
    if name != "base":
        part = Rot(X=180)*part
    return Pos(0, 0, -part.bounding_box().min.Z)*part


def geometry(d, s, deck, lift):
    """Z=0 is the flat contact surface, not the bottom of the keyboard."""
    bore, opening = d["common_bearing_diameter_mm"]/2, d["common_foot_opening_mm"]/2
    rise = d["cap_protrusion_mm"]-d["cap_thickness_mm"]
    disk, pivot = d["cap_diameter_mm"]/2, deck+rise
    radius = hypot(bore, rise)
    contact, foot = d["contact_radius_mm"], d["foot_diameter_mm"]/2
    tip = d["trial_membrane_height_mm"]-lift
    flat = d["common_tip_flat_mm"]/2
    a = radians(d["trial_tilt_deg"])
    near = bore-d["trial_offset_mm"]
    # Keep the bearing contact and the toe contact on their intended surfaces:
    # the spherical band at the rim, the small flat landing on the rubber.
    if not (foot*sin(a) < flat < foot and 0 < near < radius
            and flat < near*cos(a)-sqrt(radius**2-near**2)*sin(a)):
        raise ValueError("invalid D-pad flat or bearing contact")
    center = tip+sqrt(foot**2-flat**2)
    if not (0 <= lift and 0 < tip < pivot-radius and center < pivot
            and d["plate_thickness_mm"] < deck-s.thickness
            and 0 < rise and foot < opening
            and contact-opening-bore >= s.web and sqrt(2)*contact-2*opening >= s.web
            and radius+foot < contact and contact+opening < disk < d["surface_envelope_mm"]/2
            and d["trial_tilt_deg"] <= 15 and d["trial_yaw_deg"] < 45):
        raise ValueError("invalid common-plane D-pad dimensions")

    # No neck, underside cross or PCB window. The foot apertures limit yaw.
    upper = frame(d, deck, s.thickness, bore)

    def rounded(r, z):
        return Pos(0, 0, z)*Sphere(r, arc_size1=-degrees(acos(flat/r)), arc_size2=0, align=None)

    cap = cylinder(disk, pivot, deck+d["cap_protrusion_mm"])
    cap += rounded(radius, pivot)
    feet = ((contact, 0), (-contact, 0), (0, contact), (0, -contact))
    # Place the circular seam off the coordinate axes. Otherwise the STL
    # exporter can round the same zero vertex differently on adjacent faces.
    toe = Rot(Z=45)*(cylinder(foot, center, pivot) + rounded(foot, center))
    for x, y in feet:
        upper -= Pos(x, y)*cylinder(opening, deck-s.thickness-1, deck+1)
        cap += Pos(x, y)*toe
    cap, face = add_face(d, cap, deck)
    base = stand(d)
    empty(upper, base, "common-plane frame meets stand")
    parts = {"upper": upper, "base": base, "cap": cap, "face": face}
    for part in parts.values():
        check_solid(part, None, s)
    return parts, feet, tip, pivot


def models(design):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"dpad-test.yaml").items()}
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    deck = number(e["pcb_top_below_plate_mm"], "pcb_top_below_plate_mm", True)
    s = settings(design)
    lift = d["common_foot_extension_mm"]
    parts, feet, tip, pivot = geometry(d, s, deck, lift)
    motion = check_motion(d, parts, feet, tip, pivot, (parts["upper"], parts["base"]))
    board_z = default_shape(design)["dimensions"]["height"]-deck
    return parts, {**motion, "contact_plane_z_mm": board_z,
                   "reference_lift_mm": lift, "neutral_height_plus_gap_mm": tip,
                   "clear_height_outside_apertures_mm": deck-s.thickness,
                   "retention_verified": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    parts, report = models(args.design)
    label = f'{report["reference_lift_mm"]:.1f}'.replace(".", "p")
    target = args.output or ROOT/f"generated/cad/dpad-common-{label}"
    with fresh_output(target) as out:
        for name, part in parts.items():
            stem = {"upper": "dpad-common-upper", "cap": f"dpad-common-cap-lift-{label}mm"}.get(name, f"dpad-{name}")
            save(print_pose(name, part), out/stem)
        (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
