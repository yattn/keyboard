"""Registered C4 perimeter and rounded USB access."""
from math import ceil, hypot

from build123d import Axis, Box, Face, GeomType, Pos, Wire, fillet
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


def usb_passage(access, spec):
    """Registered USB ports face along X. Keep the plug path separate from the cut."""
    b = access.bounding_box()
    width, height, radius = spec["usb_opening_mm"]
    bore = Pos(b.center()) * Box(b.size.X, width, height)
    plug = fillet(access.edges().filter_by(Axis.X), spec["usb_access_radius_mm"])
    return plug, fillet(bore.edges().filter_by(Axis.X), radius)


def round_usb_rim(upper, side, spec, access):
    """Follow the tangent chain over the flat side and the R16 corner."""
    b = upper.bounding_box()
    x = b.min.X if side == "right" else b.max.X
    center = access.bounding_box().center()
    width, height, _ = spec["usb_opening_mm"]
    rim = [e for e in upper.edges().filter_by(Axis.Y)
           if abs(e.center().X-x) < .001 and abs(e.center().Y-center.Y) < width/2
           and abs(e.center().Z-center.Z-height/2) < .001]
    if len(rim) != 1:
        raise ValueError("cannot locate the outer USB rim")
    return fillet(rim, spec["usb_rim_mm"]).clean()
