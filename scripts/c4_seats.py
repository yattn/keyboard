"""Integral supports for the unpowered fit board and detachable optical cup."""
from build123d import Box, Pos

from scripts.orbit_sensor import holder_parts
from scripts.orbit_support import seats


def board_seats(keys, floor, pcb_bottom, pcb_top, deck_z, web, gap):
    """Three non-collinear 2×3-web seats between keys; no PCB hole or fastener."""
    by_name = {p.id.split("_", 1)[1]: p for p in keys}
    # Seat on the PCB webs between MX cutouts. Left T2 mirrors right T0.
    thumb = "T2" if "T2" in by_name else "T0"
    for a, b in (("C2_R1", "C3_R1"), (thumb, "T1"), ("C0_R3", "PALM")):
        p, q = by_name[a], by_name[b]
        x, y = (p.x+q.x)/2, -(p.y+q.y)/2

        def rib(lo, hi):
            return Pos(x, y, (lo+hi)/2)*Box(2*web, 3*web, hi-lo)

        yield (rib(floor-.2, pcb_bottom), rib(pcb_top+gap, deck_z+.2),
               rib(pcb_bottom, pcb_top))


def cup_seats(cup, ball, orbit, g, web, gap, height):
    """Opposed stops at the feet and sensor wedge register XY and yaw."""
    z = orbit["sensor_case_floor_mm"]
    x, y = ball.x, -ball.y
    width = 2*cup.bounding_box().size.X
    foot = (cup & (Pos(x, y, z+height/2)*Box(width, width, height))).bounding_box()
    sensor = holder_parts(orbit)[0].bounding_box()
    pad_x = x+seats(g)[1][0]
    t = gap+web/2
    for sign in (-1, 1):
        end = foot.min if sign == -1 else foot.max
        edge = sensor.max if sign == -1 else sensor.min
        yield Pos(end.X+sign*t, y, z+height/2)*Box(web, 4*web, height)
        yield Pos(pad_x, end.Y+sign*t, z+height/2)*Box(4*web, web, height)
        yield Pos(foot.max.X-2*web, y-edge.X+sign*t, z+height/2)*Box(4*web, web, height)
