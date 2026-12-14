"""Unpowered captive-pivot candidate. Actual rubber centre clearance is unknown."""
import argparse
import json
from math import atan2, cos, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Pos

from scripts import dpad_common
from scripts.cad_output import fresh_output
from scripts.enclosure import cone, cylinder
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, empty, save, settings


def models(design):
    d = read_yaml(design/"dpad-test.yaml")
    s = settings(design)
    deck = read_yaml(design/"electronics.yaml")["c4_placement"]["pcb_top_below_plate_mm"]
    parts, feet, tip, pivot = dpad_common.geometry(d, s, deck, d["common_foot_extension_mm"])
    bore = d["common_bearing_diameter_mm"]/2
    rise = d["cap_protrusion_mm"]-d["cap_thickness_mm"]
    # Trial only: for this flat mouth, the 0.2 mm Classic slices of the
    # 2.4/2.0 mm sockets omitted a layer on at least the 0.6 mm nozzle.
    stem = d["retention_stem_diameter_mm"]/2
    mouth_web = d["retention_mouth_web_mm"]
    shoulder = d["retention_shoulder_diameter_mm"]/2
    radius = d["retention_head_diameter_mm"]/2
    roof = d["trial_membrane_height_mm"]
    hi = roof-d["retention_head_gap_mm"]
    lo = hi-d["retention_head_thickness_mm"]
    # Seat the shaft tip on the blind end, not at an arbitrary press depth.
    stop = deck+d["cap_protrusion_mm"]-s.web
    a = radians(d["trial_tilt_deg"])
    near = bore-d["trial_offset_mm"]
    # Preserve the sphere/rim contact even at the worst sampled eccentricity.
    contact_radius = near*cos(a)-sqrt(hypot(bore,rise)**2-near**2)*sin(a)
    mouth = stem+mouth_web
    bearing_cut_z = pivot-sqrt(hypot(bore,rise)**2-mouth**2)
    if not (0 < lo < hi < roof < deck and deck-roof >= s.web-1e-7
            and 0 < stem < mouth < contact_radius and bore < radius
            and stem < shoulder < bore and hi+shoulder-stem < bearing_cut_z
            and hi-lo >= s.web-1e-7 and pivot < stop):
        raise ValueError("invalid captive-pivot candidate")

    # Reproduce the integrated roof relief, not the older flat coupon.
    parts["upper"] -= cylinder(d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]/2, 0, roof)
    # Below the sampled spherical bearing band, replace the vanishing ring
    # with a flat annular face. Do not trim the four foot tips.
    parts["cap"] -= cylinder(bore, 0, bearing_cut_z)
    parts["cap"] -= cylinder(stem, lo, stop)
    head = cylinder(radius, lo, hi)
    # A short 45-degree root thickening, inside the bearing hole. The full
    # shaft/seat interface is still nominal, not a measured press fit.
    parts["retainer"] = (head+cylinder(stem, hi-.05, stop) +
                         cone(shoulder+.05, stem, hi-.05, hi+shoulder-stem))
    for part in parts.values():
        check_solid(part, None, s)
    empty(parts["cap"], parts["retainer"], "retainer overlaps cap socket")
    empty(parts["face"], parts["retainer"], "retainer overlaps face")
    # Assembly from below: shaft passes the bearing aperture before the head
    # reaches it. The PCB and unmodified rubber are installed afterwards.
    # The 1 mm upward probe must hit the roof for every motion sample.
    report = dpad_common.check_motion(d, parts, feet, tip, pivot, (parts["upper"], parts["base"]),
                                      capture=(head, parts["upper"], s.web))
    lever = pivot-lo
    extremum = min(a, atan2(radius, lever))
    minimum_z = lo+lever*(1-cos(extremum))-radius*sin(extremum)
    radial_bound = radius+lever*sin(a)+d["trial_offset_mm"]
    report.update({
        "candidate_only": True,
        "contact_plane_z_mm": 0,
        "head_min_z_mm": minimum_z,
        "head_swept_radius_bound_mm": radial_bound,
        "bearing_contact_radius_lower_bound_mm": contact_radius,
        "socket_mouth_z_mm": bearing_cut_z,
        "socket_depth_mm": stop-bearing_cut_z,
        "sample_yaw_deg": d["trial_yaw_deg"],
        "full_yaw_range_verified": False,
        "socket_mouth_web_mm": mouth_web,
        "shaft_diameter_mm": 2*stem,
        "upward_probe_mm": s.web,
        "rubber_centre_clearance_verified": False,
        "retention_force_verified": False,
        "assembly_and_release_verified": False,
        "retention_verified": False,
    })
    return parts, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/dpad-retention")
    args = p.parse_args()
    parts, report = models(args.design)
    with fresh_output(args.output) as out:
        for name, part in parts.items():
            pose = (Pos(0,0,-part.bounding_box().min.Z)*part if name=="retainer"
                    else dpad_common.print_pose(name, part))
            save(pose, out/f"dpad-{name}")
        (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
