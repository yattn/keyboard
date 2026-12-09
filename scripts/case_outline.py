"""Shared C4 planar enclosure geometry (CAD coordinates, millimetres)."""
from math import cos, sin, pi, radians, hypot
from shapely.affinity import scale, translate
from shapely.geometry import MultiPoint, Polygon, box
from shapely.geometry.polygon import orient
from scripts.layout import corners

def mirror(polygon, axis):
    return orient(translate(scale(polygon, xfact=-1, yfact=1, origin=(0, 0)), axis, 0), 1)

def envelope(parts, axis, margin):
    points = []
    for p in parts:
        q = ([(p.x+p.width/2*cos(i*pi/32), p.y+p.width/2*sin(i*pi/32))
              for i in range(64)] if p.kind == "ball" else corners(p))
        points.extend((x if p.side == "right" else axis-x, -y) for x, y in q)
    hull = MultiPoint(points).convex_hull
    return orient(MultiPoint([(x+margin*cos(i*pi/10), y+margin*sin(i*pi/10))
                             for x, y in hull.exterior.coords[:-1] for i in range(20)]).convex_hull.simplify(1e-8), 1)

def rectangle(pose, width, y0, y1, margin=0):
    a = radians(pose["angle"])
    c, s = cos(a), sin(a)
    return Polygon([(pose["x"]+x*c-y*s, -(pose["y"]+x*s+y*c))
                    for x, y in ((-width/2-margin, y0-margin), (width/2+margin, y0-margin),
                                 (width/2+margin, y1+margin), (-width/2-margin, y1+margin))])

def extend_region(base, required):
    if required.difference(base).area <= 1e-6:
        return base, False
    if base.intersection(required).area <= 1e-6:
        raise ValueError("electronic extension disconnected from case")
    combined = base.union(required)
    if combined.geom_type != "Polygon" or combined.interiors:
        raise ValueError("electronic extension has disconnected or holed outline")
    return orient(combined.simplify(1e-8), 1), True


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


def case_plan(parts, axis, d, e, case, wall=2):
    """Recalculate the case from the actual editable part footprints."""
    margin = d["side"]
    if not d["front"] == d["back"] == margin or margin <= wall+.5:
        raise ValueError("C4 requires equal margins above 2.5 mm")
    base = envelope(parts, axis, margin)
    inner = envelope(parts, axis, margin-wall)
    pcb = envelope(parts, axis, margin-wall-.5)
    bw, bl = e["battery_bay_mm"]
    battery = rectangle(e["battery"], bw, -bl/2, bl/2)
    w, length, _ = e["bmp_board_mm"]
    controller = rectangle(e["controller"], w, -.08, length, .5)
    x0, y0, x1, y1 = battery.union(controller).bounds
    required, inner_extended = extend_region(inner, box(x0, y0, x1, y1))
    pcb, pcb_extended = extend_region(pcb, box(x0+.5, y0+.5, x1-.5, y1-.5))
    inner = support_profile(required)
    # The same 20-sided round offset used for the key envelope supplies
    # the wall. No exterior recess or independent front mask is needed.
    outer = orient(MultiPoint([(x+wall*cos(i*pi/10), y+wall*sin(i*pi/10))
                              for x, y in inner.exterior.coords[:-1]
                              for i in range(20)]).convex_hull.simplify(1e-8), 1)
    if base.difference(outer).area > 1e-6 or pcb.difference(inner).area > 1e-6:
        raise ValueError("case profile does not contain required geometry")
    x0, y0, x1, y1 = outer.bounds
    if x1-x0 > case["printer_build_volume_mm"][0]+1e-6 or y1-y0 > case["printer_build_volume_mm"][1]+1e-6:
        raise ValueError("electronic extension exceeds printer build volume")
    min_wall = outer.boundary.distance(inner.boundary)
    if min_wall < wall*cos(pi/20)-1e-4:
        raise ValueError(f"case wall too thin: {min_wall:.6f} mm")
    return {"base": base, "outer": outer, "inner": inner, "pcb": pcb,
            "counts": {"outer": int(outer.difference(base).area > 1e-6),
                       "inner": int(inner_extended), "pcb": int(pcb_extended)},
            "minimum_wall_mm": min_wall}
