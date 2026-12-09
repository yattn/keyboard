"""Shared C4 planar enclosure geometry (CAD coordinates, millimetres)."""
from math import cos, sin, pi, radians, hypot
from shapely.affinity import scale, translate
from shapely.geometry import MultiPoint, Polygon, box
from shapely.geometry.polygon import orient
from scripts.layout import corners

def mirror(polygon, axis):
    return orient(translate(scale(polygon, xfact=-1, yfact=1, origin=(0, 0)), axis, 0), 1)

def envelope(parts, axis, margin, clearance):
    points = []
    for p in parts:
        q = ([(p.x+p.width/2*cos(i*pi/32), p.y+p.width/2*sin(i*pi/32))
              for i in range(64)] if p.kind == "ball" else corners(p))
        points.extend((x if p.side == "right" else axis-x, -y) for x, y in q)
    points.extend((x, -y) for x, y in clearance)
    hull = MultiPoint(points).convex_hull
    return orient(MultiPoint([(x+margin*cos(i*pi/10), y+margin*sin(i*pi/10))
                             for x, y in hull.exterior.coords[:-1] for i in range(20)]).convex_hull.simplify(1e-8), 1)

def rectangle(pose, width, y0, y1, margin=0):
    a = radians(pose["angle"])
    c, s = cos(a), sin(a)
    return Polygon([(pose["x"]+x*c-y*s, -(pose["y"]+x*s+y*c))
                    for x, y in ((-width/2-margin, y0-margin), (width/2+margin, y0-margin),
                                 (width/2+margin, y1+margin), (-width/2-margin, y1+margin))])

def extend_region(base, required, protected_y):
    if required.difference(base).area <= 1e-6:
        return base, False
    if base.intersection(required).area <= 1e-6:
        raise ValueError("electronic extension disconnected from case")
    combined = base.union(required)
    if combined.geom_type != "Polygon" or combined.interiors:
        raise ValueError("electronic extension has disconnected or holed outline")
    x0, y0, x1, _ = combined.bounds
    if y0 < -protected_y:
        front = box(x0-1, y0-1, x1+1, -protected_y)
        if combined.difference(base).intersection(front).area > 1e-6:
            raise ValueError("electronic extension changes protected front")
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


def rear_profile(polygon, limit, join=None):
    """Use a straight back and supporting sides, not local footprint steps."""
    join = limit-2 if join is None else join
    points = [(x, -y) for x, y in polygon.exterior.coords[:-1]]
    pts = clip_plane(points, (0, 1), limit)
    left_pts = clip_plane(points, (0, 1), join)
    seam = [x for x, y in pts if abs(y-limit) < 1e-6]
    left_seam = [x for x, y in left_pts if abs(y-join) < 1e-6]
    if len(seam) < 2 or len(left_seam) < 2:
        raise ValueError("case profile has no protected front section")
    x0, x1 = min(x for x, y in pts), max(x for x, y in pts)
    y0 = min(y for x, y in pts)
    lo, hi = min(left_seam), max(seam)
    left = max((lo-x)/(join-y) for x, y in left_pts if y < join-1e-8)
    right = max((x-hi)/(limit-y) for x, y in pts if y < limit-1e-8)
    # Do not truncate the long outer side at the footprint's X maximum:
    # continuing the support line removes the shallow kink at the front.
    x1 = max(x1, hi+right*(limit-y0))
    profile = [(x0, y0), (x1, y0), (x1, limit), (x0, limit)]
    profile = clip_plane(profile, (-1, left), -lo+left*join)
    # One outer rear chamfer bounds unused corner space.
    for nx, ny in ((1, right), (1, -1)):
        profile = clip_plane(profile, (nx, ny), max(x*nx+y*ny for x, y in pts))
    result = MultiPoint([(x, -y) for x, y in profile]).convex_hull
    if result.geom_type != "Polygon" or result.area <= 1e-6:
        raise ValueError("invalid case rear profile")
    return orient(result, 1)


def soften_concave(polygon, limit, distance):
    """Fill re-entrant outside corners with a tangent quadratic transition.

    Trim at most one wall thickness along adjacent edges and stop before the
    protected front. The cavity stays unchanged, so no wall is thinned.
    """
    points = [(x, -y) for x, y in orient(polygon.simplify(1e-8), -1).exterior.coords[:-1]]
    result = []
    for i, p in enumerate(points):
        prev, nxt = points[i-1], points[(i+1) % len(points)]
        u, v = tuple(a-b for a, b in zip(prev, p)), tuple(a-b for a, b in zip(nxt, p))
        a, b = hypot(*u), hypot(*v)
        if p[1] >= limit-1e-7 or u[0]*v[1]-u[1]*v[0] <= 1e-7 or min(a, b) < 1e-7:
            result.append(p)
            continue
        d = min(distance, a/3, b/3, *((limit-p[1])*length/w[1]
                for w, length in ((u, a), (v, b)) if w[1] > 0))
        if d < .05:
            result.append(p)
            continue
        x = tuple(n+w*d/a for n, w in zip(p, u))
        y = tuple(n+w*d/b for n, w in zip(p, v))
        for j in range(6):
            t = j/5
            result.append(tuple((1-t)**2*s+2*t*(1-t)*n+t*t*e
                                for s, n, e in zip(x, p, y)))
    rounded = orient(Polygon([(x, -y) for x, y in result]), 1)
    if not rounded.is_valid or polygon.difference(rounded).area > 1e-6:
        raise ValueError("invalid outer corner transition")
    return rounded


def case_plan(parts, axis, d, e, case, reference_parts, reference_dims, wall=2):
    """Recalculate only required footprints, including when a component moves inward."""
    margin = d["side"]
    if not d["front"] == d["back"] == margin or margin <= wall+.5:
        raise ValueError("C4 requires equal margins above 2.5 mm")
    clearance = case.get("c4_front_clearance_xy_mm", [])
    protected = case["c4_bay"]["protected_front_y_mm"]
    base = envelope(parts, axis, margin, clearance)
    reference = envelope(reference_parts, axis, reference_dims["side"], clearance)
    x0, y0, x1, _ = base.union(reference).bounds
    if y0 < -protected:
        front = box(x0-1, y0-1, x1+1, -protected)
        if base.symmetric_difference(reference).intersection(front).area > 1e-6:
            raise ValueError("case changes protected C4 front contour")
    regions = {"outer": base, "inner": envelope(parts, axis, margin-wall, clearance),
               "pcb": envelope(parts, axis, margin-wall-.5, clearance)}
    counts = dict.fromkeys(regions, 0)
    def grow(name, required):
        regions[name], changed = extend_region(regions[name], required, protected)
        counts[name] += int(changed)
    # The AA holder and its two terminal supports share one inner-side bay
    # with the controller. Derive the rectangle from both editable poses.
    bw, bl = e["battery_bay_mm"]
    battery = rectangle(e["battery"], bw, -bl/2, bl/2)
    w, length, _ = e["bmp_board_mm"]
    controller = rectangle(e["controller"], w, -.08, length, .5)
    x0, y0, x1, y1 = battery.union(controller).bounds
    # Check the unrounded storage bay before designing the exterior.
    extend_region(base, box(x0-wall, y0-wall, x1+wall, y1+wall), protected)
    grow("inner", box(x0, y0, x1, y1))
    grow("pcb", box(x0+.5, y0+.5, x1-.5, y1-.5))
    # Only the rear cavity is shaped. Stop a wall thickness before the
    # protected section so the rounded outer offset cannot change it.
    # Start the transition early enough to soften the outside corner,
    # but never before the required battery/controller bay ends.
    join = min(protected-wall, max(protected-2*wall, -y0+.1))
    profile = rear_profile(regions["inner"], protected-wall, join)
    regions["inner"], _ = extend_region(regions["inner"], profile, protected)
    rounded = MultiPoint([(x+wall*cos(i*pi/10), y+wall*sin(i*pi/10))
                          for x, y in profile.exterior.coords[:-1]
                          for i in range(20)]).convex_hull
    grow("outer", rounded)
    regions["outer"], _ = extend_region(
        regions["outer"], soften_concave(regions["outer"], protected, wall), protected)
    outer, inner, pcb = (regions[name] for name in ("outer", "inner", "pcb"))
    if inner.difference(outer).area > 1e-6 or pcb.difference(inner).area > 1e-6:
        raise ValueError("electronic extension has incompatible wall or PCB outline")
    x0, y0, x1, y1 = outer.bounds
    if x1-x0 > case["printer_build_volume_mm"][0]+1e-6 or y1-y0 > case["printer_build_volume_mm"][1]+1e-6:
        raise ValueError("electronic extension exceeds printer build volume")
    min_wall = outer.boundary.distance(inner.boundary)
    if min_wall < wall*cos(pi/20)-1e-4:
        raise ValueError(f"case wall too thin: {min_wall:.6f} mm")
    return {"base": base, **regions, "counts": counts, "minimum_wall_mm": min_wall}
