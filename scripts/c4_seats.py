"""Integral supports for the unpowered fit board."""
from build123d import Box, Pos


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
