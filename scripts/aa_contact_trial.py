"""Separate, unpowered AA end-wall gauge. No metal is modelled."""
import argparse
import json
from pathlib import Path

from build123d import Cylinder, Pos

from scripts.c4_latch import block
from scripts.cad_output import fresh_output
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, empty, save, settings


def models(design):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"aa-contact-test.yaml").items()}
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
    s = settings(design)
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    end = e["battery_hatch_mm"][0]/2
    inside, panel, guide = d["inside_mm"]/2, d["panel_mm"], d["guide_mm"]/2
    axis = floor + e["battery_insulation_space_mm"] + diameter/2
    desk = axis+diameter/2
    if not (length/2 < hw < inside and diameter/2 < hh and 1.52 <= panel <= 1.78
            and inside+panel+s.web <= end and d["max_width_mm"] < 2*guide <= 2*(hh-s.web)):
        raise ValueError("invalid AA contact seat or exchange opening")

    # Flat rim, with a narrower through-opening than the wall spacing.
    outer = hh+panel
    frame = block(-end, end, -outer, outer, 0, floor)
    sweep = block(-hw, hw, -hh, hh, -diameter, desk)
    frame -= sweep
    # The open edge identifies the spring end without lettering.
    frame -= block(-end, -inside-panel, -guide, guide, 0, floor)
    for sign, kind in ((-1, "spring"), (1, "button")):
        top = axis+d[kind+"_drop_mm"]
        if not floor+d[kind+"_depth_mm"] < top < desk:
            raise ValueError("insufficient room for contact seat")
        # Flank the snap-on clip; leave its entire rear channel open for
        # measurement. The longer side rails locate the dummy transversely.
        def span(a, b, low, high, z):
            return block(*sorted((sign*a, sign*b)), low, high, floor, z)
        frame += span(inside, inside+panel, -hh, hh, top)
        for side in (-1, 1):
            lo, hi = sorted((side*guide, side*outer))
            # Turn the frame over: four flat feet let the table locate the
            # dummy at the case datum, without a printed roof over the cell.
            frame += span(inside, end, lo, hi, desk)
            lo, hi = sorted((side*hh, side*outer))
            frame += span(length/4, inside, lo, hi, axis)
    frame = check_solid(frame, None, s)
    empty(frame, sweep, "frame obstructs bottom AA exchange")
    dummy = Pos(0, 0, length/2)*Cylinder(diameter/2, length)
    dummy = check_solid(dummy, None, s)

    # For a cell touching the +X button, b is its measured protrusion
    # from the inside wall. A fixed-X vertical path requires |S/2-b| <= dx.
    total, dx = 2*inside-length, hw-length/2
    report = {"opening_mm": [2*hw, 2*hh], "inside_mm": 2*inside, "panel_mm": panel,
              "dummy_mm": [length, diameter], "axis_z_mm": axis, "feet_z_mm": desk,
              "loaded_contact_sum_mm": round(total, 6),
              "fixed_x_button_range_mm": [round(total/2+k*dx, 6) for k in (-1, 1)],
              "bare_window_clear": True, "with_contacts_verified": False,
              "insulation_verified": False, "print_verified": False}
    return {"frame": frame, "dummy": dummy}, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/aa-contact-trial")
    args = p.parse_args()
    parts, report = models(args.design)
    with fresh_output(args.output) as output:
        for name, part in parts.items():
            save(part, output/f"aa-contact-{name}")
        (output/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
