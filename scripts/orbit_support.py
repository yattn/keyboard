"""Three-point support geometry and bearing-seat coupons for the integrated holder."""
from math import cos, sin, radians, sqrt, pi

from build123d import Cylinder, Pos

from scripts.layout import number
from scripts.plate import check_solid


def geometry(data, dimensions):
    def get(k):
        return number(data[k], k, True)
    r = get("ball_diameter_mm") / 2
    bearing = get("support_ball_diameter_mm") / 2
    pocket = get("support_seat_diameter_mm") / 2
    a = radians(get("support_angle_below_equator_deg"))
    exposure = get("support_center_above_rim_mm")
    sphere_gap = get("sphere_clearance_at_rim_mm")
    web = get("min_web_mm")
    if not 0 < a < pi/2 or not 0 < exposure < bearing or pocket < bearing:
        raise ValueError("invalid contact angle or bearing pocket")
    case_height = dimensions["height"]
    zc = case_height + dimensions["exposure"] - r
    if zc-r <= data["sensor_case_floor_mm"]:
        raise ValueError("ball meets case floor")
    contact_r = (r + bearing) * cos(a)
    contact_z = zc - (r + bearing) * sin(a)
    height = contact_z - exposure
    floor = contact_z - bearing
    depth = height - floor
    if not 0 < height < zc or floor < data["sensor_case_floor_mm"] + web:
        raise ValueError("invalid seat floor or rim height")
    # Largest sphere section in the body occurs at the upper rim.
    opening = sqrt(max(0, r*r - (zc-height)**2)) + sphere_gap
    if contact_r - pocket - opening < web:
        raise ValueError("insufficient material around support seat")
    if sqrt(3)*contact_r-2*(pocket+web) <= 0:
        raise ValueError("support holes too close")
    return dict(bearing=bearing, pocket=pocket, post_radius=pocket+web, opening=opening,
                height=height, depth=depth, contact_r=contact_r,
                contact_z=contact_z, ball_center_z=zc, radius=r, case_height=case_height)


def seats(g):
    """Centres of the three bearing seats in the assembly plane."""
    return [(g["contact_r"]*cos(i*2*pi/3), g["contact_r"]*sin(i*2*pi/3)) for i in range(3)]


def seat_post(g, x, y):
    """A support post with a blind pocket, joined directly to the case floor."""
    h, depth = g["height"], g["depth"]
    return (Pos(x, y, h/2)*Cylinder(g["post_radius"], h)
            - Pos(x, y, h-depth/2+.5)*Cylinder(g["pocket"], depth+1))


def seat_coupon(g, diameter, s):
    """Match post height, pocket depth and upward-facing print orientation."""
    radius = number(diameter, "coupon seat diameter", True) / 2
    height, depth = g["height"], g["depth"]
    web = g["post_radius"]-g["pocket"]
    if radius < g["bearing"] or g["contact_r"]-radius-g["opening"] < web:
        raise ValueError("invalid support seat coupon diameter")
    # Reuse the real post geometry, not an unrelated square coupon.
    post_radius = radius+web
    result = seat_post({**g, "pocket": radius, "post_radius": post_radius}, 0, 0)
    return check_solid(result, pi*(post_radius**2*height-radius**2*depth), s)


def coupon_diameters(data, g):
    values = tuple(number(v, "coupon seat diameter", True) for v in data["support_seat_coupon_diameters_mm"])
    if not values or len({f"{v:.2f}" for v in values}) != len(values) or 2*g["pocket"] not in values:
        raise ValueError("coupon diameters must be distinct and include the current seat")
    return values


def seat_name(diameter):
    return f"seat-{diameter:.2f}mm".replace(".", "p")

