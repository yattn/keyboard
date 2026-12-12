"""Unpowered REQ-038 rocker trial. No membrane or production PCB geometry."""
import argparse
import json
from math import cos, radians, sin
from pathlib import Path

from build123d import Box, Pos, Rot, Sphere

from scripts.cad_output import fresh_output
from scripts.c4_integration import volume_intersection
from scripts.enclosure import cylinder
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, save, settings


def ring(outer, inner, lo, hi):
    return cylinder(outer, lo, hi) - cylinder(inner, lo-1, hi+1)


def models(data, s):
    d = {k: number(v, k, True) for k, v in data.items()}
    floor = d["base_height_mm"]
    outer = d["housing_diameter_mm"]/2
    inner = outer-d["housing_wall_mm"]
    opening = d["opening_diameter_mm"]/2
    cap = d["cap_diameter_mm"]/2
    flange = d["flange_diameter_mm"]/2
    flange_lo, flange_hi = d["flange_bottom_z_mm"], d["flange_top_z_mm"]
    roof = d["housing_roof_z_mm"]
    top = d["cap_top_z_mm"]
    guide = inner-d["base_guide_clearance_mm"]
    guide_inner = guide-d["base_guide_wall_mm"]
    pivot = d["pivot_radius_mm"]
    pivot_z = floor+pivot
    contact = d["contact_radius_mm"]
    actuator = d["actuator_diameter_mm"]/2
    feet_z = d["actuator_bottom_z_mm"]
    cross_half = d["cap_cross_width_mm"]/2
    relief = d["cap_cross_relief_mm"]
    # Positive joint overlap is a boolean construction allowance, not a fit gap.
    overlap = .2
    if not (0 < cross_half < cap < opening < flange < inner < outer
            and 0 < guide_inner < guide < inner
            and 0 < pivot < contact-actuator and contact+actuator < flange
            and floor < feet_z < flange_lo < flange_hi < roof
            and roof+d["housing_roof_thickness_mm"] < top
            and pivot_z < flange_lo and 0 < relief < top-flange_hi
            and 0 < d["trial_tilt_deg"] <= 15):
        raise ValueError("invalid D-pad trial dimensions")
    base = cylinder(outer, 0, floor) + ring(
        guide, guide_inner, floor-overlap, floor+d["base_guide_height_mm"])
    upper = ring(outer, inner, floor, roof+overlap) + ring(
        outer, opening, roof, roof+d["housing_roof_thickness_mm"])
    rocker = cylinder(flange, flange_lo, flange_hi) + cylinder(
        cap, flange_hi-overlap, top)
    # Four shallow quadrants leave a continuous raised cross on the round cap.
    width = cap-cross_half+overlap
    for x in (-1, 1):
        for y in (-1, 1):
            rocker -= Pos(x*(cross_half+width/2), y*(cross_half+width/2),
                          top-relief/2+.5)*Box(width, width, relief+1)
    rocker += cylinder(pivot, pivot_z-overlap, flange_lo+overlap)
    rocker += Pos(0, 0, pivot_z)*Rot(X=90)*Sphere(pivot)
    feet = ((contact, 0), (-contact, 0), (0, contact), (0, -contact))
    for x,y in feet:
        rocker += Pos(x,y,0)*cylinder(actuator, feet_z, flange_lo+overlap)
    parts = {name: check_solid(shape, None, s) for name, shape in
             (("upper", upper), ("base", base), ("rocker", rocker))}
    if volume_intersection(upper, base) > 1e-6:
        raise ValueError("trial fixture seat interferes")
    # Eight directions, at intermediate angular positions as well as maximum.
    # Rigid sampled poses: not a membrane model or continuous-motion proof.
    samples = []
    for i in range(8):
        angle = d["trial_tilt_deg"]*i/7
        for azimuth in range(0, 360, 45):
            pose = (Pos(0,0,pivot_z)*Rot(Z=azimuth)*Rot(Y=angle)
                    *Rot(Z=-azimuth)*Pos(0,0,-pivot_z))
            tilted = pose*rocker
            intersections = [volume_intersection(tilted, part) for part in (upper,base)]
            if max(intersections) > 1e-6:
                raise ValueError(f"D-pad collision at {angle}°, {azimuth}°")
            a, b = radians(angle), radians(azimuth)
            drops = [feet_z-pivot_z-(feet_z-pivot_z)*cos(a)
                     + (x*cos(b)+y*sin(b))*sin(a) for x,y in feet]
            samples.append({"tilt_deg": angle, "azimuth_deg": azimuth,
                            "foot_center_drop_mm": drops,
                            "max_intersection_mm3": max(intersections)})
    return parts, {"rigid_sampled_poses": samples, "membrane_verified": False,
                   "electrical_verified": False, "print_verified": False}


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
