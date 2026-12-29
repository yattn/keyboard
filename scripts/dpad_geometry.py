"""Saturn B detachable dome; Z=0 is the PCB contact plane."""
from math import atan2, degrees, hypot

from build123d import Axis, Box, Edge, Face, Pos, Rot, Sphere, Wire, chamfer, extrude, fillet

from scripts.enclosure import cylinder
from scripts.layout import dpad_face_segments

PIVOT = 5.0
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


def rolled_top(part, bevel, blend):
    # A 45 degree ramp with tangent ends keeps a large flat bed contact.
    z = part.bounding_box().max.Z
    part = chamfer(part.edges().group_by(Axis.Z)[-1], bevel)
    rims = [e for e in part.edges() if e.bounding_box().size.Z < 1e-5
            and e.center().Z >= z-bevel-1e-5]
    return fillet(rims, blend)


def upper_cut(d, z0, z1):
    cut = [cross(SLOT_WIDTH, SLOT_SPAN, z0, z1)+cylinder(6.4, z0, z1)]
    w = d["peg_width_mm"]
    cut.extend(Pos(x, y)*box(w, w, z0, z1) for x, y in pegs())
    return cut


def geometry(d, *, fitted=False):
    # Keep the spherical bearing, disc and central joint at their original heights.
    def sphere(r):
        return Pos(Z=PIVOT)*Sphere(r)

    def clip(s, lo, hi):
        return s & box(48, 48, lo, hi)

    pin, deck = d["peg_width_mm"], d["trial_deck_mm"]
    arm, foot = d["dome_arm_bottom_mm"], d["press_bottom_mm"]
    width, top = 5, 7.4
    pin_len = d["face_pin_length_mm"]
    shell = sphere(DOME_SOLID_RADIUS)-sphere(5.7)-cylinder(DOME_BORE_RADIUS, 0, 20)
    dome = clip(shell, arm, 10.3)
    shaft, lead = d["dome_pin_width_mm"], d["dome_tip_chamfer_mm"]
    tip = deck-d["dome_pin_length_mm"]
    if not 0 < shaft-2*lead < pin < shaft or not 0 < lead < d["dome_pin_length_mm"]:
        raise ValueError("D-pad dome needs a lead-in and a press-fit shank")
    peg = box(shaft, shaft, tip, deck)
    peg = chamfer(peg.edges().group_by(Axis.Z)[0], lead)
    if fitted:
        # Only the four shanks compress to the socket in the assembly model.
        peg = peg & box(pin, pin, tip, deck)
    for x, y in pegs():
        bridge = Rot(Z=degrees(atan2(y, x)))*Pos(X=8)*box(6.5, width, arm, top)
        # Integral shoulders seat on the flat deck. Their backs share the
        # arm support plane when printed upside down, with the pegs vertical.
        shoulder = box(width, width, deck, top)
        dome += (bridge-sphere(5.7))+Pos(x, y)*(shoulder+peg)
    press = (
        cross(5.2, 23.2, foot, PIVOT)
        + cylinder(5.45, foot, PIVOT)
        + clip(sphere(5.45), 4.75, 10.45)
        + cylinder(2.3, 9.5, 11.3)
        + box(pin, pin, 11.3, 11.3+pin_len)
    )
    r, z = d["cap_diameter_mm"]/2, d["cap_top_mm"]
    cap = cylinder(r, 10.9, z)+(cylinder(r, 8.95, 10.95)-cylinder(17.4, 8.9, 11))+cylinder(8.6, 9.4, z)
    cap = rolled_top(cap, d["cap_bevel_mm"], d["edge_blend_mm"])
    cap = (cap-sphere(7.2))+cylinder(2.6, 11.3, z)-box(pin, pin, 11.3, z)
    edges = []
    for segment in dpad_face_segments(d, 2):
        points = [(x, y, z) for x, y in segment]
        edges.append(Edge.make_line(*points) if len(points) == 2 else Edge.make_three_point_arc(*points))
    face = extrude(Face(Wire(edges)), amount=d["face_thickness_mm"], dir=(0, 0, 1))
    face = rolled_top(face, d["face_bevel_mm"], d["edge_blend_mm"])
    face_pin = d["face_pin_width_mm"]
    if not 0 < face_pin <= pin:
        raise ValueError("D-pad face pins must fit the cap sockets")
    for x in (-d["face_pin_offset_mm"], d["face_pin_offset_mm"]):
        cap -= Pos(X=x)*box(pin, pin, z-d["face_socket_depth_mm"], z+.1)
        face += Pos(X=x)*box(face_pin, face_pin, z-pin_len, z)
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
