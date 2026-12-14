"""Unpowered, bottom-facing AA latch coupon, separate from the C4 enclosure."""
import argparse
import json
from pathlib import Path

from build123d import Cylinder, Face, Pos, Rot, Wire, extrude

from scripts.c4_aa import strip, supports
from scripts.c4_latch import block
from scripts.cad_output import fresh_output
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, empty, save, settings, volume_intersection


def models(design, *, integrated=False):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"aa-hatch-test.yaml").items()}
    trial = read_yaml(design/"case.yaml")["mechanical_trial"]
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    end, side = (v/2 for v in e["battery_hatch_mm"])
    margin = trial["lid_recess_margin_mm"]
    t, gap = trial["lid_thickness_mm"], trial["lid_side_clearance_mm"]
    tongue, button = d["tongue_width_mm"]/2, d["button_width_mm"]/2
    beam = d["beam_width_mm"]
    # Keep the printed frame, working slot and travel stop unchanged.
    fit = d["seat_gap_mm"]
    takeup = gap-fit

    # +X: release. Keep the opposite corner clear of the case fastener.
    # Both exterior faces print at Z=0. Y flares carry pull-out loads; the
    # moving end needs to flex along X only, without a separate return stop.
    left, right = -hw-2*t+gap, end+margin
    low, high = -hh-t/2, side+margin
    fy = high-2*gap-t-button
    back, front = left+t, right-t
    stop = hw+gap
    inner = stop+2*t+gap
    outer = front-gap
    stem = outer-beam
    anchor = low+gap+t
    r = beam/2
    if not (fit < gap < t/2 and t <= floor and tongue+takeup+t+gap < hh
            and -low-2*gap > hh and back+2*gap < -hw and r < stem-stop < beam
            and stem < inner < outer and outer+r < right-gap and anchor+r < fy-button-t and 2*button > 2*t):
        raise ValueError("invalid AA latch dimensions")

    # One continuous bed face, with a fingernail recess outside the cell.
    frame = block(left-3*t, right+6*t, low-3*t, high+3*t, 0, t)
    frame -= block(left, right, low, high, -t, 2*t)
    frame -= block(right, right+3*t, fy-button-gap, fy+button+gap, -t, 2*t)
    for y, limit, dy in ((low, -hh, -t), (high, hh, t)):
        frame += strip(back, stop-t, [(y, t), (y+dy, t), (y+dy, 3*t),
                       (limit, 3*t), (limit, t+abs(y-limit))])

    def jaw(x0, x1, y, half):
        profile = [(half, 0), (half, t), (half+t, 2*t), (half+t, 3*t)]
        return strip(x0, x1, [(y-w, z) for w, z in profile] +
                    [(y+w, z) for w, z in reversed(profile)])

    def socket(x0, x1, y, half, start=low):
        face = block(x0, x1, start, high+t, 0, 2*t)
        return face - jaw(x0, x1, y, half+gap)

    fixed = socket(left, back, 0, tongue)
    catch = socket(front, right, fy, button, fy-button-2*t-gap)
    frame += fixed+catch
    body = block(back+fit, stop, low+fit, high-fit, 0, t)
    body += jaw(left+fit, back+fit, 0, tongue+takeup)
    body += block(stop, right-fit, low+fit, anchor, 0, t)
    # Keep the long plate from bowing between the jaws. The two side
    # ribs clear the round cell without thickening the centre of the lid.
    rib = hh-gap
    for y in (-rib, rib-t):
        body += block(back+fit, stop, y, y+t, t, 2*t)
    # The supporting leaf is wider than its adjacent slot. The moving
    # head still has a longer stroke than the shank at the shoulder.
    leaf = block(stem, outer, anchor, fy-button, 0, 3*t)
    leaf += block(stem-r, outer+r, low+gap, anchor, t, 3*t)
    for x in (stem-r, outer):
        leaf += block(x, x+r, anchor, anchor+r, 0, 3*t) - (
                Pos(x+r if x == outer else x, anchor+r, 1.5*t)*Cylinder(r, 4*t))
    # Widening the moving jaw would bind as it yaws. Bring its bearing
    # flank closer and leave the opposite flank clear for rotation.
    head = jaw(inner, right-gap, fy-takeup, button)
    neck = Face(Wire.make_polygon([(stem, fy-button, 0), (inner, fy-button, 0),
                                   (inner, fy, 0)], close=True))
    head += extrude(neck, amount=3*t)
    # The button is pressed by hand. Only break the very tip; a full
    # lead-in taper would erase the bearing at the back of the hook.
    bevel = t/4
    ramp = Face(Wire.make_polygon([(x, low, z) for x, z in (
        (right-gap, 3*t-bevel), (right-gap-bevel, 3*t), (right, 3*t), (right, 2*t))], close=True))
    head -= extrude(ramp, amount=high-low, dir=(0, 1, 0))
    s = settings(design)
    extra = {}
    if integrated:
        walls, terminals, extra = supports(design, e, floor, trial, low, high)
        frame = frame.fuse(*walls).clean()
    frame = check_solid(frame, None, s)
    lid = check_solid(body+leaf+head, None, s)
    empty(lid, frame, "closed lid collides")
    base = floor+e["battery_insulation_space_mm"]
    sweep = block(-hw, hw, -hh, hh, -diameter, base+diameter)
    empty(sweep, frame, "frame obstructs AA exchange")
    dummy = Pos(0, 0, base+diameter/2)*Rot(Y=90)*Cylinder(diameter/2, length)
    empty(lid, dummy, "lid meets cell")
    if lid.distance_to(dummy) < base-t-1e-6:
        raise ValueError("ribs reduce nominal AA insulation space")

    # Check both initial engagement and the far end of the undercut.
    # Artificial overlap probes are not a force or fatigue calculation.
    corners = [Pos(x, y, 0) for x in (-fit, fit) for y in (-fit, fit)]
    for corner in corners:
        moved = corner*lid
        empty(moved, frame, "no clearance in closed pose")
        for pull in (t/2, 3*t-fit):
            for seat in (fixed, catch):
                if volume_intersection(Pos(0, 0, -pull)*moved, seat) < 1e-6:
                    raise ValueError("pull bypasses retaining seat")

    # Prescribe motion at the end of the beam, not its stress or force.
    # The head passes the corner of the receiver around 35–40% travel.
    stroke, yaw = d["trial_press_mm"], d["trial_yaw_deg"]
    cx = (inner+outer)/2
    shank_x = stem-r
    for fraction in (.25, .35, .4, .5, .75, 1):
        press = Pos(cx-stroke*fraction, fy, 0)*Rot(Z=yaw*fraction)*Pos(-cx, -fy, 0)
        pressed = press*head
        shank_x = min(shank_x, (press*Pos(stem, fy-button, 0)).position.X)
        for corner in corners:
            empty(corner*pressed, frame, "release button binds")
        empty(pressed, body, "release hits travel limit early")
        empty(pressed, sweep, "release enters AA path")
    if volume_intersection(Pos(-gap, 0, 0)*pressed, body) < 1e-6:
        raise ValueError("missing travel stop")
    nail = block(right-gap, right+3*t, fy-button, fy+button, -t, 3*t)
    for obstacle in (frame, lid):
        empty(nail, obstacle, "release notch blocked")

    # Reverse these centred samples to insert the tongue while tilted, then seat
    # the cover. The leaf sweep stays inside the outer rest edge.
    # Bound the leaf between the root fillet and its moving shoulder.
    # Assuming the full head stroke along the entire leaf would put the
    # root through the lid. This envelope assumes monotone bending.
    if shank_x <= stop:
        raise ValueError("leaf hits cover before release")
    blade = block(shank_x, outer, anchor, fy-button, 0, 3*t)
    rigid = body+leaf+blade
    travel = t+2*gap
    path = [(a, 0, 0) for a in (0, .25, .5, 1, 1.5, 2, 2.5, 3, 4, 5)]
    path += [(5, x, 0) for x in (t/2, t, travel)]
    path += [(5, travel, z) for z in (t, 2*t, 4*t)]
    pivot = left+t/2  # rotate about the centre of the fixed tongue
    for angle, dx, dz in path:
        pose = Pos(pivot+dx, 0, t/2-dz)*Rot(Y=angle)*Pos(-pivot, 0, -t/2)
        for part in (rigid, pressed):
            empty(pose*part, frame, "hatch removal obstructed")
            empty(pose*part, dummy, "hatch removal meets AA")

    report = {**extra, "opening_mm": [2*hw, 2*hh], "nominal_dummy_gap_mm": base-t,
              "seat_gap_mm": fit, "end_overlap_mm": [round(t-fit, 6), round(t-gap, 6)],
              "beam_width_mm": beam, "beam_slot_mm": round(stem-stop, 6),
              "trial_shank_gap_mm": round(shank_x-stop, 6),
              "button_tip_min_overlap_mm": round(t-gap-bevel-fit, 6),
              "trial_press_mm": stroke, "trial_yaw_deg": yaw, "removal_poses": len(path),
              "print_verified": False, "release_force_verified": False}
    parts = {"frame": frame, "lid": lid}
    if integrated:
        parts["terminals"] = terminals
        # The final bottom hardware must not enter the volume the latch
        # used in this trial, including its press and fingernail access.
        parts["service"] = block(left, right+3*t, low, high, 0, 3*t+gap) - frame
    return parts, report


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
