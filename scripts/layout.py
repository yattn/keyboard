"""Shared layout geometry and YAML input validation."""
from dataclasses import dataclass
from math import asin, cos, isfinite, pi, radians, sin
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(f"duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def read_yaml(path):
    with path.open(encoding="utf-8") as stream:
        data = yaml.load(stream, Loader=UniqueLoader)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected mapping")
    return data


def number(value, name, positive=False):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{name}: expected finite number")
    if positive and value <= 0:
        raise ValueError(f"{name}: expected positive number")
    return float(value)


def dpad_landing_radius(d, web):
    """Continuous PCB support under all four contacts, including the minimum web."""
    return d["contact_radius_mm"]+d["foot_diameter_mm"]/2+web


def dpad_projection(d):
    """Total height above the surrounding deck, including the separate face."""
    return d["cap_top_mm"] - d["trial_deck_mm"] + d["face_thickness_mm"]


def dpad_face_segments(d, steps):
    """Tangent arcs and straights shared by exact CAD and the editor."""
    r = d["cap_diameter_mm"]/2 - d["face_edge_margin_mm"]
    a, c = d["face_arm_width_mm"]/2, d["face_corner_radius_mm"]
    t = d["face_tip_radius_mm"]
    if not (0 < t < a < r and 0 < c and (a+c)**2+(a-t)**2 < (r-t)**2):
        raise ValueError("invalid D-pad face outline")
    angle = asin((a-t)/(r-t))
    x = (r-t)*cos(angle)

    def arc(cx, cy, radius, start, end):
        angles = (start+(end-start)*i/steps for i in range(steps+1))
        return [(cx+radius*cos(b), cy+radius*sin(b)) for b in angles]

    quarter = [arc(x, t-a, t, -pi/2, -angle),
               arc(0, 0, r, -angle, angle),
               arc(x, a-t, t, angle, pi/2),
               [(x, a), (a+c, a)],
               arc(a+c, a+c, c, -pi/2, -pi),
               [(a, a+c), (a, x)]]
    for _ in range(4):
        yield from quarter
        quarter = [[(-v, u) for u, v in segment] for segment in quarter]


def dpad_face_outline(d):
    return [p for segment in dpad_face_segments(d, 8) for p in segment[:-1]]


@dataclass(frozen=True)
class Part:
    id: str
    side: str
    kind: str
    x: float
    y: float
    width: float
    height: float
    angle: float = 0.0

    def check(self):
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("part ID must be nonempty text")
        for field in ("x", "y", "width", "height", "angle"):
            number(getattr(self, field), f"{self.id}.{field}", field in ("width", "height"))


def aa_terminal_top(e, floor, contacts):
    """Upper bound of the insulated, slightly tilted contact and guides."""
    center = floor+e["battery_insulation_space_mm"]+e["battery_cell_mm"][1]/2+contacts["offset_z_mm"]
    r = contacts["plate_width_mm"]/2
    angle = radians(contacts["tilt_deg"])
    return max(center+(r+contacts["insulation_mm"])*(cos(angle)+sin(angle)),
               center+r+e["battery_insulation_space_mm"])


def aa_pcb_notch(e, trial, panel):
    """Allow for the terminal end walls and lateral play of the integrated AA bottom."""
    gap = trial["pcb_edge_clearance_mm"]
    return [e["battery_hatch_mm"][0] + 2*gap,
            e["battery_opening_mm"][1] + 2*(panel + gap)]


def usb_wall_limit(case):
    """Right-hand outside limit leaving a full web beyond the loose post slot."""
    t = case["mechanical_trial"]
    fit = t["press_fit"]
    x, y = fit["centers_xy_mm"][0]
    return x-fit["shaft_mm"]/2-t["bottom_wall_gap_mm"]-case["prototype_plate"]["min_web_mm"], y


def power_switch_support(case, margin=0):
    """K3 locator webs and terminal lands, in right-side design coordinates."""
    t = case["mechanical_trial"]
    x = t["power_switch_x_mm"]
    y = t["power_switch_body_y_mm"] + t["power_switch_body_mm"][1]/2
    pitch, bore, _, _ = t["power_switch_locators_mm"]
    edge = bore/2 + case["prototype_plate"]["min_web_mm"] + margin
    half = pitch/2 + edge
    rear, front = y-edge, y+t["power_switch_pad_y_mm"][1]+margin
    return [(x-half,rear), (x+half,rear), (x+half,front), (x-half,front)]


def corners(p):
    a = radians(p.angle)
    c, s = cos(a), sin(a)
    return [(p.x + x*c - y*s, p.y + x*s + y*c)
            for x, y in ((-p.width/2, -p.height/2), (p.width/2, -p.height/2),
                         (p.width/2, p.height/2), (-p.width/2, p.height/2))]


def overlaps(a, b):
    """Top-view envelope overlap; touching edges are allowed."""
    circular = ("ball", "dpad")
    if a.kind in circular and b.kind in circular:
        return (a.x-b.x)**2 + (a.y-b.y)**2 < ((a.width+b.width)/2)**2 - 1e-8
    if a.kind in circular or b.kind in circular:
        if b.kind in circular:
            a, b = b, a
        angle = radians(-b.angle)
        dx, dy = a.x-b.x, a.y-b.y
        x = dx*cos(angle) - dy*sin(angle)
        y = dx*sin(angle) + dy*cos(angle)
        ex = max(abs(x)-b.width/2, 0)
        ey = max(abs(y)-b.height/2, 0)
        return ex*ex + ey*ey < (a.width/2)**2 - 1e-8
    ac, bc = corners(a), corners(b)
    for p in (a, b):
        angle = radians(p.angle)
        for ux, uy in ((cos(angle), sin(angle)), (-sin(angle), cos(angle))):
            ap = [x*ux+y*uy for x, y in ac]
            bp = [x*ux+y*uy for x, y in bc]
            if min(max(ap), max(bp)) - max(min(ap), min(bp)) <= 1e-8:
                return False
    return True
