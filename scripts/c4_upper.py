"""Common C4 shell perimeter around the fitted interior."""
from math import ceil, hypot, radians, tan

from build123d import Axis, Face, GeomType, Pos, Solid, Wire, extrude
from shapely.geometry import MultiPoint


def shell_profile(foot, side, spec):
    """Keep the USB corner fixed. Both tapered sides are tangents to that circle."""
    bounds = foot.bounding_box()
    # Work with the USB side at low X for both halves.
    sign = 1 if side == "right" else -1
    inner = (bounds.min.X if side == "right" else -bounds.max.X) - spec["inner_rear_extension_mm"]
    outer = (bounds.max.X if side == "right" else -bounds.min.X) + spec["outer_extension_mm"]
    radius = spec["corner_radius_mm"]
    cx, cy = inner+radius, bounds.max.Y+spec["inner_rear_extension_mm"]-radius
    # Battery side x = u - k*y, rear y = v - t*x.
    k, t = tan(radians(spec["inner_taper_deg"])), tan(radians(spec["rear_taper_deg"]))
    u = cx+k*cy-radius*hypot(1, k)
    v = cy+t*cx+radius*hypot(1, t)
    rear_x = (u-k*v)/(1-k*t)

    # Offset the two original front runs along their normals.
    runs = []
    for edge in foot.edges().filter_by(GeomType.LINE):
        a, b = sorted(edge.vertices(), key=lambda p: sign*p.X)
        dx, dy = round(sign*(b.X-a.X), 4), round(b.Y-a.Y, 4)
        if 0 < abs(dy) < dx:
            slope = dy/dx
            intercept = round(a.Y, 4) - slope*round(sign*a.X, 4)
            runs.append((edge.length, slope, intercept-spec["front_extension_mm"]*hypot(1, slope)))
    try:
        _, m, b = max(row for row in runs if row[1] < 0)
        _, n, c = max(row for row in runs if row[1] > 0)
    except ValueError as exc:
        raise ValueError("C4 shell needs two opposing front slopes") from exc
    front_x = (u-k*b)/(1+k*m)
    x = (c-b)/(m-n)
    face = Face(Wire.make_polygon([(sign*rear_x, v-t*rear_x), (sign*front_x, m*front_x+b),
                                   (sign*x, m*x+b), (sign*outer, n*outer+c), (sign*outer, v-t*outer)]))
    tip = min(face.vertices(), key=lambda p: p.Y)
    face = face.fillet_2d(radius, [p for p in face.vertices() if not p.is_same(tip)])
    return face.fillet_2d(spec["front_center_radius_mm"], [min(face.vertices(), key=lambda p: p.Y)])


def preview_outline(profile):
    """Sample the convex CAD profile in Y-down coordinates, including the arc extrema."""
    points = []
    for edge in profile.edges():
        count = ceil(edge.length/.5) if edge.geom_type == GeomType.CIRCLE else 1
        points.extend((v.X, -v.Y) for v in edge.positions([i/count for i in range(count+1)]))
        if edge.geom_type == GeomType.CIRCLE:
            # The USB corner now contains both its X and Y extrema inside the arc.
            box, center = edge.bounding_box(), edge.arc_center
            if box.min.X < center.X < box.max.X:
                points.append((center.X, -max((box.min.Y, box.max.Y), key=lambda y: abs(y-center.Y))))
            if box.min.Y < center.Y < box.max.Y:
                points.append((max((box.min.X, box.max.X), key=lambda x: abs(x-center.X)), -center.Y))
    return MultiPoint(points).convex_hull


def extend_shell(upper, bottom, foot, deck, side, trial, floor, pcb_bottom, refs):
    """Add only the extra perimeter. The USB and switch throats stay at the old wall."""
    spec = trial["upper_shell"]
    profile = shell_profile(foot, side, spec)
    base = foot.bounding_box()
    top = deck.bounding_box()
    stock = Pos(Z=floor)*extrude(profile, amount=top.max.Z-floor, dir=(0, 0, 1))
    stock = stock.fillet(spec["top_edge_radius_mm"], stock.faces().sort_by(Axis.Z)[-1].edges())
    original = deck + Pos(Z=floor)*extrude(foot, amount=top.min.Z-floor, dir=(0, 0, 1))
    if sum(s.volume for s in (original-stock).solids()) > 1e-6:
        raise ValueError("C4 upper would cut into the original shell")

    usb = refs["usb-access"].bounding_box()
    origin = base.min.X if side == "right" else base.max.X
    switch_x = refs["power-switch"].bounding_box().center().X

    def port(d):
        x = origin-d if side == "right" else origin+d
        return Wire.make_polygon([(x, usb.center().Y+i*(usb.size.Y+d)/2,
                                   usb.center().Z+j*(usb.size.Z+d)/2)
                                  for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

    def switch(d):
        y = base.max.Y+d
        half = trial["power_switch_access_width_mm"]/2 + 2*d
        z = pcb_bottom-.1+d
        return Wire.make_polygon([(switch_x-half, y, 0), (switch_x+half, y, 0),
                                  (switch_x+half, y, z), (switch_x-half, y, z)])

    rim = stock-original
    for frame in (port, switch):
        rim -= Solid.make_loft([frame(0), frame(spec["inner_rear_extension_mm"]+1)], ruled=True)
    # Add only the flat border, keeping the hatch, release slots and posts intact.
    border = extrude(profile-foot, amount=floor, dir=(0, 0, 1))
    return (upper+rim).clean(), (bottom+border).clean(), profile
