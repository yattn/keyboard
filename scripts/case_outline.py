"""Shared C4 planar enclosure geometry (CAD coordinates, millimetres)."""
from dataclasses import replace
from math import cos, sin, pi, radians, hypot
from shapely.affinity import scale, translate
from shapely.geometry import MultiPoint, Point, Polygon
from shapely.geometry.polygon import orient
from scripts.layout import corners, power_switch_support, usb_wall_limit

def mirror(polygon, axis):
    return orient(translate(scale(polygon, xfact=-1, yfact=1, origin=(0, 0)), axis, 0), 1)

def round_offset(polygon, radius):
    """20-sided disk approximation shared with the browser.

    Cardinal extents are exact; the minimum radial offset is r*cos(pi/20).
    """
    return orient(MultiPoint([(x+radius*cos(i*pi/10), y+radius*sin(i*pi/10))
                             for x, y in polygon.exterior.coords[:-1]
                             for i in range(20)]).convex_hull.simplify(1e-8), 1)


def part_hull(parts, axis):
    points = []
    for p in parts:
        q = ([(p.x+p.width/2*cos(i*pi/32), p.y+p.width/2*sin(i*pi/32))
              for i in range(64)] if p.kind in ("ball", "dpad") else corners(p))
        points.extend((x if p.side == "right" else axis-x, -y) for x, y in q)
    return MultiPoint(points).convex_hull

def rectangle(pose, width, y0, y1, margin=0):
    a = radians(pose["angle"])
    c, s = cos(a), sin(a)
    return Polygon([(pose["x"]+x*c-y*s, -(pose["y"]+x*s+y*c))
                    for x, y in ((-width/2-margin, y0-margin), (width/2+margin, y0-margin),
                                 (width/2+margin, y1+margin), (-width/2-margin, y1+margin))])

def clip_plane(points, normal, limit):
    """Clip a polygon to one supporting half-plane."""
    nx, ny = normal
    result = []
    for p, q in zip(points, points[1:] + points[:1]):
        a = p[0]*nx + p[1]*ny - limit
        b = q[0]*nx + q[1]*ny - limit
        if a <= 1e-8:
            result.append(p)
        if (a < -1e-8 and b > 1e-8) or (a > 1e-8 and b < -1e-8):
            result.append(tuple(u+(v-u)*a/(a-b) for u, v in zip(p, q)))
    return result


def support_profile(polygon):
    """Enclose required geometry with a small family of supporting lines.

    A straight back and sides, one outer rear chamfer, the longest inner
    front transition and the forward-facing support chain. The latter
    follows the current thumb, ball and PALM footprints, not fixed angles.
    """
    required = [(x, -y) for x, y in orient(polygon.convex_hull, -1).exterior.coords[:-1]]
    normals = [(-1, 0), (1, 0), (0, -1), (1, -1)]
    transition = None
    for a, b in zip(required, required[1:] + required[:1]):
        nx, ny = b[1]-a[1], a[0]-b[0]
        length = hypot(nx, ny)
        if ny > 0 and ny >= abs(nx)-1e-8:
            normals.append((nx/length, ny/length))
        elif nx < 0 and ny > 0 and (transition is None or length > transition[0]):
            transition = length, (nx/length, ny/length)
    if transition is not None:
        normals.append(transition[1])
    x0, y0, x1, y1 = polygon.bounds
    profile = [(x0, -y1), (x1, -y1), (x1, -y0), (x0, -y0)]
    for nx, ny in normals:
        profile = clip_plane(profile, (nx, ny), max(x*nx+y*ny for x, y in required))
    result = MultiPoint([(x, -y) for x, y in profile]).convex_hull.simplify(1e-8)
    if result.geom_type != "Polygon" or result.area <= 1e-6 or polygon.difference(result).area > 1e-6:
        raise ValueError("invalid case support profile")
    return orient(result, 1)


def case_plan(parts, axis, d, e, case, manual=None):
    """Recalculate the case from the actual editable part footprints."""
    manual = manual or {}
    wall = d["wall"]
    trial = case["mechanical_trial"]
    pcb_gap = trial["pcb_edge_clearance_mm"]
    margin = d["margin"]
    if not 0 < wall or not 0 < pcb_gap or margin <= wall+pcb_gap:
        raise ValueError("C4 requires margin greater than wall and PCB clearance")
    hull = part_hull(parts, axis)
    base = round_offset(hull, margin)
    inner = round_offset(hull, margin-wall)
    pcb = round_offset(hull, margin-wall-pcb_gap)
    bw, bl = e["battery_hatch_mm"]
    # Preserve plate web around the lid; the outer wall supplies part of it.
    margin = max(0, trial["lid_recess_margin_mm"]
                 +case["prototype_plate"]["min_web_mm"]-wall)
    battery = rectangle(e["battery"], bw, -bl/2, bl/2, margin)
    w, length, _ = e["bmp_board_mm"]
    controller = rectangle(e["controller"], w, -e["usb_receptacle_overhang_mm"], length, .5)
    # Reserve separated parts individually, not their shared bounding box.
    switch = Polygon([(x,-y) for x,y in power_switch_support(case)])
    regions = (battery, controller, switch.buffer(pcb_gap,join_style=2))
    mounts = controller.buffer(-pcb_gap,join_style=2).union(switch)
    pcb = orient(pcb.union(mounts).convex_hull, 1)
    px, py = usb_wall_limit(case)
    required = MultiPoint([*inner.exterior.coords[:-1], (px+wall, -py),
        *(point for region in regions for point in region.exterior.coords[:-1])]).convex_hull
    def polygon(key):
        return orient(Polygon([(x, -y) for x, y in manual[key]]), 1)

    inner = polygon("case") if "case" in manual else support_profile(required)
    if required.difference(inner).area > 1e-6:
        raise ValueError("manual case excludes required component envelope")
    sharp_outer = round_offset(inner, wall)
    if base.difference(sharp_outer).area > 1e-6:
        raise ValueError("case profile does not contain required geometry")
    # Keep user-authored wall vertices. For the automatic case use parallel
    # rounds only where the requested radius fits the existing envelopes.
    width = trial["fit_board_switch_clearance_mm"] + 2*case["prototype_plate"]["min_web_mm"]
    switch_region = part_hull([replace(p,width=width,height=width) for p in parts if p.kind in ("key", "thumb", "palm")],axis)
    required_board = switch_region.union(mounts)
    if "pcb" in manual:
        pcb = polygon("pcb")
        if required_board.difference(pcb).area > 1e-6:
            raise ValueError("manual PCB excludes required switch/controller support")
        if pcb.difference(inner).area > 1e-6 or inner.boundary.distance(pcb) < pcb_gap*cos(pi/20)-1e-6:
            raise ValueError("manual PCB lacks case clearance")

    radius = max(0,trial["outer_corner_radius_mm"]-wall) if "case" not in manual else 0
    core, outer = inner, sharp_outer
    usb_corner = None
    if radius:
        rounded_core = inner.buffer(-radius,join_style=2,mitre_limit=100)
        if rounded_core.geom_type == "Polygon" and not rounded_core.is_empty:
            rounded = round_offset(rounded_core,radius)
            available = radius-pcb_gap
            pcb_limit = round_offset(rounded_core,available) if available>=0 else rounded_core.buffer(available,join_style=2)
            # A square inside corner at the USB end keeps the module clear.
            # Retain the normal radius at every other corner.
            x, _, _, y = inner.bounds
            if (controller.difference(rounded).area > 1e-6 and available >= 0
                    and any(hypot(a-x, b-y) < 1e-7 for a,b in inner.exterior.coords)):
                usb_corner = (x, y)
                rounded = orient(MultiPoint([*rounded.exterior.coords, usb_corner]).convex_hull, 1)
                pcb_limit = orient(MultiPoint([*pcb_limit.exterior.coords,
                                               (x+pcb_gap, y-pcb_gap)]).convex_hull, 1)
            trial_pcb = pcb if "pcb" in manual else pcb.intersection(pcb_limit)
            if (trial_pcb.geom_type=="Polygon" and not trial_pcb.is_empty
                    and all(Point(a, b).distance(rounded) <= 1e-7 for a, b in controller.exterior.coords)
                    and all(region.difference(rounded).area<=1e-6 for region in (*regions,hull,trial_pcb))
                    and required_board.difference(trial_pcb).area<=1e-6
                    and rounded.boundary.distance(trial_pcb)>=pcb_gap*cos(pi/20)-1e-6):
                inner, core, pcb = rounded, orient(rounded_core,1), orient(trial_pcb,1)
                outer = round_offset(rounded, wall) if usb_corner else round_offset(rounded_core, radius+wall)
            else:
                usb_corner = None
                radius = 0
        else:
            radius = 0
    if pcb.difference(inner).area > 1e-6:
        raise ValueError("case profile does not contain PCB")
    x0, y0, x1, y1 = outer.bounds
    if x1-x0 > case["printer_build_volume_mm"][0]+1e-6 or y1-y0 > case["printer_build_volume_mm"][1]+1e-6:
        raise ValueError("electronic extension exceeds printer build volume")
    min_wall = outer.boundary.distance(inner.boundary)
    if min_wall < wall*cos(pi/20)-1e-4:
        raise ValueError(f"case wall too thin: {min_wall:.6f} mm")
    return {"outer": outer, "inner": inner, "pcb": pcb, "core": core, "inner_radius_mm": radius,
            "usb_corner": usb_corner,
            "minimum_wall_mm": min_wall}
