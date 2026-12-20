"""Vertical, bottom-integral square posts; no external or moving fasteners."""
from build123d import Axis, Box, Pos, Rot, chamfer, fillet

from scripts.plate import volume_intersection


def pose(side, axis, xy, i):
    x,y = xy
    angle = (90,0,180,-90)[i]  # local +Y faces outwards
    if side == "left":
        x, angle = axis-x, -angle
    return Pos(x,-y)*Rot(Z=angle)


def fasten(upper, bottom, outside, floor, deck, side, axis, trial, web):
    p = trial["press_fit"]
    shaft, insertion, depth = (p[k] for k in ("shaft_mm", "insertion_mm", "depth_mm"))
    lead = p["tip_chamfer_mm"]
    width, thickness = p["push_slot_mm"]
    boss = shaft+2*web
    # Local +Y points outwards. The three short bosses cover their adjacent
    # push slots. The fourth must leave both the USB and AA door accessible.
    offset = shaft/2+web+thickness/2
    if len(p["centers_xy_mm"]) != 4 or not 0 < lead < insertion < depth:
        raise ValueError("invalid press fit or PCB relief")

    def box(w, d, lo, hi):
        return Pos(Z=(lo+hi)/2)*Box(w, d, hi-lo)

    def contains(host, probe, what):
        if abs(probe.volume-volume_intersection(host,probe))>1e-5:
            raise ValueError(f"{side}: {what}")

    for i,xy in enumerate(p["centers_xy_mm"]):
        loc = pose(side,axis,xy,i)
        usb = i==0
        seat = deck-p["usb_seat_below_deck_mm"] if usb else floor
        if seat+depth+web > deck:
            raise ValueError("blind socket reaches top plate")
        # The tall post runs between the USB plug and AA lid. Give its
        # exposed shank clearance, not a second press fit in the sidewall.
        if usb:
            loose = shaft+2*trial["bottom_wall_gap_mm"]
            upper -= loc*box(loose,loose,floor-.1,seat)
            push = pose(side,axis,p["usb_push_xy_mm"],i)
            pad = push*box(width+2*web,thickness+.7,floor,deck)
            contains(outside,pad,"push pad outside wall")
            upper += pad
        else:
            push = loc*Pos(Y=offset)
        extra = 0 if usb else thickness+web/2
        body = Pos(Y=extra/2)*box(boss,boss+extra,seat,deck)
        if i != 1:  # Match the router radius on the two PCB-facing corners.
            body = fillet(body.edges().filter_by(Axis.Z).group_by(Axis.Y)[0],
                          trial["pcb_cut_radius_mm"])
        body = loc*body
        contains(outside,body,"press-fit boss outside wall")
        upper += body
        upper -= loc*box(shaft,shaft,seat-.1,seat+depth)
        post = box(shaft,shaft,floor,seat+insertion)
        post = loc*chamfer(post.edges().group_by(Axis.Z)[-1],lead)
        contains(bottom,loc*box(shaft,shaft,0,floor),"post has no solid foot")
        bottom += post
        slot = push*box(width,thickness,0,floor)
        contains(bottom,slot,"push slot outside floor")
        contains(upper,push*box(width+web,thickness+.7,floor,floor+web),
                 "push slot not backed by solid shell")
        bottom -= slot
    return upper.clean(),bottom.clean()


def board_relief(pcb, side, axis, trial, web, deck):
    p = trial["press_fit"]
    span = p["shaft_mm"]+2*(web+trial["pcb_edge_clearance_mm"])
    radius = trial["pcb_cut_radius_mm"]
    if radius > trial["pcb_edge_clearance_mm"]:
        raise ValueError("corner radius erodes PCB assembly gap")
    for i,xy in enumerate(p["centers_xy_mm"]):
        if i == 1:  # The rear pinky-side boss remains outside the PCB.
            continue
        loc = pose(side,axis,xy,i)
        relief = loc*Pos(0,web,deck/2)*Box(span,span+2*web,deck)
        pcb -= fillet(relief.edges().filter_by(Axis.Z),radius)
    return pcb
