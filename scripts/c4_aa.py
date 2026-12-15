"""Unpowered C4 bottom, reusing the AA hatch and its removal checks."""
from build123d import Compound, Face, Plane, Rot, Wire, extrude

from scripts.c4_latch import block
from scripts.layout import aa_pcb_notch, aa_terminal_heights, number, read_yaml
from scripts.plate import empty, volume_intersection


def strip(x0, x1, yz):
    section = Wire.make_polygon([(x0, y, z) for y, z in yz], close=True)
    return extrude(Face(section), amount=x1-x0, dir=(1, 0, 0))


def supports(design, e, floor, trial, low, high):
    """Bridge only the central clip width. Keep both backs open for the solder ears."""
    c = {k: number(v, k, True) for k, v in read_yaml(design/"aa-contact-test.yaml").items()}
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    end = e["battery_hatch_mm"][0]/2
    a, panel, slot = c["inside_mm"]/2, c["panel_mm"], c["guide_mm"]/2
    t = trial["lid_thickness_mm"]
    gap = e["battery_insulation_space_mm"]
    base = floor+gap
    axis = base+diameter/2
    above_lid = 3*t+gap
    # Keep at least one lid thickness behind each wall within this bay.
    inside_upper = e["battery_hatch_mm"][0] - 2*(panel+t)
    if c["inside_mm"] > inside_upper:
        raise ValueError("AA end walls leave too little space behind contacts")
    if c["max_width_mm"] >= 2*slot:
        raise ValueError("AA clip lacks clearance across the rear guide")
    if not (1.52 <= panel <= 1.78 and length/2 < hw < a and diameter/2 < hh
            and 2*slot <= diameter-2*t and min(-low, high) > hh and floor == t):
        raise ValueError("invalid integrated AA seat")

    # The opening stays rectangular down to the underside. Above the
    # moving lid, lean in at 45 degrees from the solid rim on each side.
    legs, clearance, heights, folds, offsets = [], [], {}, {}, {}
    seats = aa_terminal_heights(e, trial, floor, c)
    bridge = above_lid + max(-low, high) - slot
    for sign, kind in ((-1, "spring"), (1, "button")):
        top, fold = seats[kind]
        heights[kind] = round(top, 6)
        folds[kind] = round(fold, 6)
        # Reserve the fold and the open back, not a guessed spring profile.
        lip = block(*sorted((sign*a, sign*end)), -slot, slot, top, fold)
        back = block(*sorted((sign*(a+panel), sign*end)), -slot, slot, top-c[kind+"_depth_mm"], top)
        clearance.append(lip+back)
        offsets[kind] = round(top-axis-c[kind+"_drop_mm"], 6)
        if top-bridge < c[kind+"_drop_mm"]:
            raise ValueError("too little AA panel below its seating edge")
        for side, edge in ((-1, -low), (1, high)):
            # The tilted bottom travels toward local +Y on both halves.
            # Stop that guide at the cell radius to clear the PCB notch.
            guide = diameter/2 if side > 0 else hh
            leg = [(edge, floor), (edge+t, floor), (edge+t, above_lid),
                   (guide, above_lid+edge+t-guide), (guide, top),
                   (slot, top), (slot, above_lid+edge-slot), (edge, above_lid)]
            legs.append(strip(*sorted((sign*a, sign*(a+panel))), [(side*y,z) for y,z in leg]))
            # Keep the rear guides above both sliding dovetails.
            rear = [(a+panel, bridge), (end, bridge+end-a-panel),
                    (end, top), (a+panel, top)]
            legs.append(Rot(Z=90)*strip(*sorted((side*slot, side*guide)),
                          [(-sign*x,z) for x,z in rear]))
            # Short anti-roll ribs use the existing flared hatch rails as feet.
            legs.append(block(*sorted((sign*length/4, sign*(length/4+2*t))),
                              *sorted((side*hh, side*(hh+t))), 3*t, axis))
        legs.append(block(*sorted((sign*a,sign*(a+panel))),-slot,slot,bridge,top))
    # Reserve board space for the end walls AND the lateral travel of the bottom.
    return legs, Compound(children=clearance), {
        "pcb_notch_mm": aa_pcb_notch(e, trial, panel),
        "terminal_fold_top_z_mm": folds,
        "terminal_inside_mm": 2*a, "terminal_panel_mm": panel,
        "terminal_inside_upper_mm": round(inside_upper, 6),
        "terminal_rear_channel_mm": [2*slot, round(end-a-panel, 6)],
        "terminal_seat_z_mm": heights, "terminal_contact_offset_z_mm": offsets,
        "terminal_bridge_z_mm": round(bridge, 6),
        "terminal_to_lid_allowance_mm": gap,
        "terminal_fit_verified": False, "insulation_verified": False}


def placed(part, side, pose):
    if isinstance(part, list):
        part = Compound(children=part)
    return pose*(part.mirror(Plane.YZ) if side == "left" else part)


def install(parts, report, side, pose, floor, outside, bottom, battery, removal, obstacles=()):
    """Transfer the tested cut and positive features, not the coupon's outer rim."""
    frame = parts["frame"]
    bb = frame.bounding_box()
    blank = block(bb.min.X, bb.max.X, bb.min.Y, bb.max.Y, 0, floor)
    cut = placed(blank-frame, side, pose)
    walls = placed(frame-blank, side, pose)
    lid = placed(parts["lid"], side, pose)
    for item in (cut, walls, lid):
        if abs(item.volume-volume_intersection(item, outside)) > 1e-5:
            raise ValueError("AA tray outside the case")
    # The right floor is still a blank under the sensor at this stage.
    # Only the AA additions must clear the untrimmed component envelopes.
    for item in obstacles:
        empty(lid, item, "AA lid meets component")
        empty(walls, item, "AA tray meets component")
    bottom = (bottom-cut).fuse(*walls.solids()).clean()
    empty(removal, bottom, "AA tray obstructs downward exchange")
    empty(lid, bottom, "AA lid meets the bottom")
    empty(battery, bottom, "AA tray meets dummy")
    return bottom, lid, {"battery_lid_gap_mm": report["nominal_dummy_gap_mm"],
                         "battery_opening_mm": report["opening_mm"],
                         "battery_exchange_direction": "-Z",
                         "dummy_exchange_sweep_clear": True, "cell_removal_verified": False,
                         "aa_hatch": report}
