"""Short-slide AA hatch shared by the C4 bottom and unpowered fit coupon."""
import argparse
import json
from math import degrees
from pathlib import Path

from build123d import Cylinder, Pos, Rot

from scripts.c4_aa import strip, supports
from scripts.c4_latch import block
from scripts.cad_output import fresh_output
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, empty, save, settings, volume_intersection


def models(design, *, integrated=False):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"aa-hatch.yaml").items()}
    s = settings(design)
    trial = read_yaml(design/"case.yaml")["mechanical_trial"]
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    end, side = (v/2 for v in e["battery_hatch_mm"])
    t, gap = trial["lid_thickness_mm"], trial["lid_side_clearance_mm"]
    fit = d["seat_gap_mm"]
    slide, jaw = d["slide_mm"], d["jaw_length_mm"]
    width, slot, tooth = d["leaf_width_mm"], d["slot_mm"], d["tooth_mm"]
    low, high = -hh-t/2, side+trial["lid_recess_margin_mm"]
    # Keep the corner clear of the external case fastener and the existing
    # integrated terminal supports. +X opens both rigid sliding dovetails.
    corner = -hw-2*t+gap
    back, stop = -hw-slide-t/2, hw+gap
    left = back-jaw
    front, right = end-jaw+2*gap, end+2*gap
    tip = right+slide+gap
    neck = d["tongue_width_mm"]/2+gap-fit

    # The finger stop is on the replaceable lid, between the two AA roll
    # supports. No release slot over the opening. One flat XY print.
    window = length/4
    lip = hh+fit
    inner = lip+slot
    outer = inner+width
    wall = outer+gap
    # Broaden the pad towards its free end, not the latching face. Keep
    # 2*t clear for finger access here and at the opposite end.
    notch = wall+tooth+2*t
    shoulder = -window+5*t+gap
    nose = shoulder-4.5*t
    root_end = window-slide-gap
    radius = slot/2
    root = root_end-radius-width-gap
    stroke = slot-2*gap
    cx, cy = (nose+shoulder)/2, (inner+wall+tooth)/2
    # Approximate end slope of a tip-loaded cantilever; prescribed yaw only.
    yaw = degrees(1.5*stroke/(root-cx))
    if not (0 < fit < gap < t/2 and t == floor and left+gap+t < back < -hw-gap-fit
            and t+gap < jaw < slide-gap and stop+slide+fit < front
            and neck+gap+t < hh and -low > hh+2*gap and high-hh < 2*t
            and t < width < slot and lip < high and inner > high
            and 2*gap < tooth < stroke-2*gap and root-radius > shoulder):
        raise ValueError("invalid AA slide lock dimensions")

    frame = block(left-5*t, tip+3*t, low-3*t, notch+2*t, 0, t)
    # Fill only the sides beyond the last seat. At full travel the flared
    # part of the key must fit through this end of the plate in either Z pose.
    flare = neck+t+fit+gap
    frame -= block(left, right, low, high, -t, 2*t)
    frame -= block(right, tip, -flare, flare, -t, 2*t)
    nail = block(left-2*t, left, -3*t, 3*t, 0, 2*t)
    frame -= nail
    # Leave a floor web beside the fixed case hook; the flared tip passes
    # this corner during withdrawal, not the full width of the lid.
    ledge = -hh+2*gap
    frame += block(back, corner, low, ledge, 0, t)
    frame -= block(-window, window, high, wall, -t, 2*t)
    frame -= block(-window, shoulder+gap, wall, notch, -t, 2*t)
    stop_wall = block(shoulder+gap, shoulder+gap+3*t, wall, notch, 0, 2*t)
    frame += stop_wall
    for x0, x1, y, limit, dy in ((corner, hw, low, -hh, -t),
                                 (back, -window, high, hh, t), (window, hw, high, hh, t)):
        frame += strip(x0, x1, [(y, t), (y+dy, t), (y+dy, 3*t),
                                (limit, 3*t), (limit, t+abs(y-limit))])

    def dovetail(x0, x1, half):
        section = [(half, 0), (half, t), (half+t, 2*t), (half+t, 3*t)]
        return strip(x0, x1, [(-y, z) for y, z in section] + list(reversed(section)))

    # Keep a full web at the top of the throat without leaving a hairline
    # slit beside the fixed perimeter hook of the integrated bottom.
    edge = neck+fit+t+s.web
    if edge >= -low:
        raise ValueError("insufficient room beside perimeter hook")
    seats = []
    for x0, x1 in ((left, back), (front, right)):
        seat = block(x0, x1, low, high, 0, 2*t)-dovetail(x0, x1, neck+fit)
        if x0 == left:
            seat -= block(x0, x1, low, -edge, t, 2*t)
        frame += seat
        seats.append(seat)

    body = block(back+fit, stop, low+fit, high-fit, 0, t)
    body -= block(back, corner+fit, low, ledge+fit, -t, 2*t)
    body -= block(-window+gap, root_end, lip, high, -t, 2*t)
    for y in (-hh+gap, lip-t):
        body += block(corner+fit, stop, y, y+t, t, 2*t)
    # Round the tension-side re-entrant corner too. Use one continuous arc
    # through the bed face and into the thicker rib without widening the
    # swept edge beside the roll support.
    radius_out = width/2
    body -= block(root_end, root_end+width, lip+radius_out, high, 0, t)
    body += block(root_end, root_end+radius_out, lip, lip+radius_out, t, 2*t)
    body -= Pos(root_end+radius_out, lip+radius_out, t)*Cylinder(radius_out, 3*t)
    body += dovetail(left+fit, back+fit, neck)
    body += block(stop, front, -neck, neck, 0, 3*t)
    body += dovetail(front, right, neck)

    # Full-depth round slot termination and travel stop on the side rib.
    leaf = block(nose, root_end, inner, outer, 0, 2*t)
    leaf += block(root, root_end, lip, inner, 0, 2*t) - (
        Pos(root, lip+radius, t)*Cylinder(radius, 3*t))
    # Only the projecting tooth is shallow. When one end is outside its
    # socket, the tooth must pass below the wall instead of falsely locking.
    head = block(nose, shoulder, inner, outer, 0, 2*t)
    head += block(nose, shoulder, outer, wall+tooth, 0, t)
    leaf += head
    extra = {}
    if integrated:
        walls, terminals, extra = supports(design, e, floor, trial, low, high)
        frame = frame.fuse(*walls).clean()
    frame = check_solid(frame, None, s)
    lid = check_solid(body+leaf, None, s)
    base = floor+e["battery_insulation_space_mm"]
    sweep = block(-hw, hw, -hh, hh, -diameter, base+diameter)
    dummy = Pos(0, 0, base+diameter/2)*Rot(Y=90)*Cylinder(diameter/2, length)
    empty(sweep, frame, "frame obstructs AA exchange")
    empty(lid, frame, "closed lid collides")
    empty(lid, dummy, "lid meets cell")
    if lid.distance_to(dummy) < base-t-1e-6:
        raise ValueError("ribs reduce nominal AA insulation space")
    # Prescribed motion, not a force or fatigue calculation. The in-plane
    # stop does not carry pull-out load. Check all four flanks independently.
    for dx in (-fit, gap):
        for dy in (-fit, fit):
            placed = Pos(dx, dy, 0)*lid
            empty(placed, frame, "closed play blocked")
            for seat in seats:
                for flank in seat.solids():
                    if volume_intersection(Pos(0, 0, -2*gap)*placed, flank) < 1e-6:
                        raise ValueError("a rigid shoulder fails to retain the lid")
    for dy in (-fit, fit):
        for dz in (-fit, fit):
            if volume_intersection(Pos(gap+fit, dy, dz)*head, stop_wall) < 1e-6:
                raise ValueError("tooth misses return stop")

    def press(amount):
        return Pos(cx, cy-stroke*amount, 0)*Rot(Z=yaw*amount)*Pos(-cx, -cy, 0)*head

    for fraction in (0.25, 0.5, 0.75, 1):
        pressed = press(fraction)
        empty(pressed, body, "button reaches hard stop too early")
        empty(pressed, frame, "button binds during release")
    empty(nail, frame, "end finger recess blocked")
    if volume_intersection(press(slot/stroke), body) < 1e-6:
        raise ValueError("button lacks travel stop")

    # Envelope the bent stem and its root by their channel, without extending
    # the protruding tooth beyond the depressed position.
    released = body.fuse(pressed, block(shoulder-t, root_end, lip, outer, 0, 2*t))
    path = [(slide*i/5, 0) for i in range(6)] + [(slide, t*i/2) for i in range(1, 7)]
    for dx, dz in path:
        pose = Pos(dx, 0, -dz)*released
        for dy in (-fit, fit):
            empty(Pos(0, dy, 0)*pose, frame, "lid motion binds at side play")
        empty(pose, frame, "lid cannot slide or lift")
        empty(pose, dummy, "lid motion obstructs AA")
        if pose.distance_to(dummy) < base-t-1e-6:
            raise ValueError("motion reduces AA insulation space")
        if integrated:
            empty(pose, terminals, "lid motion enters terminal channel")

    parts = {"frame": frame, "lid": lid}
    if integrated:
        parts["terminals"] = terminals
        parts["service"] = (block(left, tip, low, notch, 0, 3*t+gap) + nail) - frame
    return parts, {**extra, "opening_mm": [2*hw, 2*hh], "nominal_dummy_gap_mm": base-t,
                   "slide_mm": slide, "trial_press_mm": stroke, "trial_yaw_deg": yaw,
                   "return_stop_overlap_mm": tooth, "minimum_locked_jaw_length_mm": jaw-fit-gap,
                   "print_verified": False, "release_force_verified": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/aa-slide-trial")
    args = p.parse_args()
    parts, report = models(args.design)
    with fresh_output(args.output) as output:
        for name, part in parts.items():
            save(part, output/f"aa-slide-{name}")
        (output/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
