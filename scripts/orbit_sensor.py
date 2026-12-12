"""Three-point support and inclined sensor holder fit-test parts."""
import argparse
from math import cos, sin, pi, radians
from pathlib import Path

from build123d import Box, Cylinder, Face, Pos, Rot, Sphere, Wire, extrude
from shapely.geometry import MultiPoint

from scripts.layout import ROOT, number, read_yaml
from scripts.candidate import default_shape
from scripts.orbit_support import geometry, seats, seat_post, seat_coupon, coupon_diameters, seat_name
from scripts.plate import check_solid, save, settings


def holder_parts(data):
    """Shared blank and stepped clearances in the optical coordinate system."""
    # x: cross-slot, y: insertion, z: optical axis. Both insertion ends open.
    # Common reference recesses: 2.8mm, 2.5mm, 7.8mm, aperture 5x12mm.
    # New floor and roof 1.2mm, open cable side and provisional stop position.
    def block(x0, x1, y0, y1, z0, z1):
        return Pos((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)*Box(x1-x0, y1-y0, z1-z0)

    # Module is 14x8 mm. The 12mm aperture plus one web at each end
    # determines length; the fit-tested cross-section is unchanged.
    aperture = data["sensor_aperture_length_mm"]/2
    half = aperture + data["min_web_mm"]
    return block(-7, 8.2, -half, half, 0, data["sensor_holder_depth_mm"]), (
        block(-8, 6.7, -half-1, half+1, 1.2, 4.0),
        block(-3.9, 3.9, -half-1, half+1, 4.0, 6.5),
        block(-2.5, 2.5, -aperture, aperture, 6.5, data["sensor_holder_depth_mm"]+1),
    )


def holder_pose(data, g):
    a = radians(data["sensor_tilt_deg"])
    distance = g["radius"] + data["sensor_roof_gap_mm"]
    return (Pos(distance*sin(a), 0, g["ball_center_z"]-distance*cos(a))
            * Rot(Z=-90) * Rot(X=data["sensor_tilt_deg"]) * Pos(0, 0, -data["sensor_holder_depth_mm"]))


def integrated_holder(data, g, s):
    """Direct three-point posts and a sloped sensor support, fused to the floor."""
    angle = number(data["sensor_tilt_deg"], "sensor tilt", True)
    gap = number(data["sensor_roof_gap_mm"], "roof gap", True)
    floor = number(data["sensor_case_floor_mm"], "floor", True)
    if not 0 < angle < 90:
        raise ValueError("invalid sensor tilt")
    a = radians(angle)
    radius = g["radius"]
    distance = radius + gap
    blank, cuts = holder_parts(data)
    local = blank.bounding_box()
    thickness = local.size.Z
    zc = g["ball_center_z"]
    place = holder_pose(data, g)
    blank = place * blank
    bb = blank.bounding_box()
    clearance = data["sensor_vertical_clearance_mm"]
    if bb.min.Z < floor+clearance-1e-6 or bb.max.Z > g["case_height"]-clearance+1e-6:
        raise ValueError("sensor holder exceeds provisional case clearance")

    # Support the inclined underside all the way to the common floor; 0.2mm
    # Boolean overlap lies inside the existing solid 1.2mm holder floor.
    x0 = (distance+thickness)*sin(a)+local.min.Y*cos(a)
    x1 = (distance+thickness)*sin(a)+local.max.Y*cos(a)
    z0 = zc-(distance+thickness)*cos(a)+local.min.Y*sin(a)
    z1 = zc-(distance+thickness)*cos(a)+local.max.Y*sin(a)
    y0, y1 = -local.max.X, -local.min.X
    wedge = extrude(Face(Wire.make_polygon(
        [(x0,y1,0),(x1,y1,0),(x1,y1,z1+.2),(x0,y1,z0+.2)], close=True)),
        amount=y1-y0, dir=(0,-1,0))
    # This thin common base is needed for the standalone print only. In the
    # assembled case it is inside the existing bottom, not a second floor.
    r = g["post_radius"]/cos(pi/20)
    points = [(x+r*cos(i*pi/10),y+r*sin(i*pi/10))
              for x,y in seats(g) for i in range(20)]
    points += [(x,y) for x in (x0,x1) for y in (y0,y1)]
    outline = MultiPoint(points).convex_hull
    base = extrude(Face(Wire.make_polygon([(x,y,0) for x,y in outline.exterior.coords[:-1]],
                                         close=True)), amount=floor, dir=(0,0,1))
    posts = [seat_post(g,x,y) for x,y in seats(g)]
    shape = base + wedge + blank
    for post in posts:
        shape += post
    for cut in cuts:
        shape -= place*cut
    shape = check_solid(shape, None, s)
    def clear(other):
        if (shape & other).volume > 1e-6:
            raise ValueError("sphere interference")
    clear(Pos(0, 0, zc)*Sphere(radius))
    for (x,y), post in zip(seats(g), posts):
        clear(Pos(x, y, g["contact_z"])*Sphere(g["bearing"]))
        if (post-shape).volume > 1e-6:
            raise ValueError("bearing seat wall reduced")
    return shape


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/orbit-support")
    args = p.parse_args()
    data = read_yaml(args.design/"orbit40-test.yaml")
    g, s = geometry(data, default_shape(args.design)["dimensions"]), settings(args.design)
    for diameter in coupon_diameters(data, g):
        save(seat_coupon(g, diameter, s), args.output/seat_name(diameter))
    save(integrated_holder(data, g, s), args.output/"orbit40-integrated")


if __name__ == "__main__":
    main()
