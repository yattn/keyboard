"""Shared C4 planar enclosure geometry (CAD coordinates, millimetres)."""
from math import cos, sin, pi, radians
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
    bw, bl = e["battery_opening_mm"]
    battery = e["battery"]
    if rectangle(battery, bw, -bl/2, bl/2).difference(regions["inner"]).area > 1e-6:
        grow("inner", rectangle(battery, bw, -bl/2, bl/2, .25))
        grow("outer", rectangle(battery, bw, -bl/2, bl/2, wall+.25))
    w, length, _ = e["bmp_board_mm"]
    bmp = e["controller"]
    required = rectangle(bmp, w, -.08, length)
    if any(required.difference(regions[name]).area > 1e-6 for name in ("inner", "pcb")):
        grow("pcb", required)
        grow("inner", rectangle(bmp, w, -.08, length, .5))
        grow("outer", rectangle(bmp, w, -.08, length, wall+.5))
    outer, inner, pcb = (regions[name] for name in ("outer", "inner", "pcb"))
    if inner.difference(outer).area > 1e-6 or pcb.difference(inner).area > 1e-6:
        raise ValueError("electronic extension has incompatible wall or PCB outline")
    if any(abs(a-b)>1e-6 for a,b in zip(outer.bounds, base.bounds)):
        raise ValueError("electronic extension changes overall case dimensions")
    min_wall = outer.boundary.distance(inner.boundary)
    if min_wall < wall*cos(pi/20)-1e-4:
        raise ValueError(f"case wall too thin: {min_wall:.6f} mm")
    return {"base": base, **regions, "counts": counts, "minimum_wall_mm": min_wall}
