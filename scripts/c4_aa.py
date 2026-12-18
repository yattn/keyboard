"""Unpowered C4 bottom, reusing the AA hatch and its removal checks."""
from build123d import Compound, Face, Plane, Rot, Wire, extrude

from shapely.affinity import rotate, translate
from shapely.geometry import Point, box as planar_box
from shapely.ops import unary_union

from scripts.layout import aa_pcb_notch, aa_terminal_top, number, read_yaml
from scripts.plate import block, empty, volume_intersection


def strip(x0, x1, yz):
    section = Wire.make_polygon([(x0, y, z) for y, z in yz], close=True)
    return extrude(Face(section), amount=x1-x0, dir=(1, 0, 0))


def supports(design, e, floor, trial, low, high):
    """Top-loaded contact guides; preserve the lid and board notch."""
    c = {k: number(v, k, True) for k, v in read_yaml(design/"aa-contact-test.yaml").items()}
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    t = trial["lid_thickness_mm"]
    gap = e["battery_insulation_space_mm"]
    axis = floor+gap+diameter/2
    center = axis+c["offset_z_mm"]
    r = c["plate_width_mm"]/2
    ins, play = c["insulation_mm"], c["slot_play_mm"]
    a, panel = c["inside_mm"]/2, c["panel_mm"]
    inside_upper = e["battery_hatch_mm"][0]-2*(panel+t)
    if c["inside_mm"] > inside_upper+1e-6:
        raise ValueError("AA end walls leave too little space behind contacts")
    x0, x1 = a-c["sheet_mm"]-ins-play, a+ins+play
    front, back = x0-c["lip_mm"], a+panel
    bridge, top = 3*t+gap, center+r+gap
    if not (length/2 < hw < front < x0 < x1 < back and diameter/2 < hh
            and min(-low, high) > hh and floor == t and 0 < c["tilt_deg"] < 15
            and c["tab_reach_mm"] > r and c["tab_width_mm"] < r):
        raise ValueError("invalid integrated AA seat")

    # Photo-based outline; the buffer reserves insulation, not a measured tolerance.
    plate = unary_union((planar_box(-r, -r, 0, r),
                         Point(0, 0).buffer(r, quad_segs=32).intersection(planar_box(0, -r, r, r))))
    half = c["tab_width_mm"]/2
    tab = planar_box(r-half, -half, c["tab_reach_mm"], half)
    def tilted(profile):
        return translate(rotate(profile, -c["tilt_deg"], origin=(0, 0)), yoff=center)
    profile = tilted(plate.union(tab)).buffer(ins, join_style=2)
    ear = tilted(tab).buffer(ins, join_style=2)
    if profile.bounds[1] <= 3*t+2*play:
        raise ValueError("AA insulated contact lacks clearance above moving lid")

    # The open guides retain the plate edges; the rounded side rests on
    # a stop. The contact is inserted from above into the detached bottom.
    left_inner = profile.bounds[0]-2*play
    left_outer = left_inner-1.0
    right_outer = r+3*ins
    rail, stop_y = r-1.0, r-.7
    stop_z = center-r/2-.25
    bridge_top = bridge+x1-x0
    if not (low < left_outer < left_inner < -rail < rail < stop_y < right_outer < high
            and bridge < stop_z < top and bridge_top < top):
        raise ValueError("invalid AA contact guide envelope")
    ramps = []
    for sign, edge, start in ((-1, -low, 2*t), (1, high, t)):
        inner = edge-(bridge-start)
        ramps.append(strip(x1, back, [(sign*y,z) for y,z in
                     ((edge,floor),(edge+t,floor),(edge+t,bridge_top),
                      (inner,bridge_top),(inner,bridge),(edge,start))]))
    bridge_right = max(right_outer, high-(bridge-t)+2*play)
    wall = [
        block(x1, back, left_outer, rail+play, bridge, top),
        block(front, x0, left_outer, -rail, bridge, top),
        block(front, x0, rail, right_outer, bridge, top),
        block(front, back, left_outer, left_inner, bridge, top),
        block(front, back, stop_y, right_outer, bridge, stop_z),
        block(x1, back, left_outer, bridge_right, bridge, bridge_top),
        *ramps,
    ]
    holder = wall[0].fuse(*wall[1:]).clean()
    # Open the solder-tail path throughout vertical insertion.
    holder -= block(a+ins, a+ins+c["lead_back_mm"]+play,
                    r-2, c["tab_reach_mm"]+3*ins, center-2.6, top+1)
    holder = holder.clean()
    if len(holder.solids()) != 1 or not holder.is_valid:
        raise ValueError("AA contact guide must be one valid solid")
    metal = strip(a-c["sheet_mm"]-ins, a+ins, list(profile.exterior.coords)[:-1])
    lead = strip(a+ins, a+ins+c["lead_back_mm"], list(ear.exterior.coords)[:-1])
    terminal = Compound(children=[metal, lead])
    empty(holder, terminal, "AA contact guide meets insulated envelope")
    legs = [holder, holder.mirror(Plane.YZ)]
    # Preserve the existing anti-roll ribs.
    for sign in (-1, 1):
        for side in (-1, 1):
            legs.append(block(*sorted((sign*length/4, sign*(length/4+2*t))),
                              *sorted((side*hh, side*(hh+t))), 3*t, axis))
    # Flatten the two contacts so containment and collision checks operate
    # on the four physical envelope solids, not nested compounds.
    clearance = Compound(children=[metal, lead, metal.mirror(Plane.YZ),
                                   lead.mirror(Plane.YZ)])
    return legs, clearance, {
        "pcb_notch_mm": aa_pcb_notch(e, trial, panel),
        "terminal_top_z_mm": round(aa_terminal_top(e, floor, c), 6),
        "terminal_inside_mm": 2*a, "terminal_panel_mm": panel,
        "terminal_inside_upper_mm": round(inside_upper, 6),
        "terminal_slot_mm": round(x1-x0, 6),
        "terminal_contact_offset_z_mm": c["offset_z_mm"],
        "terminal_tilt_deg": c["tilt_deg"],
        "terminal_guide_front_x_mm": round(front, 6),
        "terminal_bridge_z_mm": round(bridge, 6),
        "terminal_nominal_spring_length_mm": round(2*a-length-c["button_projection_mm"], 6),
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
    terminals = placed(parts["terminals"], side, pose)
    for label, item in (("cut", cut), ("walls", walls), ("lid", lid),
                        ("terminals", terminals)):
        # OCP common volume for nested or touching solids can be unreliable.
        # Check the actual material outside the enclosure one solid at a time.
        excess = sum(s.volume for solid in item.solids()
                     for s in (solid-outside).solids())
        if excess > 1e-5:
            raise ValueError(f"AA tray outside the case: {label} ({excess:.6g} mm³)")
    # The right floor is still a blank under the sensor at this stage.
    # Only the AA additions must clear the untrimmed component envelopes.
    for item in obstacles:
        empty(lid, item, "AA lid meets component")
        empty(walls, item, "AA tray meets component")
        for terminal in terminals.solids():
            empty(terminal, item, "AA terminal envelope meets component")
    bottom = (bottom-cut).fuse(*walls.solids()).clean()
    empty(removal, bottom, "AA tray obstructs downward exchange")
    empty(lid, bottom, "AA lid meets the bottom")
    empty(battery, bottom, "AA tray meets dummy")
    return bottom, lid, {"battery_lid_gap_mm": report["nominal_dummy_gap_mm"],
                         "battery_opening_mm": report["opening_mm"],
                         "battery_exchange_direction": "-Z",
                         "dummy_exchange_sweep_clear": True, "cell_removal_verified": False,
                         "aa_hatch": report}
