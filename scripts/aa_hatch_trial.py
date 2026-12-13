"""Unpowered sliding AA hatch coupon, not an enclosure replacement."""
import argparse
import json
from pathlib import Path

from build123d import Cylinder, Face, Pos, Rot, Wire, extrude

from scripts.c4_integration import empty, volume_intersection
from scripts.c4_latch import block
from scripts.cad_output import fresh_output
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, save, settings


def profile(x0, x1, yz, side):
    wire = Wire.make_polygon([(x0, side*y, z) for y, z in yz], close=True)
    return extrude(Face(wire), amount=x1-x0, dir=(1, 0, 0))


def models(design):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"aa-hatch-test.yaml").items()}
    trial = read_yaml(design/"case.yaml")["mechanical_trial"]
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
    t = trial["lid_thickness_mm"]
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    end, rail = (v/2+trial["lid_recess_margin_mm"] for v in e["battery_hatch_mm"])
    gap, slide, offset = d["clearance_mm"], d["slide_mm"], d["trial_xy_mm"]
    jaw, flare = d["jaw_length_mm"], d["jaw_flare_mm"]
    neck, root = d["jaw_half_width_mm"], d["jaw_root_mm"]
    slot, stroke = d["release_gap_mm"], d["release_stroke_mm"]
    # X along the cell, +X unlocks. The exterior is the bed plane Z=0.
    left, right = -end+gap, end-gap
    front = right+slide+gap
    width = rail-gap
    rear_stop, front_stop = left+jaw, right-jaw
    broad_lo, broad_hi = rear_stop+gap, front_stop-slide-gap
    # The leaf is on the receiver, beyond the swept end of the cover.
    arm_x = front+gap
    arm_end = arm_x+d["release_width_mm"]
    tip = -neck+root+gap
    anchor = tip+d["release_length_mm"]
    # Even allowing the release to move sideways to its backing wall, a
    # locked lid must stop before its jaws leave the shoulders. Stack a
    # relative XY error separately on the gap and on the release slot.
    slack = gap+offset
    limit = slack+slot+offset
    if not (offset < gap < flare < jaw < slide-offset and limit < jaw
            and root < neck and neck+flare < width and rail-t > hh
            and broad_lo+limit < -hw and broad_hi > hw+slack and width > hh+slack
            and t <= floor and stroke > t+gap and tip < -t and anchor > rail+slot):
        raise ValueError("invalid hatch trial dimensions")

    # Wide flat frame, no recessed ceiling. Only the four short tapered lands
    # seat the cover. The exposed gap at the rear admits a fingertip on removal.
    outer = anchor+3*t
    fixed = block(-end-6*t, arm_end+slot+3*t, -outer, outer, 0, 2*t)
    fixed -= block(-end, front, -rail, rail, -1, 3*t)
    fixed -= block(-end-3*t, -end, -3*t, 3*t, -1, 3*t)
    fixed -= block(arm_x-slot, arm_end+slot, tip-slot, anchor, -1, 3*t)
    spring = block(arm_x, arm_end, tip, anchor, 0, t)
    for x in (arm_x-slot, arm_end):
        spring += block(x, x+slot, anchor-slot, anchor, 0, t) - (
            Pos(x if x < arm_x else x+slot, anchor-slot, 0)*Cylinder(slot, 3*t))
    catch = block(right+gap, arm_x, tip, -t, 0, t)

    top = 2*t+flare
    shoulders = []
    for side in (-1, 1):
        for x in (-length/4, length/4):
            fixed += profile(x-3*t, x+3*t, [(rail, t), (rail+t, t),
                             (rail+t, 3*t), (rail-t, 3*t), (rail-t, 2*t)], side)
        # The sloping faces oppose across Y, not along the slide direction.
        # The full-width base carries the jaws; the leaf only stops reversal.
        for x in (left, front_stop):
            shoulder = profile(x if x > 0 else -end, x+jaw, [
                (neck+gap, 0), (rail+t, 0), (rail+t, top),
                (neck+gap+flare, top), (neck+gap+flare, t+flare), (neck+gap, t)], side)
            fixed += shoulder
            shoulders.append((side, shoulder))

    def cover(travel=0, play=0):
        # Exact rectangular sweep along X, broadened by +/- play on both axes.
        lid = block(left-play, right+travel+play, -neck-play, neck+play, 0, t)
        lid += block(broad_lo-play, broad_hi+travel+play, -width-play, width+play, 0, t)
        for side in (-1, 1):
            for x in (left, front_stop):
                lid += profile(x-play, x+jaw+travel+play, [
                    (neck-root-play, t), (neck+play, t), (neck+flare+play, t+flare),
                    (neck+flare+play, top), (neck-root-play, top)], side)
        return lid

    s = settings(design)
    frame = check_solid(fixed+spring+catch, None, s)
    lid = check_solid(cover(), None, s)
    empty(cover(play=offset), frame, "closed hatch collides")
    base = floor+e["battery_insulation_space_mm"]
    swept = block(-hw, hw, -hh, hh, -diameter, base+diameter)
    empty(swept, frame, "frame obstructs AA exchange")
    dummy = Pos(0, 0, base+diameter/2)*Rot(Y=90)*Cylinder(diameter/2, length)

    # Kinematic check only: prescribe the release end displacement. The
    # flexing span is outside the cover's path, even at the offset limits.
    pressed = Pos(0, 0, stroke)*catch
    path = cover(slide, offset)
    for obstacle in (fixed, spring, pressed, dummy):
        empty(path, obstacle, "slide obstructed")
    # Below Z=0 there is no frame. Only the flared portions add to the
    # swept volume as the lid comes straight out of the wide windows.
    for x in (left, front_stop):
        for side in (-1, 1):
            y0, y1 = sorted((side*(neck-root-offset), side*(neck+flare+offset)))
            lift = block(x+slide-offset, x+jaw+slide+offset, y0, y1, 0, top)
            for obstacle in (fixed, spring, pressed, dummy):
                empty(lift, obstacle, "hatch withdrawal obstructed")

    # Deliberate interference after taking up the free play, not a force
    # estimate. Test each shoulder separately at the worst reverse travel.
    probe = gap-offset
    for side, shoulder in shoulders:
        pulled = Pos(limit, -side*offset, -slack-probe)*lid
        if volume_intersection(pulled, shoulder) < 1e-6:
            raise ValueError("a retaining shoulder releases before the stop")
    for z in (-slack, slack):
        if volume_intersection(Pos(slack+probe, 0, z)*lid, Pos(offset, 0, 0)*catch) < 1e-6:
            raise ValueError("reverse slide bypasses the release")

    report = {"slide_mm": slide, "release_stroke_mm": stroke, "trial_xy_mm": offset,
              "opening_mm": [2*hw, 2*hh], "nominal_dummy_gap_mm": base-t,
              "nominal_jaw_overlap_mm": flare-gap, "stacked_jaw_length_mm": round(jaw-limit, 6),
              "print_verified": False, "release_force_verified": False}
    return {"frame": frame, "lid": lid}, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/aa-hatch-trial")
    args = p.parse_args()
    parts, report = models(args.design)
    with fresh_output(args.output) as output:
        for name, part in parts.items():
            save(part, output/f"aa-hatch-{name}")
        (output/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
