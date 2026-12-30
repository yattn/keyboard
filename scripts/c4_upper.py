"""Registered C4 perimeter and flared access to the two side controls."""
from math import ceil, hypot

from build123d import Face, GeomType, Solid, Wire
from shapely.geometry import MultiPoint


def shell_profile(foot, side, spec):
    """Offset the two long front runs, then join the five straight sides tangentially."""
    bounds = foot.bounding_box()
    inner, outer = spec["inner_rear_extension_mm"], spec["outer_extension_mm"]
    left = bounds.min.X - (inner if side == "right" else outer)
    right = bounds.max.X + (outer if side == "right" else inner)
    rear = bounds.max.Y + inner
    runs = []
    for edge in foot.edges().filter_by(GeomType.LINE):
        # Start on the USB side and preserve the B6 construction precision.
        a, b = sorted(edge.vertices(), key=lambda v: v.X, reverse=side == "left")
        dx, dy = round(b.X-a.X, 4), round(b.Y-a.Y, 4)
        if 0 < abs(dy) < abs(dx):
            slope = dy/dx
            intercept = round(a.Y, 4) - slope*round(a.X, 4)
            runs.append((edge.length, slope, intercept-spec["front_extension_mm"]*hypot(1, slope)))
    try:
        _, m, b = max(row for row in runs if row[1] < 0)
        _, n, c = max(row for row in runs if row[1] > 0)
    except ValueError as exc:
        raise ValueError("C4 shell needs two opposing front slopes") from exc
    x = (c-b)/(m-n)
    face = Face(Wire.make_polygon([(left, rear), (left, m*left+b), (x, m*x+b),
                                   (right, n*right+c), (right, rear)]))
    tip = min(face.vertices(), key=lambda v: v.Y)
    face = face.fillet_2d(spec["front_center_radius_mm"], [tip])
    corners = [v for v in face.vertices() if abs(v.X-left) < 1e-6 or abs(v.X-right) < 1e-6]
    return face.fillet_2d(spec["corner_radius_mm"], corners)


def preview_outline(profile):
    """Sample the convex CAD profile in Y-down coordinates, including the front extremum."""
    points = []
    for edge in profile.edges():
        count = ceil(edge.length/.5) if edge.geom_type == GeomType.CIRCLE else 1
        points.extend((v.X, -v.Y) for v in edge.positions([i/count for i in range(count+1)]))
    tip = min(profile.edges(), key=lambda e: e.bounding_box().min.Y)
    points.append((tip.arc_center.X, -profile.bounding_box().min.Y))
    return MultiPoint(points).convex_hull


def flare_openings(upper, foot, side, trial, pcb_bottom, refs):
    """Widen the two passages outward from the original straight throats."""
    base = foot.bounding_box()
    reach = trial["upper_shell"]["inner_rear_extension_mm"]+1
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

    for frame in (port, switch):
        upper -= Solid.make_loft([frame(0), frame(reach)], ruled=True)
    return upper.clean()
