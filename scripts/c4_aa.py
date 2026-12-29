"""AA contact slots in the upper shell, retainers on the independent floor."""
from build123d import Compound, Cylinder, Face, Plane, Pos, Wire, extrude

from shapely.affinity import rotate, translate
from shapely.geometry import Point, box as planar_box
from shapely.ops import unary_union

from scripts.layout import aa_pcb_notch, aa_terminal_top, number, read_yaml
from scripts.plate import block, empty, volume_intersection


def strip(x0, x1, yz):
    section = Wire.make_polygon([(x0, y, z) for y, z in yz], close=True)
    return extrude(Face(section), amount=x1-x0, dir=(1, 0, 0))


def supports(design, e, floor, trial, low, high, deck_z, *, bare_contacts=False):
    """The wired pair enters the upper shell with the PCB from below."""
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
    spring = round(c["inside_mm"]-length-c["button_projection_mm"], 6)
    # Positive preload is necessary. Solid height and force still require the actual spring.
    if not 0 < spring < c["spring_free_mm"]:
        raise ValueError("AA spring requires positive installed length and preload")
    x0, x1 = a-c["sheet_mm"]-ins-play, a+ins+play
    front, back = x0-c["lip_mm"], a+panel
    bottom = 3*t+gap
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
    outline = tilted(plate.union(tab))
    profile = outline.buffer(ins, join_style=2)
    ear = tilted(tab).buffer(ins, join_style=2)
    if profile.bounds[1] <= 3*t+2*play:
        raise ValueError("AA insulated contact lacks clearance above moving lid")

    # Clearance around the rounded end limits lateral travel. The rear
    # wall takes axial spring load. Leave the entire tab path open below.
    left_inner = profile.bounds[0]-2*play
    left_outer = left_inner-1.0
    rail, stop_y = r-1.0, r-.7
    right_outer = rail+c["guide_width_mm"]
    reach = ((r+ins)**2-stop_y**2)**.5 + play
    stop_z, cap_z = center-reach, center+reach
    if not (low < left_outer < left_inner < -rail < rail < stop_y < right_outer < high
            and bottom < floor+high-stop_y < stop_z < center < cap_z < deck_z
            and stop_z+trial["bottom_wall_gap_mm"] <= center):
        raise ValueError("invalid AA contact guide envelope")
    wall = [
        block(x1, back, left_outer, ear.bounds[0]-play, bottom, deck_z),
        block(front, x0, left_outer, -rail, bottom, deck_z),
        block(front, x0, rail, right_outer, center, deck_z),
        block(front, back, left_outer, left_inner, bottom, deck_z),
        block(front, back, stop_y, right_outer, cap_z, deck_z),
        block(x1, back, 0, right_outer, cap_z, deck_z),
    ]
    holder = wall[0].fuse(*wall[1:]).clean()
    # One 45-degree gusset per end. No bridge across the moving hatch.
    stop = strip(front, back, [(high, floor), (high+c["lip_mm"], floor),
                              (high+c["lip_mm"], stop_z), (stop_y, stop_z),
                              (stop_y, floor+high-stop_y)])
    # Keep the full insulation allowance in the shell even for a bare fit trial.
    cover = 0 if bare_contacts else ins
    stock = c["sheet_mm"]+2*cover
    metal = strip(a-c["sheet_mm"]-cover, a+cover,
                  list((outline if bare_contacts else profile).exterior.coords)[:-1])
    lead = strip(a+cover, a+ins+c["lead_back_mm"], list(ear.exterior.coords)[:-1])
    terminal = Compound(children=[metal, lead])
    empty(holder, terminal, "AA contact guide meets insulated envelope")
    empty(stop, terminal, "AA bottom retainer hits terminal")

    # Pinch only the flat edge opposite the tab. The entrance and centerline stay put.
    press = c["slot_press_mm"]
    # Anchor the taper to the plate when the user edits the case height.
    land_z = bottom+c["slot_taper_mm"]
    if not (0 < press < min(c["sheet_mm"], 2*ins) and bottom < land_z < deck_z):
        raise ValueError("invalid AA slot taper")
    inset = (x1-x0-stock+press)/2
    def jaw(x, dx):
        edge = [(x, bottom), (x+dx, land_z), (x+dx, deck_z), (x, deck_z)]
        section = Wire.make_polygon([(u, left_inner, z) for u, z in edge], close=True)
        return extrude(Face(section), amount=-rail-left_inner, dir=(0, 1, 0))
    jaws = [jaw(x0, inset), jaw(x1, -inset)]
    if any(volume_intersection(metal, j) <= 1e-6 for j in jaws):
        raise ValueError("AA taper does not grip the flat edge")
    # The straight walls were checked against the full stock above.
    # Account for the prescribed interference only at the two contact patches.
    metal = metal.cut(*jaws)
    holder = holder.fuse(*jaws).clean()
    if len(holder.solids()) != 1 or not holder.is_valid:
        raise ValueError("AA contact guide must be one valid solid")
    empty(stop, holder, "AA bottom retainer hits upper slot")
    empty(holder, lead, "AA taper meets solder tail")
    guides = Compound(children=[holder, holder.mirror(Plane.YZ)])
    legs = [stop, stop.mirror(Plane.YZ)]
    # Preserve the existing anti-roll ribs.
    for sign in (-1, 1):
        for side in (-1, 1):
            legs.append(block(*sorted((sign*length/4, sign*(length/4+2*t))),
                              *sorted((side*hh, side*(hh+t))), 3*t, axis))
    # Flatten the two contacts so containment and collision checks operate
    # on the four physical envelope solids, not nested compounds.
    clearance = Compound(children=[metal, lead, metal.mirror(Plane.YZ),
                                   lead.mirror(Plane.YZ)])
    return legs, guides, clearance, {
        "pcb_notch_mm": aa_pcb_notch(e, trial, panel),
        "terminal_top_z_mm": round(aa_terminal_top(e, floor, c), 6),
        "terminal_inside_mm": 2*a, "terminal_panel_mm": panel,
        "terminal_inside_upper_mm": round(inside_upper, 6),
        "terminal_slot_mm": round(x1-x0, 6),
        "terminal_grip_mm": round(stock-press, 6),
        "terminal_bare_fit": bare_contacts,
        "terminal_guide_width_mm": c["guide_width_mm"],
        "terminal_guide_free_length_mm": round(cap_z-center, 6),
        "terminal_contact_offset_z_mm": c["offset_z_mm"],
        "terminal_tilt_deg": c["tilt_deg"],
        "terminal_guide_front_x_mm": round(front, 6),
        "terminal_nominal_spring_length_mm": spring,
        "terminal_fit_verified": False, "insulation_verified": False}


def wired_pair(c, side, pose, pcb, pcb_bottom, pcb_top):
    """Reserve the U bend below the ears and both solder fillets. KiCad Y points down."""
    x, y = c["wire_pad_x_mm"], c["wire_pad_y_mm"]
    radius, solder = c["wire_pad_diameter_mm"]/2, c["wire_solder_height_mm"]
    low, high = c["wire_loop_z_min_mm"], c["wire_loop_z_max_mm"]
    if not (0 < c["wire_drill_mm"] < 2*radius
            and 0 < c["wire_loop_inner_x_mm"] < x-radius
            and c["wire_loop_y_min_mm"] < y-radius < y+radius < c["wire_loop_y_max_mm"]
            and low < high < pcb_bottom):
        raise ValueError("invalid AA lead envelope")
    bend = block(c["wire_loop_inner_x_mm"], x+radius,
                 c["wire_loop_y_min_mm"], c["wire_loop_y_max_mm"], low, high)
    leg = block(x-radius, x+radius, y-radius, y+radius, high, pcb_bottom)
    tip = block(x-radius, x+radius, y-radius, y+radius, pcb_top, pcb_top+solder)
    pads = []
    for sign in (1, -1):  # button (+), coil (-), in BT1 pad order
        disk = Pos(sign*x, y, (pcb_top+pcb_bottom)/2)*Cylinder(radius, pcb_top-pcb_bottom)
        land = placed(disk, side, pose)
        if abs(volume_intersection(land, pcb)-land.volume) > 1e-6:
            raise ValueError("AA wire pad outside PCB")
        at = land.center()
        pads.append([round(at.X, 6), round(-at.Y, 6)])
    leads = [bend, leg, tip]
    pair = placed(leads+[part.mirror(Plane.YZ) for part in leads], side, pose)
    return pair, {"pads_xy_mm": pads, "diameter_mm": 2*radius, "drill_mm": c["wire_drill_mm"]}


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
    guides = placed(parts["guides"], side, pose)
    for label, item in (("guides", guides), ("cut", cut), ("walls", walls), ("lid", lid),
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
        empty(guides, item, "AA tray meets component")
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
