"""Drop-in rear power slider for the registered C4. +Y points out of the case."""
from build123d import Axis, Cylinder, Pos, Sphere, chamfer, fillet
from scripts.plate import block


def slider_station(t, x, rear, floor, pcb_bottom):
    """Cut the guide from the open seam. The unmodified bottom retains the slide."""
    d = t["power_slider"]
    play = d["running_gap_mm"]
    stop = d["max_offset_mm"]
    grip_w, grip_h = d["grip_mm"]
    leaf_w, leaf_h, leaf_t = d["shutter_mm"]
    slot, cheek = d["fork_slot_mm"], d["cheek_mm"]
    fork = slot/2 + cheek
    tip = -t["power_switch_body_y_mm"] + d["body_gap_mm"]
    face = rear - d["rim_mm"]
    back = face - play - leaf_t
    front = rear + d["projection_mm"]
    throat = fork + stop + play
    half = grip_w/2 + stop + 2*play
    high = floor + grip_h + 3*play
    if leaf_w/2 < half + stop + 1 or floor + leaf_h < high + 1:
        raise ValueError("rear slider does not cover the opening")
    # The slot in the wall opens to the seam, as does the gap between the two fingers.
    stem = block(-throat,throat,0,back,floor-1,pcb_bottom-.1)
    track = block(-leaf_w/2-stop,leaf_w/2+stop,back-play,face,floor-1,floor+leaf_h+d["headroom_mm"])
    mouth = block(-half,half,face-.1,rear+1,floor-1,high)
    mouth = fillet(mouth.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], 2)
    tool = (stem + track + mouth).clean()

    shutter = block(-leaf_w/2,leaf_w/2,back,face-play,floor,floor+leaf_h)
    handle = block(-grip_w/2,grip_w/2,face-play,front,floor,floor+grip_h)
    handle = fillet(handle.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], 2)
    handle = fillet(handle.edges().filter_by(Axis.Y).group_by(Axis.Z)[0], 1)
    handle = fillet(handle.faces().sort_by(Axis.Y)[-1].edges(), .6)
    # Three shallow round-bottom flutes leave a broad flat print footprint.
    mid = floor + grip_h/2
    for a in (-2, 0, 2):
        groove = (Cylinder(.62, 4.4) + Pos(Z=-2.2)*Sphere(.62) + Pos(Z=2.2)*Sphere(.62))
        handle -= Pos(a,front+.14,mid)*groove
    slide = shutter + handle
    for sign in (-1, 1):
        lo,hi = sorted((sign*slot/2, sign*fork))
        finger = block(lo,hi,tip,back,floor,pcb_bottom-1)
        # Chamfer only the entrance over the lever, not the driving faces.
        entry = [e for e in finger.edges().filter_by(Axis.Y)
                 if abs(e.center().X-sign*slot/2)<.001 and e.center().Z>pcb_bottom-1.01]
        slide += chamfer(entry,.4)
    return Pos(X=x)*tool, Pos(X=x)*slide.clean()


def guide(upper, t, x, rear, floor, pcb_bottom):
    tool, slide = slider_station(t, x, rear, floor, pcb_bottom)
    upper = (upper - tool).clean()
    # Round the three exposed edges of the mouth, stopping at the seam.
    rim = [e for e in upper.edges() if abs(e.center().Y-rear)<.001
           and abs(e.center().X-x)<t["power_slider"]["shutter_mm"][0]/2
           and floor+.01<e.center().Z<pcb_bottom]
    return fillet(rim,.4).clean(), slide
