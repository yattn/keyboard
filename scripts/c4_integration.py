"""C4 mechanical fit-test CAD."""
import argparse
import json
from dataclasses import replace
from hashlib import file_digest
from itertools import combinations
from math import hypot, radians, sqrt
from pathlib import Path

from build123d import Box, Compound, Cylinder, Edge, Face, Pos, Rot, Sphere, Wire, export_step, extrude

from scripts.candidate import default_shape, dimension_spec, electronics_placement, normalize_shape, validate_shape, shape_dimensions, manual_outlines
from scripts.layout import ROOT, overlaps, read_yaml
from scripts.cad_output import fresh_output
from scripts.case_outline import case_plan, mirror
from scripts.orbit_sensor import integrated_holder
from scripts.orbit_support import geometry
from scripts.plate import check_solid, save, settings


def prism(points, z, height):
    face = Face(Wire.make_polygon([(x, y, z) for x, y in points], close=True))
    return extrude(face, amount=height, dir=(0, 0, 1))


def volume_intersection(a, b):
    aa, bb = a.bounding_box(), b.bounding_box()
    if any(getattr(aa.max, k) <= getattr(bb.min, k) + 1e-7 or
           getattr(bb.max, k) <= getattr(aa.min, k) + 1e-7 for k in ('X', 'Y', 'Z')):
        return 0.0
    intersection = a & b
    return 0.0 if intersection is None else intersection.volume


def empty(a, b, reason):
    if volume_intersection(a, b) > 1e-6:
        raise ValueError(reason)


def window(ball, radius, bounds, z0, z1, web):
    """Connected circular ball clearance and rectangular sensor-side relief."""
    h = z1-z0
    center = (z0+z1)/2
    circle = Pos(ball.x, -ball.y, center)*Cylinder(radius, h)
    if bounds is None:
        return circle
    x0, x1, y0, y1 = bounds
    # Merge the relief with the ball opening instead of leaving a fragile sliver.
    x0 = min(x0, radius-web)
    slot = Pos(ball.x+(x0+x1)/2, -ball.y+(y0+y1)/2, center)*Box(x1-x0, y1-y0, h)
    return circle + slot


def switch_box(p, width, z0, z1):
    return (Pos(p.x, -p.y, (z0+z1)/2)*Rot(Z=-p.angle)
            *Box(width, width, z1-z0))


def box_at(x, y, w, length, z0, z1):
    return Pos(x, -y, (z0+z1)/2)*Box(w, length, z1-z0)


def check_usb_exit(outside, pose, width, length, z0, z1):
    """The full plug envelope must reach free space, without re-entering the case."""
    origin = (pose*box_at(0, 0, 1, 1, z0, z1)).center()
    bb = outside.bounding_box()
    reach = max(hypot(x-origin.X, y-origin.Y)
                for x in (bb.min.X, bb.max.X) for y in (bb.min.Y, bb.max.Y)) + width
    continuation = pose*box_at(0, -length-reach/2, width, reach, z0, z1)
    empty(continuation, outside, "USB insertion does not reach unobstructed exterior")


def socket_envelopes(p, pcb_bottom, e):
    """Top-view approximation of Kailh MX socket, terminals and switch pegs."""
    items = [(-.6, -3.8, 11.8, 7, e["socket_height_mm"]),
             (-7.085, -2.54, 3.05, 3, e["socket_height_mm"]),
             (5.842, -5.08, 3.05, 3, e["socket_height_mm"]),
             (0, 0, 5, 5, e["peg_projection_mm"]),
             (-5.08, 0, 2.5, 2.5, e["peg_projection_mm"]),
             (5.08, 0, 2.5, 2.5, e["peg_projection_mm"])]
    return [Pos(p.x, -p.y, pcb_bottom-depth/2)*Rot(Z=-p.angle)*
            Pos(x, -y, 0)*Box(w, length, depth)
            for x, y, w, length, depth in items]


def electronics(side, axis, keys, e, pcb, pcb_bottom, pcb_top, floor,
                bottom, deck, wall_shape, cavity, outside, web, trial, sphere=None, unit=None):
    """Check component envelopes and cut access openings."""
    def placement(kind):
        x, y, angle = (e[kind][key] for key in ("x", "y", "angle"))
        if side == "left":
            x, angle = axis-x, -angle
        return Pos(x, -y, 0)*Rot(Z=-angle)

    battery_pose = placement("battery")
    bmp_pose = placement("controller")
    cell_length, diameter = e["battery_cell_mm"]
    insulation = e["battery_insulation_space_mm"]
    bw, bl = e["battery_hatch_mm"]
    hw, hl = e["battery_opening_mm"]
    bh = diameter+insulation
    battery = battery_pose*Pos(0,0,floor+insulation+diameter/2)*Rot(Y=90)*Cylinder(diameter/2,cell_length)
    deck_z, deck_top = deck.bounding_box().min.Z, deck.bounding_box().max.Z
    # Upward removal and reserved access for unselected metal contacts.
    removal = battery_pose*box_at(0, 0, hw, hl, floor, deck_top+diameter)
    # The hatch is wider than the dummy cell to allow access at both ends.
    hatch = battery_pose*box_at(0, 0, bw, bl, deck_z-1, deck_top+1)
    lip = trial['lid_recess_margin_mm']
    gap = trial['lid_side_clearance_mm']
    thickness = trial['lid_thickness_mm']
    if not 0 < gap < lip or not 0 < thickness < deck_top-deck_z:
        raise ValueError('invalid trial lid dimensions')
    rw, rl = bw+2*lip, bl+2*lip
    web_check = battery_pose*box_at(0, 0, rw+2*web, rl+2*web, deck_z, deck_top)
    if abs(volume_intersection(deck, web_check)-web_check.volume) > 1e-5:
        raise ValueError("battery access lacks plate web")
    w, length, thick = e["bmp_board_mm"]
    top = pcb_bottom-e["controller"]["header_gap"]
    low = top-thick
    board = bmp_pose*box_at(0, length/2, w, length, low, top)
    above = bmp_pose*box_at(0, length/2, w, length, top,
                   top+e["bmp_top_protrusion_mm"])
    uw, ul, uh = e["usb_receptacle_mm"]
    components = bmp_pose*box_at(0, (length+ul)/2, w, length-ul,
                        low-e["bmp_bottom_protrusion_mm"], low)
    receptacle = bmp_pose*box_at(0, ul/2-e["usb_receptacle_overhang_mm"], uw, ul, low-uh, low)
    hx, hy, hw, hl_row = e["bmp_header_row_mm"]
    headers = [bmp_pose*box_at(x, hy, hw, hl_row, top, pcb_bottom) for x in (-hx, hx)]
    aw, al, ah = e["usb_access_mm"]
    usb_center_z = low-uh/2
    access = bmp_pose*box_at(0, -al/2, aw, al, usb_center_z-ah/2, usb_center_z+ah/2)
    socket_groups = [socket_envelopes(key, pcb_bottom, e) for key in keys]
    sockets = [part for group in socket_groups for part in group]
    for i, group in enumerate(socket_groups):
        for item in group:
            empty(item, bottom, "socket meets case")
            if unit is not None:
                empty(item, unit, "socket meets sensor unit")
                empty(item, sphere, "socket meets ball")
            for other in socket_groups[i+1:]:
                for obstacle in other:
                    empty(item, obstacle, "socket envelopes overlap")
    mx = [switch_box(key, e["mx_body_width_mm"], pcb_top, deck.bounding_box().min.Z) for key in keys]
    top_pins = []
    for x in (-hx, hx):
        for i in range(-6, 7):
            y = hy+i*2.54
            pad = bmp_pose*box_at(x, y, 2.2, 2.2, pcb_bottom, pcb_top)
            if (pad-pcb).volume > 1e-6:
                raise ValueError("header pad outside PCB envelope")
            pin = bmp_pose*box_at(x, y, 2.2, 2.2, pcb_top,
                         pcb_top+e["top_pin_projection_mm"])
            for body in mx:
                empty(pin, body, "top header pin meets MX body")
            projection = e["top_pin_projection_mm"]
            top_pins.append(bmp_pose*Pos(x, -y, pcb_top+projection/2)*Cylinder(.15, projection))
    controller = [board, above, components, receptacle, *headers]
    obstacles = [*sockets, *mx, deck, pcb]
    if unit is not None:
        obstacles.extend([unit, sphere])
    for item in [battery, *controller]:
        if abs(volume_intersection(item, cavity)-item.volume) > max(1e-5, item.volume*1e-7):
            raise ValueError("electronic component outside case cavity")
        for obstacle in [bottom, *obstacles]:
            empty(item, obstacle, "electronic component collision")
    for item in controller:
        empty(item, battery, "controller meets battery")
        empty(item, removal, "controller obstructs battery removal")
    for obstacle in [*sockets, *mx, pcb, wall_shape, *top_pins]:
        empty(removal, obstacle, "battery removal obstructed")
    if unit is not None:
        empty(removal, unit, "battery removal meets sensor unit")
        empty(removal, sphere, "battery removal meets ball")
    for obstacle in [*obstacles, battery, board, above, components, *headers]:
        empty(access, obstacle, "USB insertion obstructed")
    if access.bounding_box().min.Z <= floor:
        raise ValueError("USB access meets floor")
    usb_cut_volume = volume_intersection(bottom, access)
    if usb_cut_volume <= 0:
        raise ValueError("USB access does not reach wall")
    check_usb_exit(outside, bmp_pose, aw, al, usb_center_z-ah/2, usb_center_z+ah/2)
    hatch_cut_volume = volume_intersection(deck, hatch)
    if abs(hatch_cut_volume-bw*bl*(deck_top-deck_z)) > 1e-5:
        raise ValueError("battery access opening incomplete")
    revised_deck = deck-hatch
    recess = battery_pose*box_at(0, 0, rw, rl, deck_top-thickness, deck_top+1)
    recess_volume = volume_intersection(revised_deck, recess)
    revised_deck -= recess
    lid = battery_pose*box_at(0, 0, rw-2*gap, rl-2*gap, deck_top-thickness, deck_top)
    empty(lid, revised_deck, 'trial lid intersects plate')
    empty(lid, battery, "battery meets trial lid")
    empty(removal, revised_deck, "battery removal meets plate")
    revised = bottom-access
    # Two pairs of ribs locate the AA dummy cell laterally.
    cradle_added = 0
    for x in (-cell_length/4,cell_length/4):
        for y in (-(hl+web)/2,(hl+web)/2):
            rib = battery_pose*box_at(x,y,2*web,web,floor-.2,floor+insulation+diameter/2)
            for obstacle in [removal,*controller,*obstacles]:
                empty(rib,obstacle,"battery cradle rib obstructed")
            if (rib-outside).volume > 1e-6:
                raise ValueError("battery cradle outside case")
            cradle_added += rib.volume-volume_intersection(revised,rib)
            revised += rib
    references = {"pcb": pcb, "battery": battery,
                  "bmp": Compound(children=[board, components, receptacle, *headers]),
                  "sockets": Compound(children=sockets), "usb-access": access,
                  "switches": Compound(children=mx), "top-pins": Compound(children=top_pins),
                  "hatch": battery_pose*box_at(0, 0, bw, bl, deck_z, deck_top),
                  "lid": lid}
    return revised, revised_deck, references, removal, {
        "header_count": 26, "top_pin_conflicts": 0,
        "battery_lid_gap_mm": round(deck_top-thickness-floor-bh, 6),
        "battery_cradle_added_mm3": cradle_added,
        "usb_opening_volume_mm3": usb_cut_volume,
        "battery_opening_volume_mm3": hatch_cut_volume,
        "battery_lid_recess_volume_mm3": recess_volume,
        "cell_removal_verified": False,  # dummy cell only; actual contacts and extraction are untested
        "nominal_clearance_pass": True
    }


def trial_fastening(side, axis, keys, trial, bottom, deck, refs, outside, floor, pcb_bottom, pcb_top, height, key_height, s, unit, sphere):
    """Four provisional top screws, checked against the real clearance models."""
    pilot = trial["screw_pilot_mm"]
    depth = trial["screw_pilot_depth_mm"]
    clearance = trial["screw_clearance_mm"]
    head_diameter = trial["screw_head_diameter_mm"]
    # The post supports the screw head through the deck and preserves the web.
    diameter = max(head_diameter, clearance+2*s.web)
    board_clearance = diameter+2*trial["pcb_boss_radial_clearance_mm"]
    if not 0 < pilot < clearance < head_diameter <= diameter < board_clearance or not 0 < depth < height-s.thickness-floor:
        raise ValueError("invalid trial fastener dimensions")
    deck_z = height-s.thickness
    pcb = refs["pcb"]
    # Head access is deliberately checked through the full keycap height.
    caps = [Pos(k.x,-k.y,height+key_height/2)*Rot(Z=-k.angle)*Box(k.width,k.height,key_height) for k in keys]
    obstacles = [refs[k] for k in ("battery","bmp","sockets","usb-access","switches","top-pins")]
    if unit is not None:
        obstacles += [unit,sphere]
    for x,y in trial["fastener_xy_mm"]:
        x = x if side == "right" else axis-x
        def cylinder(d, low, high):
            return Pos(x,-y,(low+high)/2)*Cylinder(d/2,high-low)
        boss = cylinder(diameter,floor-.2,deck_z)
        if (boss-outside).volume > 1e-6:
            raise ValueError("trial boss outside enclosure")
        for obstacle in obstacles:
            empty(boss,obstacle,"trial boss meets component")
        head = cylinder(head_diameter,deck_z,height+key_height)
        for obstacle in [*caps,refs["lid"],refs["hatch"]]:
            empty(head,obstacle,"trial screw head or access obstructed")
        # Full plate material around the screw, including the head seat.
        seat = cylinder(head_diameter,deck_z,height)
        if abs(volume_intersection(seat,deck)-seat.volume) > 1e-5:
            raise ValueError("trial screw lacks plate seat")
        bottom += boss
        bottom -= cylinder(pilot,deck_z-depth,deck_z+1)
        deck -= cylinder(clearance,deck_z-1,height+1)
        pcb -= cylinder(board_clearance,pcb_bottom-1,pcb_top+1)
    for shape in (bottom,deck,pcb):
        check_solid(shape,None,s)
    empty(bottom,deck,"trial bottom and deck overlap")
    empty(bottom,pcb,"trial boss meets PCB envelope")
    refs["pcb"] = pcb
    return bottom,deck


def fit_board(pcb, keys, pins, trial, pcb_bottom, pcb_top, s):
    """Non-electrical, loose-fit positioning template. Not a PCB footprint."""
    board = pcb
    for key in keys:
        board -= switch_box(key,trial["fit_board_switch_clearance_mm"],pcb_bottom-1,pcb_top+1)
    for pin in pins.solids():
        center = pin.center()
        board -= Pos(center.X,center.Y,(pcb_bottom+pcb_top)/2)*Cylinder(
            trial["fit_board_pin_clearance_mm"]/2,pcb_top-pcb_bottom+2)
    return check_solid(board,None,s)


def trial_controls(side, axis, trial, bottom, deck, refs, outside, cavity, floor, pcb_bottom, pcb_top, s, sphere=None, sensor_window=None):
    """Check the switch opening and FPC entry envelopes."""
    x = trial["power_switch_x_mm"]
    if side == "left":
        x = axis-x
    y = trial["power_switch_body_y_mm"]
    w, depth, height = trial["power_switch_body_mm"]
    body = box_at(x, y+depth/2, w, depth, pcb_bottom-height, pcb_bottom)
    # Three terminal lands, dimensions/offsets from the reference switch footprint.
    for dx in (-2.5, 0, 2.5):
        pad = box_at(x+dx, y+5.13, 1.2, 2.7, pcb_bottom, pcb_top)
        if (pad-refs["pcb"]).volume > 1e-6:
            raise ValueError("power switch pad outside PCB envelope")
    leads = box_at(x, y+5.13, 6.6, 2.7, pcb_bottom-.3, pcb_bottom)
    aw, ah = trial["power_switch_access_mm"]
    access = box_at(x, y-5, aw, 10, pcb_bottom-.1-ah, pcb_bottom-.1)
    actuator = box_at(x, y-1.1, 3.9, 2.2, pcb_bottom-height, pcb_bottom-height+1.7)
    obstacles = [refs[k] for k in ("battery","bmp","sockets","usb-access","switches","top-pins","pcb")]
    if sphere is not None:
        obstacles.append(sphere)
    for item in (body, leads, actuator, access):
        for obstacle in obstacles:
            empty(item, obstacle, "power switch clearance obstructed")
        empty(item, deck, "power switch meets plate")
    if access.bounding_box().min.Z <= floor:
        raise ValueError("power switch access meets floor")
    inside = access & cavity
    if inside is not None:
        empty(inside, bottom, "power switch opening cuts internal support")
    if volume_intersection(bottom, access) <= 1e-6:
        raise ValueError("power switch access does not reach wall")
    check_usb_exit(outside, Pos(x,-y,0), aw, 10, pcb_bottom-.1-ah, pcb_bottom-.1)
    bottom -= access
    for item in (body, leads, actuator, access):
        empty(item, bottom, "power switch meets case")
    check_solid(bottom, None, s)
    refs["power-switch"] = Compound(children=[body, leads, actuator])
    if side == "right":
        x, y = trial["fpc_connector_xy_mm"]
        w, depth, height = trial["fpc_connector_service_mm"]
        service = box_at(x, y, w, depth, pcb_top, pcb_top+height)
        mount = box_at(x, y, w, depth, pcb_bottom, pcb_top)
        if (mount-refs["pcb"]).volume > 1e-6:
            raise ValueError("FPC connector outside PCB envelope")
        # Only the straight entry to the existing sensor-side window is reserved.
        width, length = trial["fpc_entry_mm"]
        start = y+depth/2
        end = start+length
        entry = box_at(x, start+length/2, width, length, pcb_top, pcb_top+height)
        # Check the entire tip against the real through-cut, not independent
        # clearances on either side of a gap. No claim about the bent FPC.
        z = (pcb_bottom+pcb_top)/2
        edge = Edge.make_line((x-width/2, -end, z), (x+width/2, -end, z))
        contact = edge & sensor_window
        if not contact or sum(segment.length for segment in contact.edges()) < width-1e-6:
            raise ValueError("FPC straight entry does not reach sensor window")
        for item in (service, entry):
            for obstacle in [bottom, deck, *obstacles]:
                empty(item, obstacle, "FPC connector or entry obstructed")
        refs["fpc-entry"] = Compound(children=[service, entry])
    return bottom


def models(design=ROOT/"design", include_references=False, shape=None):
    data = default_shape(design) if shape is None else shape
    parts, diameter = validate_shape(data, design)
    d = shape_dimensions(data["dimensions"], design)
    s = settings(design)
    orbit = read_yaml(design/"orbit40-test.yaml")
    g = geometry(orbit, d)
    h = d["height"]
    floor = orbit["sensor_case_floor_mm"]
    if diameter != orbit["ball_diameter_mm"]:
        raise ValueError("C4 requires a 40 mm ball")
    ball = next(p for p in parts if p.kind == "ball")
    sphere = Pos(ball.x, -ball.y, g["ball_center_z"])*Sphere(diameter/2)
    unit = Pos(ball.x, -ball.y, 0)*integrated_holder(orbit, g, s)
    deck_z = h-s.thickness
    electrical = read_yaml(design/"electronics.yaml")
    e = {**electrical["c4_placement"], **electronics_placement(data, design)}
    case = read_yaml(design/"case.yaml")
    axis = case["mirror_axis_mm"]
    trial = case["mechanical_trial"]
    wall = d["wall"]
    if d["key"] < 7:
        raise ValueError("keycap envelope meets plate")
    pcb_top = h-e["pcb_top_below_plate_mm"]
    pcb_bottom = pcb_top-e["pcb_thickness_mm"]
    # Clearance follows the actual section. The deck allows upward ball removal.
    def section_bounds(lo,hi):
        section = unit & Pos(ball.x,-ball.y,(lo+hi)/2)*Box(100,100,hi-lo)
        if section is None or section.volume <= 1e-6:
            return None
        bb = section.bounding_box()
        return (bb.min.X-ball.x-.5,bb.max.X-ball.x+.5,
                bb.min.Y+ball.y-.5,bb.max.Y+ball.y+.5)
    deck_bounds = section_bounds(deck_z,h)
    pcb_bounds = section_bounds(pcb_bottom,pcb_top)
    distance = max(0, g["ball_center_z"]-pcb_top, pcb_bottom-g["ball_center_z"])
    pcb_radius = sqrt(max(0,(diameter/2)**2-distance**2))+.5
    deck_cut = window(ball, diameter/2+.5, deck_bounds, deck_z-1, h+1, s.web)
    pcb_cut = window(ball, pcb_radius, pcb_bounds, pcb_bottom, pcb_top, s.web)
    slab = Pos(ball.x, -ball.y, (pcb_top+pcb_bottom)/2)*Box(100, 100, pcb_top-pcb_bottom)
    for object_ in (unit, sphere):
        if ((object_ & slab) - pcb_cut).volume > 1e-6:
            raise ValueError("PCB keepout does not cover the ball or sensor")

    result = {}
    report = {"status": "non-electrical mechanical fit trial; not release-ready",
              "case_height_mm": h, "floor_mm": floor, "nominal_wall_mm": wall,
              "plate_mm": s.thickness, "ball_center_z_mm": g["ball_center_z"],
              "sensor_tilt_deg": orbit["sensor_tilt_deg"],
              "right_pcb_keepout": {"center_xy_mm": [ball.x, -ball.y],
                                    "z_mm": [pcb_bottom, pcb_top],
                                    "circle_radius_mm": pcb_radius,
                                    "rectangle_relative_xy_mm": pcb_bounds},
              "placement_assumptions_mm": e,
              "final_fit_verified": False,
              "mechanical_trial": trial,
              "unresolved": ["actual PCB and component dimensions", "battery and BMP Boost mounting",
                             "dummy-cell fit, terminal retention and insulation",
                             "USB/FPC routing", "antenna keepout and RF performance", "case fasteners", "ball retention",
                             "printability and physical tests"]}
    plan = case_plan(parts, axis, d, e, case, manual_outlines(data))
    report["minimum_wall_mm"] = plan["minimum_wall_mm"]
    for side in ("left", "right"):
        def polygon(name):
            p = plan[name] if side == "right" else mirror(plan[name], axis)
            return list(p.exterior.coords)[:-1]

        outer, inner, pcb_outline = (polygon(name) for name in ("outer", "inner", "pcb"))
        keys = [p for p in parts if p.side == side and p.kind != "ball"]
        expanded = [replace(p, width=s.cutout+s.web, height=s.cutout+s.web) for p in keys]
        if any(overlaps(a, b) for a, b in combinations(expanded, 2)):
            raise ValueError("switch holes too close")
        deck = prism(outer, deck_z, s.thickness)
        perimeter = [[x, -y] for x, y in outer]
        floor_shape = prism(outer, 0, floor)
        outside = prism(outer, 0, deck_z)
        cavity = prism(inner, floor, deck_z-floor+1)
        pcb = prism(pcb_outline, pcb_bottom, pcb_top-pcb_bottom)
        # Reserve the upward cell removal envelope.
        p = e["battery"]
        bx, angle = (p["x"], p["angle"]) if side == "right" else (axis-p["x"], -p["angle"])
        pose = Pos(bx, -p["y"], 0)*Rot(Z=-angle)
        bw, bl = e["battery_hatch_mm"]
        hw, hl = e["battery_opening_mm"]
        notch = pose*box_at(0, 0, hw, hl, pcb_bottom-1, pcb_top+1)
        for key in keys:
            empty(notch, switch_box(key, e["mx_body_width_mm"], pcb_bottom, pcb_top), "battery opening meets MX envelope")
        pcb -= notch
        if side == "right":
            pcb -= pcb_cut
        check_solid(pcb, None, s)
        wall_shape = outside-cavity-floor_shape
        empty(pcb, wall_shape, "PCB meets case wall")
        bottom = outside - cavity
        expected = outside.volume-volume_intersection(outside, cavity)
        for p in keys:
            cut = switch_box(p, s.cutout, deck_z-1, h+1)
            if abs(volume_intersection(deck, cut)-s.cutout**2*s.thickness) > 1e-5:
                raise ValueError("switch hole outside deck")
            deck -= cut
            # Conservative MX body envelope, not a verified socket footprint.
            body = switch_box(p, e["mx_body_width_mm"], pcb_top, deck_z)
            for component in [body, *socket_envelopes(p, pcb_bottom, e)]:
                empty(bottom-floor_shape, component, "MX envelope meets case wall")
                if side == "right":
                    empty(unit, component, "MX envelope meets sensor unit")
            if side == "right":
                empty(pcb_cut, switch_box(p, e["mx_body_width_mm"], pcb_bottom, pcb_top), "PCB keepout meets MX envelope")
                empty(deck_cut, switch_box(p, s.cutout+2*s.web, deck_z-1, h+1),
                      "insufficient web near trackball window")
        expected_deck = plan["outer"].area*s.thickness-len(keys)*s.cutout**2*s.thickness
        if side == "right":
            expected_deck -= volume_intersection(deck, deck_cut)
            deck -= deck_cut
            empty(deck, unit, "sensor intersects deck")
            empty(deck, sphere, "ball intersects deck")
            empty(bottom-floor_shape, unit, "unit intersects case wall")
            overlap = volume_intersection(bottom, unit)
            if overlap <= 0 or abs(overlap-volume_intersection(floor_shape, unit)) > 1e-5:
                raise ValueError("unexpected floor/unit overlap")
            expected += unit.volume-overlap
            bottom += unit
            empty(bottom, sphere, "ball intersects bottom")
        check_solid(deck, expected_deck, s)
        check_solid(bottom, expected, s)
        bottom, deck, references, removal, placement = electronics(
            side, axis, keys, e, pcb, pcb_bottom, pcb_top, floor,
            bottom, deck, wall_shape, cavity, outside, s.web, trial, sphere if side == "right" else None,
            unit if side == "right" else None)
        expected += placement["battery_cradle_added_mm3"]-placement["usb_opening_volume_mm3"]
        check_solid(bottom, expected, s)
        check_solid(deck, expected_deck-placement["battery_opening_volume_mm3"]-placement["battery_lid_recess_volume_mm3"], s)
        empty(deck, bottom, "top and bottom overlap")
        bottom, deck = trial_fastening(side, axis, keys, trial, bottom, deck, references, outside, floor, pcb_bottom, pcb_top, h, d["key"], s,
                                       unit if side == "right" else None, sphere if side == "right" else None)
        bottom = trial_controls(side, axis, trial, bottom, deck, references, outside, cavity, floor, pcb_bottom, pcb_top, s,
                                sphere if side == "right" else None, pcb_cut if side == "right" else None)
        lid = references.pop("lid")
        lid_width = bw+2*(trial["lid_recess_margin_mm"]-trial["lid_side_clearance_mm"])
        lid_length = bl+2*(trial["lid_recess_margin_mm"]-trial["lid_side_clearance_mm"])
        result[f"c4-{side}-lid"] = check_solid(lid, lid_width*lid_length*trial["lid_thickness_mm"], s)
        caps = Compound(children=[
            Pos(key.x, -key.y, h+d["key"]-3.5)*Rot(Z=-key.angle)*Box(key.width, key.height, 7)
            for key in keys
        ])
        # Recheck service paths after all ribs, bosses and openings exist.
        # The lid is removed during the straight upward cell-access check.
        for obstacle in (bottom, deck, references["pcb"], caps, references["power-switch"]):
            empty(removal, obstacle, "final battery removal path obstructed")
        if side == "right":
            empty(removal, references["fpc-entry"], "battery removal meets FPC entry")
        for obstacle in (bottom, deck, lid, caps, references["pcb"], references["power-switch"]):
            empty(references["usb-access"], obstacle, "final USB insertion path obstructed")
        lid_lift = pose*box_at(0, 0, lid_width, lid_length, h-trial["lid_thickness_mm"], h+d["key"])
        empty(lid_lift, caps, "lid removal meets keycaps")
        if include_references:
            result[f"c4-{side}-fit-board"] = fit_board(references["pcb"], keys, references["top-pins"], trial, pcb_bottom, pcb_top, s)
            references["caps"] = caps
            for name, shape in references.items():
                result[f"c4-{side}-ref-{name}"] = shape
            if side == "right":
                result["c4-right-ref-ball"] = sphere
        result[f"c4-{side}-plate"] = deck
        result[f"c4-{side}-bottom"] = bottom
        bb = deck.bounding_box()
        report[side] = {"switch_count": len(keys), "size_mm": [bb.size.X, bb.size.Y, h],
                        "outer_xy_mm": perimeter, "outer_area_mm2": plan["outer"].area,
                        "placement": placement}
    return result, report


def generate(data, output):
    with fresh_output(output) as staged:
        _generate(data, staged)


def _generate(data, output):
    data = normalize_shape(data, ROOT/"design")
    shapes, report = models(include_references=True, shape=data)
    left = shapes["c4-left-plate"].bounding_box()
    right = shapes["c4-right-plate"].bounding_box()
    standard_gap = default_shape(ROOT/"design")["dimensions"]["gap"]
    lo, hi, _ = dimension_spec(ROOT/"design")["gap"]
    shift = left.max.X-right.min.X+min(max(standard_gap, lo), hi)
    assembly_parts = []
    for name, shape in shapes.items():
        save(shape, output/name)
        if name.endswith("-fit-board"):
            continue  # alternative temporary jig, not a second PCB in the assembly
        placed = Pos(shift if name.startswith("c4-right-") else 0, 0, 0)*shape
        placed.label = name
        assembly_parts.append(placed)
    assembly = Compound(label="C4 clearance assembly", children=assembly_parts)
    if not export_step(assembly, output/"c4-clearance-assembly.step"):
        raise RuntimeError("C4 assembly STEP export failed")
    (output/"keyboard-shape.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    # Bind the input and every CAD file to this run, before publishing anything.
    report["asset_sha256"] = {}
    for path in sorted(output.iterdir()):
        with path.open("rb") as stream:
            report["asset_sha256"][path.name] = file_digest(stream, "sha256").hexdigest()
    (output/"integration-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="common keyboard-shape.json (defaults to C4)")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/c4-integration")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8")) if args.input else default_shape(ROOT/"design")
    generate(data, args.output)


if __name__ == "__main__":
    main()
