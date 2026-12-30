"""C4 AA door. Insert two tabs, then snap the single folded latch into the floor."""
from math import radians, sin, sqrt

from build123d import Axis, Cylinder, Edge, Face, Pos, Rot, Wire, chamfer, extrude

from scripts.candidate import default_shape
from scripts.c4_aa import strip, supports
from scripts.layout import number, read_yaml
from scripts.plate import block, check_solid, empty, settings, volume_intersection


def latch(d, t, gap, anchor, press=0):
    """YZ profile. Prescribe pad travel, tapering to zero at the return bend."""
    half = d["clip_width_mm"]/2
    z, r = d["bend_axis_z_mm"], d["inside_radius_mm"]
    radius = r+t
    cy = anchor+radius
    pad = anchor+t+d["pad_slot_mm"]
    edge, hook = d["catch_edge_y_mm"], d["catch_overlap_mm"]
    shoulder = t+gap
    # Intersection of the 45° lead-in with the free leg.
    tip = edge+hook
    end = edge-gap
    lead = shoulder+2*gap
    if z <= 2*t:
        raise ValueError("AA bend too low")
    run = ((tip-end)*(z-t)+t*(lead-t))/(z-2*t)
    if not (pad-press > anchor+t and pad+t < end and cy+radius < end
            and 0 < run < z-lead and half > t+gap):
        raise ValueError("invalid AA latch travel or lead-in")

    def p(y, h):
        return (-half, y, h)

    def free(y, h):
        return p(y-press*min(1, (z-h)/(z-shoulder)), h)

    # Round both the root on the lid and the crown between the legs.
    a = t/2
    start = p(anchor-a, t)
    root = p(anchor, t+a)
    crown, far = p(anchor, z), p(cy+radius, z)
    edges = [Edge.make_three_point_arc(start, p(anchor-a+a/sqrt(2), t+a-a/sqrt(2)), root),
             Edge.make_line(root, crown),
             Edge.make_three_point_arc(crown, p(cy, z+radius), far)]
    leg = [far, free(tip-run, lead+run), free(tip, lead), free(tip, shoulder),
           free(end, shoulder), free(end, 0), free(pad, 0), free(pad, t),
           free(end-t, t), p(cy+r, z)]
    edges.extend(Edge.make_line(u, v) for u, v in zip(leg, leg[1:]))
    inner = p(cy-r, z)
    edges.append(Edge.make_three_point_arc(leg[-1], p(cy, z+r), inner))
    back = [inner, p(anchor+t, 0), p(anchor-a, 0), start]
    edges.extend(Edge.make_line(u, v) for u, v in zip(back, back[1:]))
    arm = extrude(Face(Wire(edges)), amount=2*half, dir=(1, 0, 0))
    # Bed-supported ends turn the locking lip into a short bridge.
    for side in (-1, 1):
        ends = sorted((side*(half-t), side*half))
        arm += block(*ends, end-t/2-press, tip-press, 0, shoulder+gap)
    # A centre ramp inside the finger relief splits the bridge into two short spans.
    arm += strip(-t, t, [(end-press, t-hook), (tip-press, shoulder),
                        (tip-press, shoulder+gap), (end-press, shoulder+gap)])
    return arm.clean()


def tilt(door, y, t, angle, shift=0):
    """Lift the button edge while drawing the two tabs out of their seats."""
    return Pos(0, y+t*sin(radians(angle))+shift, t)*Rot(X=-angle)*Pos(0, -y, -t)*door


def well_walls(d, hw, hh, low, high, t, gap, depth, deck_z, pcb_bottom):
    """Enclose the cell on the removable floor, keeping the exchange path open."""
    top = deck_z-d["wall_top_gap_mm"]
    free = 2*gap  # room around moving parts, independent of the fitted catches
    w = d["clip_width_mm"]/2+free
    roof = d["bend_axis_z_mm"]+d["inside_radius_mm"]+t+free
    seat = 2*t+d["end_lip_mm"]+d["tab_headroom_mm"]
    if not 2*t < seat < roof < roof+t < min(pcb_bottom-gap, top):
        raise ValueError("invalid AA well height")

    def rail(x0, x1, y, wall):
        # Rise from the edge of the recess on a printable 45° slope.
        out = t if wall > 0 else -t
        run = abs(y-wall)
        return strip(x0, x1, [(y, t), (y+out, t), (y+out, 2*t),
                              (wall+out, 2*t+run), (wall+out, top),
                              (wall, top), (wall, t+run)])

    # Start behind the finger opening, then step in at 45° below the MX socket.
    back = d["catch_edge_y_mm"]+d["catch_overlap_mm"]
    rise = depth-back
    outer = [(depth+t, t), (depth+t, 4*t), (back+t, 4*t+rise), (back+t, roof)]
    fixed = rail(-hw, hw, low, -hh)
    walls = []
    for sign in (-1, 1):
        # Bridge each tab separately. The wall above the slot stops a missed tab.
        x = sign*d["tab_pitch_mm"]/2
        span = d["tab_width_mm"]/2+free
        fixed -= block(x-span, x+span, low-t-gap, -hh, 0, seat)
        # Continue the end bevels up to the shoulders below the contacts.
        walls.append(Rot(Z=-90*sign)*strip(-hh-t, hh+t, [
            (hw+gap, t), (hw+t, t), (hw+t, 3*t), (hw, 3*t), (hw, t+gap)]))
        walls.append(rail(*sorted((sign*w, sign*hw)), high, hh))
        walls.append(strip(*sorted((sign*w, sign*(w+t))), [(high, t), *outer, (high, roof)]))
    # The button folds under the PCB. Box it in below the board, then
    # continue the long wall through the existing PCB notch.
    rear = strip(-w, w, [(depth, t), *outer, (back, roof), (back, 3*t+rise), (depth, 3*t)])
    walls.extend([fixed, rear, block(-w-t, w+t, hh, back+t, roof, roof+t),
                  block(-w, w, hh, hh+t, roof+t, top)])
    return walls


def well_back(d, hh, t, play, front, deck_z, cell_top, cell_gap):
    """The upper deck closes the well. The two lips overlap the removable walls."""
    face = deck_z-d["back_step_mm"]
    wall_top = deck_z-d["wall_top_gap_mm"]
    if face < max(cell_top+cell_gap, wall_top+play)-1e-6:
        raise ValueError("insufficient clearance behind AA cell or wall")
    # Keep the backing with the upper shell so it never crosses the contacts
    # when the bottom is removed. Print it flat, with the lips pointing up.
    y = hh+t+play
    plate = block(-front, front, -y-t, y+t, face, deck_z)
    for sign in (-1, 1):
        plate += block(-front, front, *sorted((sign*y, sign*(y+t))), wall_top-2*t, face)
    return plate.clean()


def models(design, height=None, *, bare_contacts=False):
    d = {k: number(v, k, True) for k, v in read_yaml(design/"aa-hatch.yaml").items()}
    s = settings(design)
    trial = read_yaml(design/"case.yaml")["mechanical_trial"]
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
    length, diameter = e["battery_cell_mm"]
    hw, hh = (v/2 for v in e["battery_opening_mm"])
    end, side = (v/2 for v in e["battery_hatch_mm"])
    t, gap = trial["lid_thickness_mm"], trial["lid_side_clearance_mm"]
    x_gap, y_gap = d["short_edge_gap_mm"], d["long_edge_gap_mm"]
    lip, pitch, width = d["end_lip_mm"], d["tab_pitch_mm"], d["tab_width_mm"]
    half, edge, hook = d["clip_width_mm"]/2, d["catch_edge_y_mm"], d["catch_overlap_mm"]
    stroke, finger = d["press_mm"], d["finger_radius_mm"]
    low, high = -hh-2*gap, side+gap
    anchor = hh+gap
    limit = half-t-gap
    if not (0 < x_gap <= gap and 0 < y_gap <= gap < lip < t == floor
            and side > anchor and hook < t
            and length/4 < (pitch-width)/2 < (pitch+width)/2 < hw-t
            and hook > gap and hook+gap < stroke < d["pad_slot_mm"]-gap
            and limit > finger and half+gap < length/4
            and (finger-hook+gap)**2 + (t+gap)**2 < finger**2):
        raise ValueError("invalid AA snap fit dimensions")
    if height is None:
        height = default_shape(design)["dimensions"]["height"]
    walls, guides, terminals, extra = supports(design, e, floor, trial, low,
                                              side+trial["lid_recess_margin_mm"],
                                              height-s.thickness, bare_contacts=bare_contacts)
    # A 45° end seat prevents inward travel. Keep the whole AA exchange opening clear.
    def panel(x, y0, y1, clearance):
        profile = [(-x, -clearance), (x, -clearance), (x, t-lip), (x-lip, t)]
        if clearance:
            profile.extend([(x-lip, t+clearance), (lip-x, t+clearance)])
        profile.extend([(lip-x, t), (-x, t-lip)])
        face = Face(Wire.make_polygon([(u, y0, v) for u, v in profile], close=True))
        return extrude(face, amount=y1-y0, dir=(0, 1, 0))

    frame = block(-end-3*t, end+3*t, low-3*t, edge+finger+2*t, 0, t)
    frame -= panel(hw+lip+gap, low, high, t)
    frame -= block(-half-gap, half+gap, side, edge, -t, 2*t)
    finger_edge = edge+2*hook
    frame -= Pos(0, finger_edge-finger, t/2)*Cylinder(finger, 3*t)
    body = panel(hw+lip, low+gap, side, 0)
    # Widen only the exterior up to the start of the end bevels. The two tabs,
    # latch, internal ribs and matching floor keep their original clearances.
    reach = hw+lip+gap-x_gap
    rim = block(-reach, reach, low+y_gap, high-y_gap, 0, t-lip)
    # The two tab-side corners swing into the 45° end seats as the lid tilts.
    corners = rim.edges().filter_by(Axis.Z).group_by(Axis.Y)[0]
    body += chamfer(corners, gap)
    # Reinforce the long sides away from the cell. Continue the roll stops down to the floor.
    for y in (-side+gap+t, side-gap-2*t):
        body += block(-hw+2*t, hw-2*t, y, y+t, t, 2*t)
    for sign in (-1, 1):
        ends = sorted((sign*limit, sign*(half+gap)))
        frame -= block(*ends, side, edge+hook+gap, -t, 2*t)
        x = sign*pitch/2
        a, b = x-width/2, x+width/2
        y = low+gap
        # Matched ramps print from the bed without a cantilevered first line.
        body += strip(a, b, [(y, t), (y-t, 2*t), (y-t, 2*t+lip),
                              (y+t, 2*t+lip), (y+t, t)])
        frame += strip(a-gap, b+gap, [(low, t), (low-t-gap, t),
                                        (low-t-gap, 2*t-2*gap), (low-t+2*gap, 2*t-2*gap)])
    pcb_bottom = height-e["pcb_top_below_plate_mm"]-e["pcb_thickness_mm"]
    depth = finger_edge+gap  # Keep the rear wall fully supported behind the finger opening.
    walls.extend(well_walls(d, hw, hh, low, high, t, gap, depth, height-s.thickness, pcb_bottom))
    frame = check_solid(frame.fuse(*walls).clean(), None, s)
    lid = check_solid((body+latch(d, t, gap, anchor)).clean(), None, s)
    insulation = e["battery_insulation_space_mm"]
    base = floor+insulation
    backing = well_back(d, hh, t, trial["bottom_wall_gap_mm"], extra["terminal_guide_front_x_mm"],
                        height-s.thickness, base+diameter, insulation)
    empty(backing, frame, "AA backing meets the removable frame")
    empty(backing, terminals, "AA backing meets terminal")
    sweep = block(-hw, hw, -hh, hh, -diameter, base+diameter)
    dummy = Pos(0, 0, base+diameter/2)*Rot(Y=90)*Cylinder(diameter/2, length)
    empty(sweep, backing, "AA backing obstructs exchange")
    empty(sweep, guides, "contact guides obstruct AA exchange")
    empty(sweep, frame, "frame obstructs AA exchange")
    empty(lid, frame, "closed lid collides")
    empty(lid, dummy, "lid meets cell")
    if lid.distance_to(dummy) < base-t-1e-6:
        raise ValueError("ribs reduce nominal AA insulation space")
    if volume_intersection(tilt(lid, low, t, 3), frame) < 1e-6:
        raise ValueError("AA door opens without releasing the latch")
    # Prescribed kinematics only. Pull the tabs free after lifting the latch end.
    pressed = body+latch(d, t, gap, anchor, stroke)
    def check(door):
        for part in (frame, dummy, guides, terminals, backing):
            empty(door, part, "AA door binds during removal")

    for angle in (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30):
        check(tilt(pressed if angle < 8 else lid, low, t, angle))
    for shift in (t/2, t):
        door = tilt(lid, low, t, 30, shift)
        check(door)
    for i in range(1, 5):
        check(Pos(Z=-i*t)*door)
    # Reserve space at the integrated plate, including the top of the return bend.
    service = (block(-hw-lip-gap, hw+lip+gap, low-t, high, 0, 3*t)
               + block(-half-gap, half+gap, anchor, depth, 0, lid.bounding_box().max.Z)) - frame
    parts = {"frame": frame, "lid": lid, "backing": backing, "guides": guides,
             "terminals": terminals, "service": service}
    return parts, {**extra, "opening_mm": [2*hw, 2*hh], "nominal_dummy_gap_mm": base-t,
                   "trial_press_mm": stroke, "catch_overlap_mm": hook,
                   "print_verified": False, "release_force_verified": False}
