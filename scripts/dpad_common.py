"""Unpowered #110 coupon: a shallow rocker over the unbroken MX contact plane."""
import argparse
import json
from math import acos, atan2, cos, degrees, hypot, radians, sin, sqrt
from pathlib import Path

from build123d import Pos, Rot, Sphere

from scripts import dpad_trial as trial
from scripts.cad_output import fresh_output
from scripts.candidate import default_shape
from scripts.enclosure import cylinder
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, empty, save, settings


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
    upper = trial.frame(d, deck, s.thickness, bore, stops=False)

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
    cap, face = trial.add_face(d, cap, deck)
    base = trial.stand(d)
    empty(upper, base, "common-plane frame meets stand")
    parts = {"upper": upper, "base": base, "cap": cap, "face": face}
    for part in parts.values():
        check_solid(part, None, s)
    return parts, feet, tip, pivot


def models(design, lift=None):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"dpad-test.yaml").items()}
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    deck = number(e["pcb_top_below_plate_mm"], "pcb_top_below_plate_mm", True)
    s = settings(design)
    lift = d["common_foot_extension_mm"] if lift is None else lift
    parts, feet, tip, pivot = geometry(d, s, deck, lift)
    motion = trial.check_motion({**d, "opening_diameter_mm": d["common_bearing_diameter_mm"]},
                                 parts, feet, tip, pivot, (parts["upper"], parts["base"]))
    # Also bound adjacent depression at zero eccentricity, where the pivot
    # does not climb the rim. Worst yaw shifts a side foot towards the press.
    side = d["contact_radius_mm"]*sin(radians(d["trial_yaw_deg"])) + d["common_tip_flat_mm"]/2
    lever = pivot-tip
    angle = min(atan2(side, lever), radians(d["trial_tilt_deg"]))
    board_z = default_shape(design)["dimensions"]["height"]-deck
    return parts, {**motion, "contact_plane_z_mm": board_z,
                   "reference_lift_mm": lift, "neutral_height_plus_gap_mm": tip,
                   "clear_height_outside_apertures_mm": deck-s.thickness,
                   "max_adjacent_edge_drop_mm": side*sin(angle)-lever*(1-cos(angle)),
                   "retention_verified": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path)
    p.add_argument("--lift", type=float,
                   help="optional comparison extension in mm; defaults to the adopted design value")
    args = p.parse_args()
    parts, report = models(args.design, args.lift)
    label = f'{report["reference_lift_mm"]:.1f}'.replace(".", "p")
    target = args.output or ROOT/f"generated/cad/dpad-common-{label}"
    with fresh_output(target) as out:
        for name, part in parts.items():
            stem = {"upper": "dpad-common-upper", "cap": f"dpad-common-cap-lift-{label}mm"}.get(name, f"dpad-{name}")
            save(trial.print_pose(name, part), out/stem)
        (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
