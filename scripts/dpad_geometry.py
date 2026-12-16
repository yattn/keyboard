"""Saturn B detachable dome v1 (#140); Z=0 is the PCB contact plane."""
from math import atan2, degrees, hypot

from build123d import Box, Face, Pos, Rot, Sphere, Wire, extrude

from scripts.enclosure import cylinder
from scripts.layout import dpad_face_outline

PIVOT = 5.0
PRESS_BOTTOM = 3.8
PEG_PITCH = 7.5
SLOT_SPAN = 26.6
SLOT_WIDTH = 7.2
SLOT_RADIUS = hypot(SLOT_SPAN/2, SLOT_WIDTH/2)
DOME_SOLID_RADIUS = 7.0
DOME_BORE_RADIUS = 3.8


def box(x, y, z0, z1):
    return Pos(Z=(z0+z1)/2)*Box(x, y, z1-z0)


def cross(width, span, z0, z1):
    return box(width, span, z0, z1)+box(span, width, z0, z1)


def pegs():
    return [(x, y) for x in (-PEG_PITCH, PEG_PITCH) for y in (-PEG_PITCH, PEG_PITCH)]


def upper_cut(d, z0, z1):
    cut = [cross(SLOT_WIDTH, SLOT_SPAN, z0, z1)+cylinder(6.4, z0, z1)]
    w = d["peg_width_mm"]
    cut.extend(Pos(x, y)*box(w, w, z0, z1) for x, y in pegs())
    return cut


def geometry(d):
    # Keep the independently accepted trial surfaces and vertical pegs.
    def sphere(r):
        return Pos(Z=PIVOT)*Sphere(r)

    def clip(s, lo, hi):
        return s & box(48, 48, lo, hi)

    pin, seat = d["peg_width_mm"], d["dome_seat_mm"]
    pin_len = d["face_pin_length_mm"]
    shell = sphere(DOME_SOLID_RADIUS)-sphere(5.7)-cylinder(DOME_BORE_RADIUS, 0, 20)
    dome = clip(shell, seat, 10.3)
    for x, y in pegs():
        bridge = Rot(Z=degrees(atan2(y, x)))*Pos(X=8)*box(6.5, 5, seat, 7.4)
        dome += (bridge-sphere(5.7))+Pos(x, y)*box(pin, pin, seat-pin_len, seat)
    press = (
        cross(5.2, 23.2, PRESS_BOTTOM, PIVOT)
        + cylinder(5.45, PRESS_BOTTOM, PIVOT)
        + clip(sphere(5.45), 4.75, 10.45)
        + cylinder(2.3, 9.5, 11.3)
        + box(pin, pin, 11.3, 11.3+pin_len)
    )
    r, z = d["cap_diameter_mm"]/2, d["cap_top_mm"]
    cap = cylinder(r, 10.9, z)+(cylinder(r, 8.95, 10.95)-cylinder(17.4, 8.9, 11))+cylinder(8.6, 9.4, z)
    cap = (cap-sphere(7.2))+cylinder(2.6, 11.3, z)-box(pin, pin, 11.3, z)
    face = extrude(Face(Wire.make_polygon([(x, y, z) for x, y in dpad_face_outline(d)], close=True)),
                   amount=d["face_thickness_mm"], dir=(0, 0, 1))
    for x in (-d["face_pin_offset_mm"], d["face_pin_offset_mm"]):
        cap -= Pos(X=x)*box(pin, pin, z-d["face_socket_depth_mm"], z+.1)
        face += Pos(X=x)*box(pin, pin, z-pin_len, z)
    return {name: part.clean() for name, part in dict(cap=cap, face=face, press=press, dome=dome).items()}


def print_pose(name, part):
    # The same orientations as the accepted v1; peg lengths grow in print Z.
    if name in ("cap", "face", "dome"):
        part = Rot(X=180)*part
    bounds = part.bounding_box()
    # Keep print pieces centred and use a sub-micron neutral Z lift so that
    # STL float conversion does not split coincident vertices around Z=0.
    center = bounds.center()
    return Pos(-center.X, -center.Y, 1e-6-bounds.min.Z)*part


def tilt(angle, azimuth=0, yaw=0, shift=(0, 0, 0)):
    return (Pos(*shift)*Pos(Z=PIVOT)*Rot(Z=azimuth)*Rot(Y=angle)
            *Rot(Z=yaw-azimuth)*Pos(Z=-PIVOT))
