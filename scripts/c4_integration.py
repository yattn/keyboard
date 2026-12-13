"""C4 mechanical fit-test CAD."""
import argparse
import json
from dataclasses import replace
from hashlib import file_digest
from itertools import combinations
from math import cos, hypot, pi, radians, sqrt
from pathlib import Path

from build123d import Box, Compound, Cylinder, Edge, Face, Pos, Rot, Sphere, Wire, export_step, extrude

from scripts.enclosure import cup_and_sensor, cylinder, detent, shell_blank
from scripts.candidate import default_shape, dimension_spec, electronics_placement, normalize_shape, validate_shape, shape_dimensions, manual_outlines
from scripts.layout import ROOT, dpad_projection, overlaps, read_yaml
from scripts.cad_output import design_hashes, fresh_output
from scripts.c4_latch import coupon, fasten, removal_poses
from scripts.aa_hatch_trial import models as aa_models
from scripts.c4_aa import install as install_aa, placed as place_aa
from scripts.c4_seats import board_seats
from scripts.case_outline import case_plan, mirror
from scripts.orbit_sensor import integrated_holder
from scripts.orbit_support import geometry
from scripts.plate import check_solid, empty, save, settings, volume_intersection
from scripts.c4_dpad import MountedDpad, proposed_shape


def prism(points, z, height):
    face = Face(Wire.make_polygon([(x, y, z) for x, y in points], close=True))
    return extrude(face, amount=height, dir=(0, 0, 1))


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


def battery_bay(pose, e, trial, web, floor, outside, bottom, battery, obstacles):
    """Continuous, bottom-facing shoulder and cell restraints, integral with the shell."""
    bw, bl = e["battery_hatch_mm"]
    hw, hl = e["battery_opening_mm"]
    length, diameter = e["battery_cell_mm"]
    insulation = e["battery_insulation_space_mm"]
    lip, gap, thick = (trial[k] for k in ("lid_recess_margin_mm","lid_side_clearance_mm","lid_thickness_mm"))
    if not 0 < gap < lip or not 0 < thick <= floor or hw <= length or hl <= diameter:
        raise ValueError("invalid bottom battery door dimensions")
    rw, rl = bw+2*lip, bl+2*lip
    def local(w, l, lo, hi):
        return box_at(0, 0, w, l, lo, hi)
    door = local(rw-2*gap, rl-2*gap, 0, thick)
    frame = local(rw+2*web, rl+2*web, 0, thick+web)
    if abs(frame.volume-volume_intersection(pose*frame,outside)) > 1e-5:
        raise ValueError("battery door frame outside case")
    removal = local(hw, hl, -diameter, floor+insulation+diameter)
    frame -= removal
    # Two transverse pairs restrict roll; end stops leave the specified contact allowance.
    for x in (-length/4, length/4):
        for y in (-(hl+web)/2, (hl+web)/2):
            frame += box_at(x,y,2*web,web,thick, floor+insulation+diameter/2)
    for x in (-(hw+web)/2, (hw+web)/2):
        frame += box_at(x,0,web,hl,thick, floor+insulation+diameter/2)
    pin, socket, r, _, lateral = detent(trial, web)
    hatch = local(rw,rl,-.1,thick)
    bottom += pose*frame
    bottom -= pose*removal
    bottom -= pose*hatch
    for x in (-(hw/2+r+gap), hw/2+r+gap):
        if abs(x)+trial["clip_shank_radius_mm"]+gap > rw/2-gap:
            raise ValueError("battery door too short for printed clips")
        loc = Pos(x,0,thick)
        # Clear the previously solid lip behind the socket bore, retain its outer wall.
        bottom -= pose*Pos(x,0,0)*cylinder(r-.2, -.1, thick+web+.1)
        bottom += pose*loc*socket
        door += loc*pin
    # A blind fingernail scoop spans one end, exposing the door's edge without
    # a through-hole into the battery cavity; the shoulder is continuous above.
    grip = Pos(-rw/2, 0, 0)*Sphere(2*web)
    grip &= local(rw+4*web, rl, -.1, thick*.6)
    bottom -= pose*grip
    door -= grip
    door = pose*door
    empty(pose*removal, bottom, "integral bay obstructs downward battery exchange")
    empty(door,bottom,"battery door intersects shell when clipped")
    # All pre-existing shell faces were already checked. Only components
    # reaching the added bay can acquire a new collision.
    envelope = pose*local(rw+2*web,rl+2*web,0,max(floor+insulation+diameter/2,thick+trial["clip_length_mm"]+gap+web))
    for item in [battery, *obstacles]:
        if not volume_intersection(envelope,item):
            continue
        empty(door, item, "battery door clips meet component")
        empty(bottom, item, "integral battery frame meets component")
    return bottom, door, pose*removal, pose*local(hw,hl,0,floor), {
        "battery_lid_gap_mm": round(floor+insulation-thick, 6),
        "battery_opening_mm": [hw,hl],
        "battery_exchange_direction": "-Z", "printed_door_clips": 2,
        "cell_removal_verified": False, "dummy_exchange_sweep_clear": True,
        "clip_required_lateral_motion_mm": round(lateral,6),
        "clip_guide_clear_when_compressed": True,
    }


def electronics(side, axis, keys, e, pcb, pcb_bottom, pcb_top, floor,
                bottom, deck, wall_shape, cavity, outside, web, trial, sphere=None, unit=None, aa=None):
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
    hw, hl = e["battery_opening_mm"]
    battery = battery_pose*Pos(0,0,floor+insulation+diameter/2)*Rot(Y=90)*Cylinder(diameter/2,cell_length)
    removal = battery_pose*box_at(0, 0, hw, hl, -diameter, floor+insulation+diameter)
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
    if aa:
        revised, lid, bay = install_aa(*aa, side, battery_pose, floor, outside,
                                      bottom-access, battery, removal,
                                      [wall_shape, *controller, *obstacles])
        hatch = battery_pose*box_at(0, 0, *e["battery_opening_mm"], 0, floor)
    else:
        revised, lid, removal, hatch, bay = battery_bay(battery_pose, e, trial, web, floor,
                outside, bottom-access, battery, [*controller, *sockets, *mx, pcb])
    references = {"pcb": pcb, "battery": battery,
                  "bmp": Compound(children=[board, components, receptacle, *headers]),
                  "sockets": Compound(children=sockets), "usb-access": access,
                  "switches": Compound(children=mx), "top-pins": Compound(children=top_pins),
                  "hatch": hatch, "lid": lid}
    return revised, deck, references, removal, {
        "header_count": 26, "top_pin_conflicts": 0, **bay,
        "usb_opening_volume_mm3": usb_cut_volume,
        "nominal_clearance_pass": True
    }


def fit_board(pcb, keys, pins, notch, trial, pcb_bottom, pcb_top, s):
    """Non-electrical, loose-fit positioning template. Not a PCB footprint."""
    board = pcb
    for key in keys:
        cut = switch_box(key,trial["fit_board_switch_clearance_mm"],pcb_bottom-1,pcb_top+1)
        # The printed jig openings are larger than the electrical MX bodies.
        if cut.distance_to(notch) < s.web-1e-6:
            raise ValueError(f"{key.id}: insufficient fit-board web at battery notch")
        board -= cut
    for pin in pins.solids():
        center = pin.center()
        board -= Pos(center.X,center.Y,(pcb_bottom+pcb_top)/2)*Cylinder(
            trial["fit_board_pin_clearance_mm"]/2,pcb_top-pcb_bottom+2)
    return board


def trial_controls(side, axis, trial, bottom, deck, board, refs, outside, cavity, floor, pcb_bottom, pcb_top, s, sphere=None, sensor_window=None):
    """Extend rear switch access to the bottom seam and check FPC entry."""
    x = trial["power_switch_x_mm"]
    if side == "left":
        x = axis-x
    y = trial["power_switch_body_y_mm"]
    w, depth, height = trial["power_switch_body_mm"]
    pin_y = y+depth/2
    body = box_at(x, pin_y, w, depth, pcb_bottom-height, pcb_bottom)
    # Use the manufacturer's PCB pattern. Verify the actual jig after all MX
    # and socket clearances; a pad on the uncut PCB alone is insufficient.
    near, far = trial["power_switch_pad_y_mm"]
    pad_y = pin_y+(near+far)/2
    for dx in (-2.5, 0, 2.5):
        pad = box_at(x+dx, pad_y, 1.2, far-near, pcb_bottom, pcb_top)
        if (pad-board).volume > 1e-6:
            raise ValueError("power switch pad outside supported board")
    leads = box_at(x, pad_y, 6.6, far-near, pcb_bottom-.3, pcb_bottom)
    pitch, diameter, peg, projection = trial["power_switch_locators_mm"]
    locators = []
    for dx in (-pitch/2,pitch/2):
        place = Pos(x+dx,-pin_y,0)
        land = place*cylinder(diameter/2+s.web, pcb_bottom, pcb_top)
        if (land-board).volume > 1e-6:
            raise ValueError("power switch locator lacks board support")
        hole = place*cylinder(diameter/2, pcb_bottom-1, pcb_top+1)
        board -= hole
        refs["pcb"] -= hole
        locators.append(place*cylinder(peg/2, pcb_bottom, pcb_bottom+projection))
    aw = trial["power_switch_access_width_mm"]
    access = box_at(x, y-5, aw, 10, floor-.1, pcb_bottom-.1)
    actuator = box_at(x, y-1.1, 3.9, 2.2, pcb_bottom-height, pcb_bottom-height+1.7)
    obstacles = [refs[k] for k in ("battery","bmp","sockets","usb-access","switches","top-pins","pcb")]
    if sphere is not None:
        obstacles.append(sphere)
    for item in (body, leads, actuator, access, *locators):
        for obstacle in obstacles:
            empty(item, obstacle, "power switch clearance obstructed")
        empty(item, deck, "power switch meets plate")
    inside = access & cavity
    if inside is not None:
        empty(inside, bottom, "power switch opening cuts internal support")
    if volume_intersection(bottom, access) <= 1e-6:
        raise ValueError("power switch access does not reach wall")
    check_usb_exit(outside, Pos(x,-y,0), aw, 10, floor, pcb_bottom-.1)
    bottom -= box_at(x, y-5, aw, 10, floor, pcb_bottom-.1)
    for item in (body, leads, actuator):
        empty(item, bottom, "power switch meets case")
    check_solid(bottom, None, s)
    refs["power-switch"] = Compound(children=[body, leads, actuator, *locators])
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
        # The full tip, not only its centre, must meet the actual board cutout.
        z = (pcb_bottom+pcb_top)/2
        edge = Edge.make_line((x-width/2, -end, z), (x+width/2, -end, z))
        contact = edge & sensor_window
        if not contact or sum(segment.length for segment in contact.edges()) < width-1e-6:
            raise ValueError("FPC straight entry does not reach sensor window")
        for item in (service, entry):
            for obstacle in [bottom, deck, *obstacles]:
                empty(item, obstacle, "FPC connector or entry obstructed")
        refs["fpc-entry"] = Compound(children=[service, entry])
    return bottom, check_solid(board,None,s)


def vertical_exit(part, distance):
    """Exact straight sweep of an upright prismatic envelope (no tilt or flex)."""
    for solid in part.solids():
        roof = max((face for face in solid.faces() if face.normal_at().Z > 1-1e-7),
                   key=lambda face: face.area)
        height = solid.bounding_box().size.Z
        if abs(roof.area*height-solid.volume) > 1e-6:
            raise ValueError("vertical sweep expects prismatic envelopes")
        yield extrude(roof,amount=height+distance,dir=(0,0,-1))


def models(design=ROOT/"design", include_references=False, shape=None, *, dpad=False):
    data = shape if shape is not None else (proposed_shape(design) if dpad else default_shape(design))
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
    ball_pose = Pos(ball.x, -ball.y, 0)
    holder = integrated_holder(orbit, g, s)
    deck_z = h-s.thickness
    case = read_yaml(design/"case.yaml")
    axis = case["mirror_axis_mm"]
    trial = case["mechanical_trial"]
    if dpad:
        trial["latch_pocket_y_mm"][0] = case["dpad_fixed_hook_y_mm"]
    unit, cover, sensor_service, stop, cup = cup_and_sensor(
        orbit, g, holder, deck_z, h, s.web, trial["bottom_wall_gap_mm"], empty)
    unit = ball_pose*unit
    holder = ball_pose*holder
    cover = [ball_pose*shape for shape in cover]
    sensor_service = [ball_pose*shape for shape in sensor_service]
    electrical = read_yaml(design/"electronics.yaml")
    e = {**electrical["c4_placement"], **electronics_placement(data)}
    wall = d["wall"]
    pocket_depth = trial["latch_pocket_depth_mm"]
    if pocket_depth <= 0 or wall < pocket_depth+s.web-1e-6:
        raise ValueError("perimeter latch requires a blind pocket and minimum outer web")
    if d["key"] < 7:
        raise ValueError("keycap envelope meets plate")
    pcb_top = h-e["pcb_top_below_plate_mm"]
    pcb_bottom = pcb_top-e["pcb_thickness_mm"]
    # Clearance follows the actual section. The deck allows upward ball removal.
    def section_bounds(lo,hi):
        section = holder & Pos(ball.x,-ball.y,(lo+hi)/2)*Box(100,100,hi-lo)
        if section is None or section.volume <= 1e-6:
            return None
        bb = section.bounding_box()
        return (bb.min.X-ball.x-.5,bb.max.X-ball.x+.5,
                bb.min.Y+ball.y-.5,bb.max.Y+ball.y+.5)
    pcb_bounds = section_bounds(pcb_bottom,pcb_top)
    distance = max(0, g["ball_center_z"]-pcb_top, pcb_bottom-g["ball_center_z"])
    # The board clears the flared cup as well as the sphere and the angled sensor.
    pcb_radius = max(sqrt(max(0,(diameter/2)**2-distance**2)),
                     cup["rim_outer_radius_mm"]-(deck_z-pcb_top)*cup["wall_run_per_rise"])+.5
    deck_cut = window(ball, cup["circular_top_radius_mm"], None, deck_z-1, h+1, s.web)
    pcb_cut = window(ball, pcb_radius, pcb_bounds, pcb_bottom, pcb_top, s.web)
    slab = Pos(ball.x, -ball.y, (pcb_top+pcb_bottom)/2)*Box(100, 100, pcb_top-pcb_bottom)
    for object_ in (unit, sphere):
        if abs(volume_intersection(object_, slab) - volume_intersection(object_, pcb_cut)) > 1e-5:
            raise ValueError("PCB keepout does not cover the ball or sensor")

    result = {}
    status = "non-electrical mechanical fit trial; not release-ready"
    if not dpad:
        status += "; D-pad position marker only; nominal_clearance_pass excludes D-pad motion and service paths"
    report = {"status": status,
              "case_height_mm": h, "floor_mm": floor, "nominal_wall_mm": wall,
              "plate_mm": s.thickness, "ball_center_z_mm": g["ball_center_z"],
              "sensor_tilt_deg": orbit["sensor_tilt_deg"],
              "right_pcb_keepout": {"center_xy_mm": [ball.x, -ball.y],
                                    "z_mm": [pcb_bottom, pcb_top],
                                    "circle_radius_mm": pcb_radius,
                                    "rectangle_relative_xy_mm": pcb_bounds},
              "placement_assumptions_mm": e,
              "trackball_cup": cup, "final_fit_verified": False,
              "case_closure": {"type": "perimeter hook and release latch",
                               "pocket_depth_mm": pocket_depth,
                               "coupon": "B2 opposed latches; not installed on the full case",
                               "retention_force_verified": False},
              "mechanical_trial": trial,
              "unresolved": ["actual PCB and component dimensions", "battery and BMP Boost mounting",
                             "dummy-cell fit, terminal retention and insulation",
                             "USB/FPC routing", "antenna keepout and RF performance", "printed clip force and fatigue", "ball retention and cleaning",
                             "printability and physical tests",
                             "D-pad retention, yaw limits, rubber fit/return, input and electrical PCB"
                             if dpad else "D-pad retention, contacts and PCB integration"]}
    aa = aa_models(design, integrated=True) if dpad else None
    plan = case_plan(parts, axis, d, e, case, manual_outlines(data))
    report["minimum_wall_mm"] = plan["minimum_wall_mm"]  # conservative 2D chord lower bound
    report["exact_plan_wall_offset_mm"] = wall
    report["outline_chord_error_bound_mm"] = (wall+plan["inner_radius_mm"])*(1-cos(pi/20))
    report["outer_corner_radius_mm"] = wall+plan["inner_radius_mm"]
    for side in ("left", "right"):
        def polygon(name):
            p = plan[name] if side == "right" else mirror(plan[name], axis)
            return list(p.exterior.coords)[:-1]

        outer, core, pcb_outline = (polygon(name) for name in ("outer", "core", "pcb"))
        keys = [p for p in parts if p.side == side and p.kind in ("key", "thumb", "palm")]
        expanded = [replace(p, width=s.cutout+s.web, height=s.cutout+s.web) for p in keys]
        if any(overlaps(a, b) for a, b in combinations(expanded, 2)):
            raise ValueError("switch holes too close")
        inner_face, outer_face, deck = shell_blank(core, plan["inner_radius_mm"], wall, deck_z, s.thickness,
                                                   trial["outer_top_edge_radius_mm"],s.web)
        perimeter = [[x, -y] for x, y in outer]
        floor_shape = extrude(outer_face, amount=floor, dir=(0,0,1))
        outside = extrude(outer_face, amount=deck_z, dir=(0,0,1))
        uncut_deck_volume = deck.volume
        cavity = Pos(0,0,floor)*extrude(inner_face,amount=deck_z-floor+1,dir=(0,0,1))
        pcb = prism(pcb_outline, pcb_bottom, pcb_top-pcb_bottom)
        # The board notch clears the installed cell at board height.
        p = e["battery"]
        bx, angle = (p["x"], p["angle"]) if side == "right" else (axis-p["x"], -p["angle"])
        pose = Pos(bx, -p["y"], 0)*Rot(Z=-angle)
        hw, hl = aa[1]["pcb_notch_mm"] if aa else e["battery_opening_mm"]
        notch = pose*box_at(0, 0, hw, hl, pcb_bottom-1, pcb_top+1)
        for key in keys:
            empty(notch, switch_box(key, e["mx_body_width_mm"], pcb_bottom, pcb_top), "battery opening meets MX envelope")
        pcb -= notch
        pad = None
        if side == "right":
            pcb -= pcb_cut
        elif dpad:
            dp = next(p for p in parts if p.kind == "dpad")
            pad = MountedDpad(dp, read_yaml(design/"dpad-test.yaml"), h, floor, s)
            pcb -= pad.window
        check_solid(pcb, None, s)
        wall_shape = outside-cavity-floor_shape
        empty(pcb, wall_shape, "PCB meets case wall")
        lower = outside - cavity
        expected = outside.volume-volume_intersection(outside, cavity)
        for p in keys:
            cut = switch_box(p, s.cutout, deck_z-1, h+1)
            if abs(volume_intersection(deck, cut)-s.cutout**2*s.thickness) > 1e-5:
                raise ValueError("switch hole outside deck")
            deck -= cut
            # Conservative MX body envelope, not a verified socket footprint.
            body = switch_box(p, e["mx_body_width_mm"], pcb_top, deck_z)
            for component in [body, *socket_envelopes(p, pcb_bottom, e)]:
                empty(wall_shape, component, "MX envelope meets case wall")
                if side == "right":
                    empty(unit, component, "MX envelope meets sensor unit")
            if side == "right":
                empty(pcb_cut, switch_box(p, e["mx_body_width_mm"], pcb_bottom, pcb_top), "PCB keepout meets MX envelope")
                empty(deck_cut, switch_box(p, s.cutout+2*s.web, deck_z-1, h+1),
                      "insufficient web near trackball window")
        expected_deck = uncut_deck_volume-len(keys)*s.cutout**2*s.thickness
        if side == "right":
            expected_deck -= volume_intersection(deck, deck_cut)
            deck -= deck_cut
            for tool in cover:
                expected_deck -= volume_intersection(deck, tool)
                deck -= tool
                empty(deck, tool, "plate occludes the installed sensor or optical beam")
            empty(deck, unit, "sensor intersects deck")
            empty(deck, sphere, "ball intersects deck")
            empty(lower-floor_shape, unit, "unit intersects case wall")
            trim = box_at(ball.x, ball.y, 100, 100, floor, deck_z+1)
            optic = check_solid(unit & trim, None, s)
            cup["bowl_minimum_floor_mm"] -= floor
            if cup["bowl_minimum_floor_mm"] < s.web:
                raise ValueError("cup floor below minimum web")
            empty(optic, sphere, "cup intersects ball")
        check_solid(deck, expected_deck, s)
        check_solid(lower, expected, s)
        lower, deck, references, removal, placement = electronics(
            side, axis, keys, e, pcb, pcb_bottom, pcb_top, floor,
            lower, deck, wall_shape, cavity, outside, s.web, trial, sphere if side == "right" else None,
            unit if side == "right" else None, aa)
        board = fit_board(references["pcb"], keys, references["top-pins"], notch, trial, pcb_bottom, pcb_top, s)
        lower, board = trial_controls(side, axis, trial, lower, deck, board, references, outside, cavity,
                                      floor, pcb_bottom, pcb_top, s, sphere if side == "right" else None,
                                      pcb_cut if side == "right" else None)
        bb = outside.bounding_box()
        x0, x1 = bb.min.X, bb.max.X
        y0 = bb.min.Y
        def clip(lo, hi):
            return box_at((x0+x1)/2, -(y0+bb.max.Y)/2, x1-x0+2, bb.size.Y+2, lo, hi)
        inset = (plan["inner"] if side == "right" else mirror(plan["inner"], axis)).buffer(-trial["bottom_wall_gap_mm"], join_style=2)
        if inset.geom_type != "Polygon":
            raise ValueError("bottom wall clearance disconnects inner outline")
        seam = prism(list(inset.exterior.coords)[:-1], floor, deck_z-floor)
        # Above the seam, all material inside the cavity is the integral AA bay.
        bay = (lower & cavity) & seam
        floor_plate = lower & clip(-1, floor)
        bottom = floor_plate + bay if bay is not None else floor_plate
        upper = deck + ((lower & clip(floor, deck_z))-cavity)
        for low, high, footprint in board_seats(keys, floor, pcb_bottom, pcb_top, deck_z, s.web,
                                                trial["pcb_stop_gap_mm"]):
            if abs(volume_intersection(footprint, board)-footprint.volume) > 1e-5:
                raise ValueError(f"{side}: PCB support does not seat on the fit board")
            empty(high, references["switches"], f"{side}: PCB upper stop meets switch")
            empty(low, removal, f"{side}: PCB support obstructs battery exchange")
            bottom += low
            upper += high
        if side == "right":
            # The rim, lens seat and optical opening now share one datum.
            upper = (upper + optic).clean()
            for tool in cover:
                empty(upper, tool, "integral bowl obstructs sensor or optical beam")
            bottom += ball_pose*stop
        elif pad:
            upper, bottom = pad.mount(upper, bottom, board)
        upper, bottom, motion = fasten(upper, bottom, outside, side, floor, wall, trial)
        for part in (bottom, upper, references["pcb"]):
            check_solid(part, None, s)
        empty(upper,bottom,"closed floor meets upper shell")
        if aa:
            service = place_aa(aa[0]["service"], side, pose)
            empty(service, bottom, "bottom obstructs AA hatch release")
            empty(service, upper, "upper shell obstructs AA hatch release")
        moving = ("pcb","bmp","sockets","power-switch","top-pins")
        departure = {key: references[key] for key in moving}
        if side == "right":
            departure["fpc-entry"] = references["fpc-entry"]
        held = {"sensor": cover[0], "lens": cover[1]} if side == "right" else {}
        if pad:
            held.update(pad.rocker)
        for label, part in {**departure, **held}.items():
            empty(upper, part, f"upper shell meets {label}")
            empty(bottom, part, f"floor meets {label}")
        # Check the whole rigid assembly, with a prescribed latch displacement.
        for pose, stroke in removal_poses(motion):
            rigid = pose*motion["rigid"]
            head = pose*Pos(-motion["sign"]*stroke,0,0)*motion["head"]
            for label, obstacle in {"upper":upper,**departure,**held}.items():
                empty(rigid, obstacle, f"{side}: floor release path meets {label}")
                empty(head, obstacle, f"{side}: latch head release path meets {label}")
                if pad:
                    empty(pose*pad.membrane, obstacle, f"membrane release path meets {label}")
        for label, part in departure.items():
            for path in vertical_exit(part, h+1):
                empty(path, upper, f"{side}: {label} vertical exit meets upper")
                empty(path, references["switches"], f"{side}: {label} vertical exit meets switch")
                for module in held.values():
                    empty(path, module, f"{side}: {label} vertical exit meets retained part")
        placement["nominal_electronics_vertical_sweeps_clear"] = True
        placement["nominal_release_poses_clear"] = True
        lid = references.pop("lid")
        empty(lid, bottom, "battery door meets final floor or latch")
        result[f"c4-{side}-lid"] = check_solid(lid,None,s)
        caps = Compound(children=[
            Pos(key.x, -key.y, h+d["key"]-3.5)*Rot(Z=-key.angle)*Box(key.width, key.height, 7)
            for key in keys
        ])
        # Recheck service paths after all supports and openings exist.
        # The lid is removed for the straight downward cell-access check.
        for obstacle in (bottom, upper, references["pcb"], caps, references["power-switch"]):
            empty(removal, obstacle, "final battery removal path obstructed")
        if side == "right":
            empty(removal, references["fpc-entry"], "battery removal meets FPC entry")
        for obstacle in (bottom, upper, lid, caps, references["pcb"], references["power-switch"]):
            empty(references["usb-access"], obstacle, "final USB insertion path obstructed")
        if side == "right":
            # A sphere translated upward sweeps its original lower hemisphere
            # and a cylinder above its equator; the upper end is already clear.
            swept = sphere + ball_pose*cylinder(diameter/2,g["ball_center_z"],g["ball_center_z"]+diameter)
            for obstacle in (bottom, upper, lid, caps, references["pcb"], references["power-switch"]):
                empty(swept, obstacle, "upward ball extraction obstructed")
            for tool in sensor_service:
                for obstacle in (upper, references["switches"], caps, *departure.values()):
                    empty(tool, obstacle, "lower sensor service exit obstructed")
            cup.update({"upward_ball_path_clear": True, "lower_sensor_service_path_clear": True})
        if pad:
            report["dpad"] = pad.check(upper, bottom, board, {**references, "caps": caps, "lid": lid}, removal)
            for name, part in pad.rocker.items():
                result[f"c4-left-dpad-{name}"] = part
            references["membrane"] = pad.membrane
        if include_references:
            result[f"c4-{side}-fit-board"] = board
            references["caps"] = caps
            if side == "left" and not pad:
                dp = next(p for p in parts if p.kind == "dpad")
                dd = read_yaml(design/"dpad-test.yaml")
                cap = cylinder(dd["reference_cap_diameter_mm"]/2, h, h+dpad_projection(dd))
                references["caps"] = Compound(children=[caps, Pos(dp.x,-dp.y,0)*Rot(Z=-dp.angle)*cap])
            for name, shape in references.items():
                result[f"c4-{side}-ref-{name}"] = shape
            if side == "right":
                result["c4-right-ref-ball"] = sphere
        result[f"c4-{side}-upper"] = upper
        result[f"c4-{side}-bottom"] = bottom
        bb = upper.bounding_box()
        report[side] = {"switch_count": len(keys), "size_mm": [bb.size.X, bb.size.Y, h],
                        "outer_xy_mm": perimeter, "outer_area_mm2": plan["outer"].area,
                        "exact_cad_outer_area_mm2": outer_face.area,
                        "placement": placement}
    return result, report


def generate(data, output, *, dpad=False):
    with fresh_output(output) as staged:
        _generate(data, staged, dpad)


def _generate(data, output, dpad=False):
    inputs = design_hashes(ROOT/"design")
    data = normalize_shape(data, ROOT/"design")
    shapes, report = models(include_references=True, shape=data, dpad=dpad)
    left = shapes["c4-left-upper"].bounding_box()
    right = shapes["c4-right-upper"].bounding_box()
    standard_gap = default_shape(ROOT/"design")["dimensions"]["gap"]
    lo, hi, _ = dimension_spec(ROOT/"design")["gap"]
    gap = min(max(standard_gap, lo), hi)
    shift = left.max.X-right.min.X+gap
    if dpad:
        # HW-009 requires access to each port, not simultaneous insertion.
        left_plug = shapes["c4-left-ref-usb-access"]
        right_plug = Pos(shift, 0, 0)*shapes["c4-right-ref-usb-access"]
        for name in ("upper", "bottom", "lid"):
            empty(left_plug, Pos(shift, 0, 0)*shapes[f"c4-right-{name}"], "left USB meets right case")
            empty(right_plug, shapes[f"c4-left-{name}"], "right USB meets left case")
        report["paired_usb"] = {"registered_gap_mm": gap, "individual_access_clear": True,
                                "simultaneous_overlap_mm3": volume_intersection(left_plug, right_plug)}
    assembly_parts = []
    for name, shape in shapes.items():
        save(shape, output/name)
        if name.endswith("-fit-board"):
            continue  # alternative temporary jig, not a second PCB in the assembly
        placed = Pos(shift if name.startswith("c4-right-") else 0, 0, 0)*shape
        placed.label = name
        assembly_parts.append(placed)
    for label, part in zip(("upper-roof-down", "bottom"), coupon()):
        save(part,output/f"c4-latch-coupon-b2-{label}")
    assembly = Compound(label="C4 clearance assembly", children=assembly_parts)
    if not export_step(assembly, output/"c4-clearance-assembly.step"):
        raise RuntimeError("C4 assembly STEP export failed")
    (output/"keyboard-shape.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    # Bind the input and every CAD file to this run, before publishing anything.
    report["design_sha256"] = inputs
    report["asset_sha256"] = {}
    for path in sorted(output.iterdir()):
        with path.open("rb") as stream:
            report["asset_sha256"][path.name] = file_digest(stream, "sha256").hexdigest()
    (output/"integration-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="common keyboard-shape.json (defaults to C4)")
    parser.add_argument("--dpad", action="store_true", help="integrate the unpowered D-pad with rear BMP proposal")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.input:
        data = json.loads(args.input.read_text(encoding="utf-8"))
    else:
        data = proposed_shape(ROOT/"design") if args.dpad else default_shape(ROOT/"design")
    output = args.output or ROOT/"generated"/("c4-dpad" if args.dpad else "c4-integration")
    generate(data, output, dpad=args.dpad)


if __name__ == "__main__":
    main()
