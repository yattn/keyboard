"""Open, horizontal-only three-point support test ring, not a finished holder."""
import argparse
from math import cos, sin, radians, sqrt, pi
from pathlib import Path

from build123d import Box, Cylinder, Pos

from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, save, settings


def geometry(data):
    def get(k):
        return number(data[k], k, True)
    r = get("ball_diameter_mm") / 2
    outer = get("outer_diameter_mm") / 2
    bearing = get("support_ball_diameter_mm") / 2
    pocket = get("support_seat_diameter_mm") / 2
    a = radians(get("support_angle_below_equator_deg"))
    clearance = get("ball_bottom_clearance_mm")
    exposure = get("support_center_above_rim_mm")
    sphere_gap = get("sphere_clearance_at_rim_mm")
    mount = get("mount_hole_diameter_mm") / 2
    mount_r = get("mount_hole_center_radius_mm")
    web = get("min_web_mm")
    if not 0 < a < pi/2 or not 0 < exposure < bearing or pocket < bearing:
        raise ValueError("invalid contact angle or bearing pocket")
    zc = r + clearance
    contact_r = (r + bearing) * cos(a)
    contact_z = zc - (r + bearing) * sin(a)
    height = contact_z - exposure
    floor = contact_z - bearing
    depth = height - floor
    if not 0 < height < zc or floor < web:
        raise ValueError("invalid seat floor or rim height")
    # Largest sphere section in the body occurs at the upper rim.
    opening = sqrt(max(0, r*r - (zc-height)**2)) + sphere_gap
    if contact_r - pocket - opening < web or outer-contact_r-pocket < web:
        raise ValueError("insufficient material around support seat")
    if outer-mount_r-mount < web or mount_r-mount-opening < web:
        raise ValueError("insufficient material around mount hole")
    if sqrt(contact_r**2+mount_r**2-2*contact_r*mount_r*cos(pi/3))-pocket-mount < web:
        raise ValueError("mount and support holes too close")
    if sqrt(3)*contact_r-2*pocket < web or sqrt(3)*mount_r-2*mount < web:
        raise ValueError("holes too close")
    return dict(outer=outer, bearing=bearing, pocket=pocket, opening=opening,
                height=height, depth=depth, contact_r=contact_r,
                contact_z=contact_z, ball_center_z=zc, mount=mount, mount_r=mount_r)


def ring(g, s):
    outer, opening, height = (g[k] for k in ("outer", "opening", "height"))
    result = Cylinder(outer, height) - Cylinder(opening, height+2)
    expected = pi*(outer**2-opening**2)*height
    for i in range(3):
        a = 2*pi*i/3
        x, y = g["contact_r"]*cos(a), g["contact_r"]*sin(a)
        # Open blind pocket. A 3mm sphere sits on its floor; adhesive retention
        # and actual printed fit are evaluated separately.
        result -= Pos(x, y, height/2-g["depth"]/2+.5) * Cylinder(g["pocket"], g["depth"]+1)
        expected -= pi*g["pocket"]**2*g["depth"]
        a += pi/3
        x, y = g["mount_r"]*cos(a), g["mount_r"]*sin(a)
        result -= Pos(x,y,0) * Cylinder(g["mount"],height+2)
        expected -= pi*g["mount"]**2*height
    return check_solid(result, expected, s)


def seat_coupon(g, diameter, s):
    """Match ring height, pocket depth and upward-facing print orientation."""
    radius = number(diameter, "coupon seat diameter", True) / 2
    height, depth = g["height"], g["depth"]
    width = 8
    if radius < g["bearing"] or width/2-radius < s.web:
        raise ValueError("invalid support seat coupon diameter")
    result = Box(width, width, height) - Pos(0, 0, height/2-depth/2+.5) * Cylinder(radius, depth+1)
    return check_solid(result, width**2*height-pi*radius**2*depth, s)


def coupon_diameters(data, g):
    values = tuple(number(v, "coupon seat diameter", True) for v in data["support_seat_coupon_diameters_mm"])
    if not values or len({f"{v:.2f}" for v in values}) != len(values) or 2*g["pocket"] not in values:
        raise ValueError("coupon diameters must be distinct and include the current seat")
    return values


def seat_name(diameter):
    return f"seat-{diameter:.2f}mm".replace(".", "p")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/orbit-support")
    args = p.parse_args()
    data = read_yaml(args.design/"orbit40-test.yaml")
    g = geometry(data)
    s = settings(args.design)
    coupons = [(v, seat_coupon(g, v, s)) for v in coupon_diameters(data, g)]
    print("Provisional ring dimensions:", g)
    save(ring(g, s), args.output/"orbit-support")
    for diameter, shape in coupons:
        save(shape, args.output/seat_name(diameter))


if __name__ == "__main__":
    main()
