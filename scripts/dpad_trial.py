"""Unpowered REQ-038 rocker trial. No membrane or production PCB geometry."""
import argparse
import json
from math import acos, atan2, cos, degrees, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Box, Face, Pos, Rot, Sphere, Wire, extrude

from scripts.cad_output import fresh_output
from scripts.enclosure import cylinder, dpad_cap, volume_intersection
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, save, settings


def ring(outer, inner, lo, hi):
    return cylinder(outer, lo, hi) - cylinder(inner, lo-1, hi+1)


def guides(d, lo):
    # Integral socket + two stops. No separate retaining hardware.
    depth = d["pivot_seat_depth_mm"]
    radius = sqrt(depth*(2*d["pivot_radius_mm"]-depth))+d["pivot_radial_gap_mm"]
    outer = radius+d["base_guide_wall_mm"]
    # Put the peak of each stop in the pivot plane. A tall straight
    # post catches the slot when a yawed rocker tips towards it.
    z = d["flange_bottom_z_mm"]
    seat = z-d["pivot_radius_mm"]
    yield cylinder(outer, lo, seat+depth)-cylinder(radius, seat, z+1)
    w, head = d["index_post_width_mm"], d["index_head_width_mm"]
    post = Pos(0,0,(lo+z)/2)*Box(w,head,z-lo)
    post += Pos(0,0,z)*Rot(Y=45)*Box(head/sqrt(2),head,head/sqrt(2))
    for sign in (-1, 1):
        yield Pos(sign*d["index_post_center_mm"],0,0)*post


def stop_yaw(d, dx, dy):
    # Each outer ridge corner first reaches a tapered slot flank when
    # its projection on that flank's normal equals the tip projection.
    half = d["index_head_width_mm"]/2
    angle = atan2(1,d["index_slot_slope"])
    limit = d["index_slot_tip_mm"]*cos(angle)
    def contact(sign):
        x = d["index_post_center_mm"]+half-sign*dx
        y = -half-sign*dy
        return angle+atan2(y,x)-acos(limit/hypot(x,y))
    return degrees(min(contact(-1), contact(1)))


def geometry(data, s):
    d = {k: number(v, k, True) for k, v in data.items()}
    floor = d["base_height_mm"]
    outer = d["housing_diameter_mm"]/2
    inner = outer-d["housing_wall_mm"]
    opening = d["opening_diameter_mm"]/2
    cap = d["cap_diameter_mm"]/2
    flange = d["flange_diameter_mm"]/2
    flange_lo, flange_hi = d["flange_bottom_z_mm"], d["flange_top_z_mm"]
    roof = d["housing_roof_z_mm"]
    shoulder = d["cap_bottom_z_mm"]
    top = d["cap_top_z_mm"]
    neck = d["neck_diameter_mm"]/2
    index = d["index_post_center_mm"]
    head = d["index_head_width_mm"]
    tip = d["index_slot_tip_mm"]
    slot = d["index_slot_inner_mm"]
    guide = inner-d["base_guide_clearance_mm"]
    guide_inner = guide-d["base_guide_wall_mm"]
    pivot = d["pivot_radius_mm"]
    pivot_z = flange_lo
    contact = d["contact_radius_mm"]
    actuator = d["actuator_diameter_mm"]/2
    feet_z = d["actuator_bottom_z_mm"]
    cross_half = d["cap_cross_width_mm"]/2
    relief = d["cap_cross_relief_mm"]
    # Positive joint overlap is a boolean construction allowance, not a fit gap.
    overlap = .2
    if not (0 < cross_half < neck < cap < opening < flange < inner < outer
            and neck < slot < index-head/2 < index+head/2 < guide_inner
            and d["index_post_width_mm"] < head and flange < tip
            and (tip-index-head/2)*d["index_slot_slope"] > head/2
            and 0 < d["pivot_seat_depth_mm"] < pivot
            and 0 < guide_inner < guide < inner
            and 0 < pivot < contact-actuator and contact+actuator < flange
            and floor < feet_z < flange_lo < flange_hi < roof
            and roof+d["housing_roof_thickness_mm"] < shoulder < top-relief
            and floor+pivot < flange_lo and 0 < relief < top-flange_hi
            and 0 < d["trial_tilt_deg"] <= 15):
        raise ValueError("invalid D-pad trial dimensions")
    # Keep the exposed disk above the lip through the full tilt. It still
    # passes straight through the opening from below in its neutral position.
    a = radians(d["trial_tilt_deg"])
    if max(cap+(top-pivot_z)*sin(a), flange+(flange_hi-pivot_z)*sin(a)) + d["pivot_radial_gap_mm"] >= inner:
        raise ValueError("D-pad exceeds the reserved bore")
    if pivot_z+(shoulder-pivot_z)*cos(a)-cap*sin(a) <= roof+d["housing_roof_thickness_mm"]:
        raise ValueError("D-pad shoulder catches the rim")
    rocker = cylinder(flange, flange_lo, flange_hi)
    span = (tip-slot)*d["index_slot_slope"]
    for sign in (-1, 1):
        cut = Face(Wire.make_polygon([(sign*slot,-span,flange_lo-1),
                                     (sign*tip,0,flange_lo-1),
                                     (sign*slot,span,flange_lo-1)], close=True))
        rocker -= extrude(cut, amount=flange_hi-flange_lo+2, dir=(0,0,1))
    rocker += cylinder(neck, flange_hi-overlap, shoulder+overlap)
    rocker += dpad_cap(cap, cross_half, relief, shoulder, top)
    rocker += cylinder(pivot, pivot_z-overlap, flange_lo+overlap)
    rocker += Pos(0, 0, pivot_z)*Rot(X=90)*Sphere(pivot)
    feet = ((contact, 0), (-contact, 0), (0, contact), (0, -contact))
    for x,y in feet:
        rocker += Pos(x,y,0)*cylinder(actuator, feet_z, flange_lo+overlap)
    return check_solid(rocker, None, s), feet


def models(d, s):
    rocker, feet = geometry(d, s)
    floor = d["base_height_mm"]
    pivot_z = d["flange_bottom_z_mm"]
    outer = d["housing_diameter_mm"]/2
    inner = outer-d["housing_wall_mm"]
    guide = inner-d["base_guide_clearance_mm"]
    roof = d["housing_roof_z_mm"]
    feet_z = d["actuator_bottom_z_mm"]
    base = cylinder(outer, 0, floor) + ring(
        guide, guide-d["base_guide_wall_mm"], floor-.2, floor+d["base_guide_height_mm"])
    for feature in guides(d, floor-.2):
        base += feature
    upper = ring(outer, inner, floor, roof+.2) + ring(
        outer, d["opening_diameter_mm"]/2, roof, roof+d["housing_roof_thickness_mm"])
    parts = {name: check_solid(shape, None, s) for name, shape in
             (("upper", upper), ("base", base), ("rocker", rocker))}
    if volume_intersection(upper, base) > 1e-6:
        raise ValueError("trial fixture seat interferes")
    # Eight directions, at intermediate angular positions as well as maximum.
    # Rigid sampled poses: not a membrane model or continuous-motion proof.
    def sample(angle, azimuth, dx=0, dy=0, yaw=0):
        pose = (Pos(dx,dy,pivot_z)*Rot(Z=azimuth)*Rot(Y=angle)
                *Rot(Z=yaw-azimuth)*Pos(0,0,-pivot_z))
        tilted = pose*rocker
        conflict = max(volume_intersection(tilted, part) for part in (upper,base))
        if conflict > 1e-6:
            raise ValueError(f"D-pad collision at {angle}°, {azimuth}°, XY {dx},{dy}, yaw {yaw}°")
        a, b = radians(angle), radians(azimuth-yaw)
        drops = [(feet_z-pivot_z)*(1-cos(a)) + (x*cos(b)+y*sin(b))*sin(a) for x,y in feet]
        return {"tilt_deg": angle, "azimuth_deg": azimuth, "foot_center_drop_mm": drops,
                "max_intersection_mm3": conflict}

    tilt, gap = d["trial_tilt_deg"], d["pivot_radial_gap_mm"]
    directions = range(0, 360, 45)
    samples = [sample(tilt*i/7, az) for i in range(8) for az in directions]
    # Test both real neutral yaw stops, not an arbitrary small rotation.
    selected, idle, trials = float("inf"), -float("inf"), 0
    offsets = [(0,0)]+[(gap*cos(radians(a)), gap*sin(radians(a))) for a in directions]
    for dx, dy in offsets:
        for spin in (-stop_yaw(d, dx, -dy), stop_yaw(d, dx, dy)):
            sample(0, 0, dx, dy, spin)
            for az in directions:
                drops = sample(tilt, az, dx, dy, spin)["foot_center_drop_mm"]
                trials += 1
                for (x,y), drop in zip(feet, drops):
                    if x*cos(radians(az))+y*sin(radians(az)) > 1e-6:
                        selected = min(selected, drop)
                    else:
                        idle = max(idle, drop)
    if selected <= idle:
        raise ValueError("D-pad foot motions do not separate at the yaw stop")
    return parts, {"rigid_sampled_poses": samples, "radial_yaw_edge_poses": trials,
                   "min_selected_drop_mm": selected, "max_unselected_drop_mm": idle,
                   "membrane_verified": False, "electrical_verified": False, "print_verified": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/dpad-trial")
    args = p.parse_args()
    parts, report = models(read_yaml(args.design/"dpad-test.yaml"), settings(args.design))
    with fresh_output(args.output) as output:
        for name, part in parts.items():
            # save() emits matching STL and STEP in their proposed print pose.
            if name != "base":
                part = Rot(X=180)*part
            part = Pos(0,0,-part.bounding_box().min.Z)*part
            save(part, output/f"dpad-{name}")
        (output/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
