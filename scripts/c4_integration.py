"""C4 enclosure clearance CAD; not release-ready manufacturing geometry."""
import argparse
import json
from dataclasses import replace
from itertools import combinations
from math import cos, hypot, pi, radians, sin
from pathlib import Path

from build123d import Axis, Box, Compound, Cylinder, Face, Pos, Rot, Sphere, Wire, export_step, extrude

from scripts.candidate import default_shape, electronics_placement, normalize_shape, revision, validate_shape
from scripts.layout import ROOT, corners, overlaps, read_yaml
from scripts.orbit_sensor import integrated_holder
from scripts.orbit_support import geometry
from scripts.plate import check_solid, save, settings


def hull(points):
    points = sorted(set(points))

    def chain(items):
        out = []
        for x, y in items:
            while len(out) > 1:
                (a, b), (c, d) = out[-2:]
                if (c-a)*(y-b)-(d-b)*(x-a) > 1e-9:
                    break
                out.pop()
            out.append((x, y))
        return out[:-1]

    return chain(points) + chain(reversed(points))


def outline(parts, axis, margin, side, clearance=()):
    """Same symmetric convex envelope and 20-segment round margin as C4 mock."""
    points = []
    for p in parts:
        if p.kind == "ball":
            q = [(p.x+p.width/2*cos(i*pi/32), p.y+p.width/2*sin(i*pi/32))
                 for i in range(64)]
        else:
            q = corners(p)
        points.extend((x if p.side == side else axis-x, -y) for x, y in q)
    points.extend((x if side == "right" else axis-x, -y) for x, y in clearance)
    return hull((x+margin*cos(i*pi/10), y+margin*sin(i*pi/10))
                for x, y in hull(points) for i in range(20))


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


def window(ball, radius, bounds, z0, z1):
    """Connected circular ball clearance and rectangular sensor-side relief."""
    h = z1-z0
    x0, x1, y0, y1 = bounds
    center = (z0+z1)/2
    circle = Pos(ball.x, -ball.y, center)*Cylinder(radius, h)
    slot = Pos(ball.x+(x0+x1)/2, -ball.y+(y0+y1)/2, center)*Box(x1-x0, y1-y0, h)
    return circle + slot


def switch_box(p, width, z0, z1):
    return (Pos(p.x, -p.y, (z0+z1)/2)*Rot(Z=-p.angle)
            *Box(width, width, z1-z0))


def with_bay(points, bay, axis, side, z, height):
    """Extend only the inner-side bay; the legacy outline remains the source."""
    extension = [(x if side == "right" else axis-x, -y) for x, y in bay]
    return prism(points, z, height) + prism(extension, z, height)


def placement_rectangle(pose, width, y0, y1, margin=0):
    """Right-side top-view rectangle; rotation is about the editable origin."""
    a = radians(pose["angle"])
    c, s = cos(a), sin(a)
    return [(pose["x"]+x*c-y*s, pose["y"]+x*s+y*c)
            for x, y in ((-width/2-margin, y0-margin), (width/2+margin, y0-margin),
                         (width/2+margin, y1+margin), (-width/2-margin, y1+margin))]


def region(points, bay, additions, axis, side, z, height):
    result = with_bay(points, bay, axis, side, z, height)
    for extra in additions:
        result += prism([(x if side == "right" else axis-x, -y) for x, y in extra], z, height)
    return result


def planar_rectangle(points, axis, side):
    return prism([(x if side == "right" else axis-x, -y) for x, y in points], 0, 1)


def contains(region_shape, required):
    return required.volume-volume_intersection(region_shape, required) <= 1e-6


def extend_region(base, extra, axis, side, protected_y):
    """Only a connected additive extension; no change to the protected front."""
    addition = planar_rectangle(extra, axis, side)
    if contains(base, addition):
        return base, False
    if volume_intersection(base, addition) <= 1e-6:
        raise ValueError("electronic extension disconnected from case")
    combined = base + addition
    # The cut plane is CAD Y=-protected_y. Check actual added material, not
    # rectangle corners: overlap already inside the front is harmless.
    bb = combined.bounding_box()
    if bb.min.Y < -protected_y:
        front = Pos((bb.min.X+bb.max.X)/2,
                    (bb.min.Y-protected_y)/2, .5)*Box(
                        bb.size.X+2, -protected_y-bb.min.Y, 1)
        if volume_intersection(combined, front)-volume_intersection(base, front) > 1e-6:
            raise ValueError("electronic extension changes protected front")
    return combined, True


def case_extensions(outer, inner, pcb_outline, bay, axis, side, e, wall):
    """Plan only the additional footprint needed by the two movable parts."""
    names = ("outer", "inner", "pcb")
    outlines = dict(zip(names, (outer, inner, pcb_outline)))
    additions = {name: [] for name in names}
    regions = {name: with_bay(outlines[name], bay[name+"_xy_mm"], axis, side, 0, 1)
               for name in names}
    protected = bay["protected_front_y_mm"]

    def grow(name, points):
        regions[name], changed = extend_region(regions[name], points, axis, side, protected)
        if changed:
            additions[name].append(points)

    # Battery hatch, rather than the cell body alone, needs free cavity area.
    bw, bl = e["battery_opening_mm"]
    battery = e["battery"]
    if not contains(regions["inner"], planar_rectangle(
            placement_rectangle(battery, bw, -bl/2, bl/2), axis, side)):
        grow("inner", placement_rectangle(battery, bw, -bl/2, bl/2, .25))
        grow("outer", placement_rectangle(battery, bw, -bl/2, bl/2, wall+.25))

    # Board and receptacle; USB insertion is intentionally not enclosed.
    w, length, _ = e["bmp_board_mm"]
    # Header pads extend +/-8.72 mm and from .18 to 32.86 mm.
    # Receptacle nominal rear edge is -0.08 mm from the USB-side origin.
    bmp = e["controller"]
    footprint = placement_rectangle(bmp, w, -.08, length)
    required = planar_rectangle(footprint, axis, side)
    if not contains(regions["inner"], required) or not contains(regions["pcb"], required):
        grow("pcb", footprint)
        grow("inner", placement_rectangle(bmp, w, -.08, length, .5))
        grow("outer", placement_rectangle(bmp, w, -.08, length, wall+.5))

    if not contains(regions["outer"], regions["inner"]) or not contains(regions["inner"], regions["pcb"]):
        raise ValueError("electronic extension has incompatible wall or PCB outline")
    for name in names:
        if len(regions[name].solids()) != 1:
            raise ValueError("disconnected "+name+" outline")
    # The 20-segment circular margin has an apothem of wall*cos(pi/20).
    outer_wire = regions["outer"].faces().sort_by(Axis.Z)[-1].outer_wire()
    inner_wire = regions["inner"].faces().sort_by(Axis.Z)[-1].outer_wire()
    min_wall = outer_wire.distance_to(inner_wire)
    if min_wall < wall*cos(pi/20)-1e-4:
        raise ValueError(f"case wall too thin: {min_wall:.6f} mm")
    return additions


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
                bottom, deck, wall_shape, cavity, outside, sphere=None, unit=None):
    """Nominal envelope checks, not actual PCB or assembly release geometry."""
    def placement(kind):
        x, y, angle = (e[kind][key] for key in ("x", "y", "angle"))
        if side == "left":
            x, angle = axis-x, -angle
        return Pos(x, -y, 0)*Rot(Z=-angle)

    battery_pose = placement("battery")
    bmp_pose = placement("controller")
    bw, bl, bh = e["battery_holder_mm"]
    battery = battery_pose*box_at(0, 0, bw, bl, floor, floor+bh)
    hw, hl = e["battery_opening_mm"]
    removal = battery_pose*box_at(0, 0, hw, hl, -20, floor+bh)
    hatch = battery_pose*box_at(0, 0, hw, hl, -1, floor)
    w, length, thick = e["bmp_board_mm"]
    top = pcb_bottom-e["controller"]["header_gap"]
    low = top-thick
    board = bmp_pose*box_at(0, length/2, w, length, low, top)
    above = bmp_pose*box_at(0, length/2, w, length, top,
                   top+e["bmp_top_protrusion_mm"])
    components = bmp_pose*box_at(0, (length+6.3)/2, w, length-6.3,
                        low-e["bmp_bottom_protrusion_mm"], low)
    uw, ul, uh = e["usb_receptacle_mm"]
    receptacle = bmp_pose*box_at(0, 3.07, uw, ul, low-uh, low)
    headers = [bmp_pose*box_at(x, 16.52, 2, 31.75, top, pcb_bottom)
               for x in (-7.62, 7.62)]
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
    mx = [switch_box(key, 15.6, pcb_top, deck.bounding_box().min.Z) for key in keys]
    top_pins = []
    for x in (-7.62, 7.62):
        for i in range(-1, 12):
            y = 3.82+i*2.54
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
    obstacles = [*sockets, deck, pcb]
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
    for obstacle in [*obstacles, wall_shape]:
        empty(removal, obstacle, "battery removal obstructed")
    for obstacle in [*obstacles, battery, board, above, components, *headers]:
        empty(access, obstacle, "USB insertion obstructed")
    if access.bounding_box().min.Z <= floor:
        raise ValueError("USB access meets floor")
    usb_cut_volume = volume_intersection(bottom, access)
    if usb_cut_volume <= 0:
        raise ValueError("USB access does not reach wall")
    check_usb_exit(outside, bmp_pose, aw, al, usb_center_z-ah/2, usb_center_z+ah/2)
    hatch_cut_volume = volume_intersection(bottom, hatch)
    if abs(hatch_cut_volume-hw*hl*floor) > 1e-5:
        raise ValueError("battery opening meets wall or support")
    revised = bottom-access-hatch
    references = {"pcb": pcb, "battery": battery,
                  "bmp": Compound(children=[board, components, receptacle, *headers]),
                  "sockets": Compound(children=sockets), "usb-access": access,
                  "switches": Compound(children=mx), "top-pins": Compound(children=top_pins),
                  "hatch": battery_pose*box_at(0, 0, hw-.5, hl-.5, 0, floor)}
    return revised, references, {
        "header_count": 26, "top_pin_conflicts": 0,
        "battery_pcb_gap_mm": round(pcb_bottom-floor-bh, 6),
        "usb_opening_volume_mm3": usb_cut_volume,
        "battery_opening_volume_mm3": hatch_cut_volume,
        "nominal_clearance_pass": True
    }


def models(design=ROOT/"design", include_references=False, shape=None):
    data = default_shape(design) if shape is None else shape
    parts, diameter = validate_shape(data, design)
    d = data["dimensions"]
    s = settings(design)
    orbit = read_yaml(design/"orbit40-test.yaml")
    g = geometry(orbit)
    h = d["height"]
    floor = orbit["sensor_case_floor_mm"]
    wall = 2
    if d["front"] != d["side"] or d["back"] != d["side"]:
        raise ValueError("this C4 clearance design requires equal margins")
    if d["side"] <= wall+.5 or diameter != orbit["ball_diameter_mm"]:
        raise ValueError("C4 requires a 40 mm ball and room for the case wall and PCB")
    if h != orbit["sensor_case_height_mm"] or h+d["exposure"]-diameter/2 != g["ball_center_z"]:
        raise ValueError("C4 ball height changed")
    axis = 5*read_yaml(design/"layout.yaml")["pitch_mm"][0]
    ball = next(p for p in parts if p.kind == "ball")
    sphere = Pos(ball.x, -ball.y, g["ball_center_z"])*Sphere(diameter/2)
    unit = Pos(ball.x, -ball.y, 0)*integrated_holder(orbit, g, s)
    deck_z = h-s.thickness
    # Trial dimensions: PCB top 5 mm below deck top, board thickness 1.6 mm.
    e = {**read_yaml(design/"electronics.yaml")["c4_placement"], **electronics_placement(data)}
    case = read_yaml(design/"case.yaml")
    bay = case["c4_bay"]
    clearance = case.get("c4_front_clearance_xy_mm", [])
    if d["key"] < 7:
        raise ValueError("keycap envelope meets plate")
    if any(sum(p.side == side and p.kind != "ball" for p in parts) > 24 for side in ("left", "right")):
        raise ValueError("4x6 matrix capacity exceeded")
    pcb_top = h-e["pcb_top_below_plate_mm"]
    pcb_bottom = pcb_top-e["pcb_thickness_mm"]
    # Conservative windows derived from the actual 56-degree STEP sections.
    # The extra top relief is provisional FPC access, not a cable bend specification.
    deck_cut = window(ball, diameter/2+.5, (18, 26.5, -9.2, 8), deck_z-1, h+1)
    pcb_cut = window(ball, 18.5, (16, 30.1, -9.2, 8), pcb_bottom, pcb_top)
    slab = Pos(ball.x, -ball.y, (pcb_top+pcb_bottom)/2)*Box(100, 100, pcb_top-pcb_bottom)
    for object_ in (unit, sphere):
        if ((object_ & slab) - pcb_cut).volume > 1e-6:
            raise ValueError("PCB keepout does not cover the ball or sensor")

    result = {}
    usb_accesses = {}
    report = {"status": "clearance CAD only; do not print for assembly",
              "case_height_mm": h, "floor_mm": floor, "nominal_wall_mm": wall,
              "plate_mm": s.thickness, "ball_center_z_mm": g["ball_center_z"],
              "sensor_tilt_deg": orbit["sensor_tilt_deg"],
              "right_pcb_keepout": {"center_xy_mm": [ball.x, -ball.y],
                                    "z_mm": [pcb_bottom, pcb_top],
                                    "circle_radius_mm": 18.5,
                                    "rectangle_relative_xy_mm": [16, 30.1, -9.2, 8]},
              "placement_assumptions_mm": e,
              "final_fit_verified": False,
              "protected_front_y_mm": bay["protected_front_y_mm"],
              "unresolved": ["actual PCB and component dimensions", "battery and BMP Boost mounting",
                             "USB/FPC routing", "case fasteners", "ball retention",
                             "printability and physical tests"]}
    for side in ("left", "right"):
        outer = outline(parts, axis, d["side"], side, clearance)
        inner = outline(parts, axis, d["side"]-wall, side, clearance)
        keys = [p for p in parts if p.side == side and p.kind != "ball"]
        expanded = [replace(p, width=s.cutout+s.web, height=s.cutout+s.web) for p in keys]
        if any(overlaps(a, b) for a, b in combinations(expanded, 2)):
            raise ValueError("switch holes too close")
        for name in ("outer_xy_mm", "inner_xy_mm", "pcb_xy_mm"):
            if any(y > bay["protected_front_y_mm"] for x, y in bay[name]):
                raise ValueError("bay changes protected front")
        pcb_outline = outline(parts, axis, d["side"]-wall-.5, side, clearance)
        extensions = case_extensions(outer, inner, pcb_outline, bay, axis, side, e, wall)
        old_deck = prism(outer, deck_z, s.thickness)
        standard = default_shape(design)
        reference_parts, _ = validate_shape(standard, design)
        front_reference = prism(outline(reference_parts, axis, standard["dimensions"]["side"], side, clearance), deck_z, s.thickness)
        bb = old_deck.bounding_box()
        rb = front_reference.bounding_box()
        cut_y = -bay["protected_front_y_mm"]
        min_y = min(bb.min.Y, rb.min.Y)
        min_x, max_x = min(bb.min.X, rb.min.X), max(bb.max.X, rb.max.X)
        if min_y < cut_y:
            front = Pos((min_x+max_x)/2, (min_y+cut_y)/2, deck_z+s.thickness/2)*Box(max_x-min_x+2, cut_y-min_y, s.thickness)
            a, b = old_deck & front, front_reference & front
            av, bv = (a.volume if a is not None else 0), (b.volume if b is not None else 0)
            common = volume_intersection(a,b) if a is not None and b is not None else 0
            if abs(av+bv-2*common) > 1e-5:
                raise ValueError("case changes protected C4 front contour")
        deck = region(outer, bay["outer_xy_mm"], extensions["outer"], axis, side, deck_z, s.thickness)
        wire = deck.faces().sort_by(Axis.Z)[-1].outer_wire()
        perimeter = [[p.X, -p.Y] for p in (edge @ 0 for edge in wire.order_edges())]
        added_area = (deck.volume-old_deck.volume)/s.thickness
        for k in ("X", "Y"):
            if abs(getattr(deck.bounding_box().size, k)-getattr(old_deck.bounding_box().size, k)) > 1e-6:
                raise ValueError("bay changes overall case dimensions")
        floor_shape = region(outer, bay["outer_xy_mm"], extensions["outer"], axis, side, 0, floor)
        outside = region(outer, bay["outer_xy_mm"], extensions["outer"], axis, side, 0, deck_z)
        cavity = region(inner, bay["inner_xy_mm"], extensions["inner"], axis, side, floor, deck_z-floor+1)
        pcb = region(pcb_outline, bay["pcb_xy_mm"], extensions["pcb"],
                     axis, side, pcb_bottom, pcb_top-pcb_bottom)
        if side == "right":
            pcb -= pcb_cut
        check_solid(pcb, pcb.volume, s)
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
            body = switch_box(p, 15.6, floor, h)
            empty(bottom-floor_shape, body, "MX envelope meets case wall")
            if side == "right":
                empty(unit, body, "MX envelope meets sensor unit")
                empty(pcb_cut, body, "PCB keepout meets MX envelope")
                empty(deck_cut, switch_box(p, s.cutout+2*s.web, deck_z-1, h+1),
                      "insufficient web near trackball window")
        expected_deck = old_deck.volume+added_area*s.thickness-len(keys)*s.cutout**2*s.thickness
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
        bottom, references, placement = electronics(
            side, axis, keys, e, pcb, pcb_bottom, pcb_top, floor,
            bottom, deck, wall_shape, cavity, outside, sphere if side == "right" else None,
            unit if side == "right" else None)
        usb_accesses[side] = references["usb-access"]
        expected -= placement["usb_opening_volume_mm3"]+placement["battery_opening_volume_mm3"]
        check_solid(bottom, expected, s)
        empty(deck, bottom, "top and bottom overlap")
        if include_references:
            references["caps"] = Compound(children=[
                Pos(key.x, -key.y, h+d["key"]-3.5)*Rot(Z=-key.angle)*Box(key.width, key.height, 7)
                for key in keys
            ])
            for name, shape in references.items():
                result[f"c4-{side}-ref-{name}"] = shape
            if side == "right":
                result["c4-right-ref-ball"] = sphere
        result[f"c4-{side}-plate"] = deck
        result[f"c4-{side}-bottom"] = bottom
        bb = deck.bounding_box()
        report[side] = {"switch_count": len(keys), "size_mm": [bb.size.X, bb.size.Y, h],
                        "outer_xy_mm": perimeter, "added_area_mm2": added_area,
                        "automatic_extensions": {name: len(items) for name, items in extensions.items()},
                        "placement": placement}
    shift = result["c4-left-plate"].bounding_box().max.X-result["c4-right-plate"].bounding_box().min.X+d["gap"]
    for part in ("plate", "bottom"):
        empty(usb_accesses["left"], Pos(shift,0,0)*result[f"c4-right-{part}"], "USB access meets opposite case")
        empty(Pos(shift,0,0)*usb_accesses["right"], result[f"c4-left-{part}"], "USB access meets opposite case")
    return result, report


def generate(data, output):
    data = normalize_shape(data, ROOT/"design")
    shapes, report = models(include_references=True, shape=data)
    left = shapes["c4-left-plate"].bounding_box()
    right = shapes["c4-right-plate"].bounding_box()
    shift = left.max.X-right.min.X+data["dimensions"]["gap"]
    assembly_parts = []
    for name, shape in shapes.items():
        save(shape, output/name)
        placed = Pos(shift if name.startswith("c4-right-") else 0, 0, 0)*shape
        placed.label = name
        assembly_parts.append(placed)
    assembly = Compound(label="C4 clearance assembly", children=assembly_parts)
    if not export_step(assembly, output/"c4-clearance-assembly.step"):
        raise RuntimeError("C4 assembly STEP export failed")
    data = {**data, "candidate": {**data["candidate"], "revision": revision(ROOT/"design")},
            "electronics": electronics_placement(data)}
    (output/"keyboard-shape.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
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
