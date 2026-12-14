"""Unpowered captive-pivot candidate. Actual rubber centre clearance is unknown."""
import argparse
import json
from math import atan2, cos, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Pos

from scripts import dpad_common, dpad_trial as trial
from scripts.cad_output import fresh_output
from scripts.enclosure import cylinder
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, empty, save, settings


def models(design):
    d = read_yaml(design/"dpad-test.yaml")
    s = settings(design)
    deck = read_yaml(design/"electronics.yaml")["c4_placement"]["pcb_top_below_plate_mm"]
    parts, feet, tip, pivot = dpad_common.geometry(d, s, deck, d["common_foot_extension_mm"])
    bore = d["common_bearing_diameter_mm"]/2
    rise = d["cap_protrusion_mm"]-d["cap_thickness_mm"]
    stem = d["retention_stem_diameter_mm"]/2
    radius = d["retention_head_diameter_mm"]/2
    roof = d["trial_membrane_height_mm"]
    hi = roof-d["retention_head_gap_mm"]
    lo = hi-d["retention_head_thickness_mm"]
    socket_top = deck+d["cap_protrusion_mm"]-s.web
    stem_top = socket_top-d["retention_socket_end_gap_mm"]
    a = radians(d["trial_tilt_deg"])
    near = bore-d["trial_offset_mm"]
    # Preserve the sphere/rim contact even at the worst sampled eccentricity.
    contact_radius = near*cos(a)-sqrt(hypot(bore,rise)**2-near**2)*sin(a)
    if not (0 < lo < hi < roof < deck and deck-roof >= s.web-1e-7
            and 0 < stem < contact_radius and bore < radius
            and pivot < stem_top < socket_top):
        raise ValueError("invalid captive-pivot candidate")

    # Reproduce the integrated roof relief, not the older flat coupon.
    parts["upper"] -= cylinder(d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]/2, 0, roof)
    parts["cap"] -= cylinder(stem, lo, socket_top)
    head = cylinder(radius, lo, hi)
    # The round 2.4 mm press-fit has not been validated on a printer.
    parts["retainer"] = head+cylinder(stem, hi-.05, stem_top)
    for part in parts.values():
        check_solid(part, None, s)
    empty(parts["cap"], parts["retainer"], "retainer overlaps cap socket")
    empty(parts["face"], parts["retainer"], "retainer overlaps face")
    # Assembly from below: shaft passes the bearing aperture before the head
    # reaches it. The PCB and unmodified rubber are installed afterwards.
    # The 1 mm upward probe must hit the roof for every motion sample.
    report = trial.check_motion({**d, "opening_diameter_mm": d["common_bearing_diameter_mm"]},
                                parts, feet, tip, pivot, (parts["upper"], parts["base"]),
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
                    else trial.print_pose(name, part))
            save(pose, out/f"dpad-{name}")
        (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
