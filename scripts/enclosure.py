"""Printed closures and the cup for the split enclosure. Dimensions are nominal, in mm."""
from math import cos, hypot, radians, sin, sqrt

from build123d import Axis, Box, Compound, Cone, Cylinder, Face, Pos, Rot, Sphere, Wire, extrude

from scripts.orbit_sensor import holder_parts, holder_pose
from scripts.orbit_support import seats


def volume_intersection(a, b):
    # A broad-phase bound only rejects disjoint shapes. The overlap volume
    # still uses the exact solid boolean; this bound does not size any part.
    aa, bb = a.bounding_box(optimal=False), b.bounding_box(optimal=False)
    if any(getattr(aa.max, k) <= getattr(bb.min, k) + 1e-7 or
           getattr(bb.max, k) <= getattr(aa.min, k) + 1e-7 for k in ('X', 'Y', 'Z')):
        return 0.0
    intersection = a & b
    if intersection is None:
        return 0.0
    return sum(v.volume for v in intersection) if isinstance(intersection,list) else intersection.volume


def cylinder(r, lo, hi):
    return Pos(0, 0, (lo + hi) / 2) * Cylinder(r, hi - lo)


def dpad_cap(radius, half_cross, relief, lo, hi):
    cap = cylinder(radius, lo, hi)
    width = radius-half_cross+.2
    for x in (-1, 1):
        for y in (-1, 1):
            cap -= Pos(x*(half_cross+width/2), y*(half_cross+width/2),
                       hi-relief/2+.5)*Box(width, width, relief+1)
    return cap


def cone(r0, r1, lo, hi):
    return Pos(0, 0, (lo + hi) / 2) * Cone(r0, r1, hi - lo)


def shell_blank(core_xy, radius, wall, deck_z, plate, edge_radius, web):
    """Exact parallel arcs from the same core used by the polygon preview."""
    core = Wire.make_polygon([(x, y, 0) for x, y in core_xy], close=True)
    inner = Face(core.offset_2d(radius) if radius else core)
    outer = Face(core.offset_2d(radius+wall))
    if not 0 < edge_radius < plate or wall-edge_radius < web-1e-6:
        raise ValueError("upper fillet leaves insufficient material")
    deck = Pos(0, 0, deck_z) * extrude(outer, amount=plate, dir=(0, 0, 1))
    deck = deck.fillet(edge_radius, deck.faces().sort_by(Axis.Z)[-1].edges())
    return inner, outer, deck


def detent(trial, web):
    """A split printed pin and blind socket for the battery door.

    The flange is z=0; the pin inserts along +z. Both faces of the bead have a
    withdrawal ramp; spring force, fatigue and extrusion tolerances need a coupon.
    """
    shank, travel, gap, engagement, length = (trial[key] for key in
        ("clip_shank_radius_mm", "clip_slot_mm", "lid_side_clearance_mm",
         "clip_engagement_mm", "clip_length_mm"))
    bore = shank + gap
    bead = bore + engagement
    chamber = bead + gap
    if not 0 < 2*engagement < travel < 2*shank or length <= 4*web or shank <= travel/2:
        raise ValueError("invalid printed clip deflection or guide length")
    # Each leaf is one planar extrusion. Flat, opposed ramps both retain
    # across their width and print without a thin clipped conical seam.
    half_y = shank-gap
    if half_y <= 0:
        raise ValueError("invalid printed clip width")
    profile = [(travel/2,-.2),(shank,-.2),(shank,length-2*web),
               (bead,length-web),(shank-gap,length),(travel/2,length)]
    prongs = []
    for sign in (-1,1):
        outline = Wire.make_polygon([(sign*x,-half_y,z) for x,z in profile],close=True)
        prongs.append(extrude(Face(outline), amount=2*half_y, dir=(0,1,0)))
    pin = Compound(children=prongs)
    def opening(x,lo,hi):
        return Pos(0,0,(lo+hi)/2)*Box(2*x,2*(half_y+gap),hi-lo)
    socket_height = length+gap+web
    outer_r = hypot(chamber,half_y+gap)+web
    body = cylinder(outer_r,0,socket_height)
    guide = opening(bore,-.2,length-2*web-gap)
    pocket = opening(chamber,length-2*web-gap,length+gap)
    # Each compressed tip fits the entire guide while travelling through it;
    # the split has positive remaining space, not two colliding rigid leaves.
    guide_sweep = opening(bore,-.3,length+gap)
    for sign, prong in zip((-1,1),prongs):
        deflected = Pos(-sign*engagement,0,0)*prong
        if sum(v.volume for v in (deflected-guide_sweep).solids())>1e-6:
            raise ValueError("compressed printed clip obstructed in guide")
    return pin, body-guide-pocket, outer_r, socket_height, engagement


def cup_and_sensor(orbit, g, unit, deck_z, height, web, floor_gap, empty):
    """Integral flared rim, spherical cleanable inside, one buried optical port."""
    radius, zc = g["radius"], g["ball_center_z"]
    gap = orbit["sphere_clearance_at_rim_mm"]
    lid_radius = radius + orbit["ball_opening_radial_clearance_mm"]
    rim_radius = lid_radius + web
    inner_r = radius+gap
    required_r = inner_r+web
    dz = zc-deck_z
    if not 0 < dz < required_r or rim_radius**2+dz**2 < required_r**2:
        raise ValueError("cup rim cannot enclose the ball with its minimum wall")
    # The cone is tangent to the clearance sphere plus one web; limit the
    # outward expansion to 1:1. The integrated shell prints roof down.
    m = min(1.0, (rim_radius*dz + required_r*sqrt(rim_radius**2+dz**2-required_r**2))
            / (required_r**2-dz**2))
    r0 = rim_radius - m*deck_z
    if r0 <= 0 or zc-inner_r < web:
        raise ValueError("cup floor too thin")
    # Put the CAD sphere poles above the rim (outside this cut). This avoids
    # a zero-length topological edge at the floor without flattening the cup.
    shell = cone(r0, rim_radius, 0, deck_z) - Pos(0, 0, zc)*Rot(X=90)*Sphere(inner_r)
    for x, y in seats(g):
        shell -= Pos(x,y,0)*cylinder(g["pocket"], g["height"]-g["depth"], deck_z+web)
    pose = holder_pose(orbit, g)
    blank, channels = holder_parts(orbit)
    half = blank.bounding_box().max.Y
    aperture = orbit["sensor_aperture_length_mm"]
    thick = orbit["sensor_holder_depth_mm"]
    # Sweep the complete 5 × aperture beam from lens to sphere; corners require
    # more travel than the optical centre because the target is spherical.
    # The stop moves with the floor. Clear the beam to the guide's open
    # lower end rather than relying on a perfectly level, fully seated floor.
    tilt = radians(orbit["sensor_tilt_deg"])
    travel = half-aperture/2
    ray_width = channels[2].bounding_box().size.X
    ray_length = orbit["sensor_roof_gap_mm"] + radius-sqrt(radius**2-(ray_width/2)**2-(aperture/2+travel)**2) + web
    ray_lo = channels[2].bounding_box().min.Z
    ray = pose * Pos(0,-travel/2,(ray_lo+thick+ray_length)/2)*Box(ray_width, aperture+travel, thick+ray_length-ray_lo)
    ray = ray - Pos(0,0,zc)*Sphere(radius)
    pocket = [(pose * (blank & tool)) for tool in channels[:2]]
    # A land on the floor meets the module shoulder, not the lens. Its top
    # corner lies one assembly gap below the low end along the slide axis.
    module, lens = (tool.bounding_box() for tool in pocket)
    floor = orbit["sensor_case_floor_mm"]
    top = lens.min.Z - (1.5*web*cos(tilt)+floor_gap)/sin(tilt)
    if top < floor+web:
        raise ValueError("sensor stop too low")
    stop = Pos(module.min.X+web,(module.max.Y+lens.max.Y)/2,(top+floor-.1)/2)*Box(
        web, 2*web, top-floor+.1)
    # With the rim fused to the roof only the lower end opens for service.
    # Sweep the seated cross-sections until both clear the case bottom.
    service = []
    zspan = (height + web) / sin(tilt)
    for tool in channels[:2]:
        local = (blank & tool).bounding_box()
        service.append(pose * Pos((local.min.X+local.max.X)/2, -zspan/2,
                                   (local.min.Z+local.max.Z)/2)
                       * Box(local.size.X, 2*half+zspan, local.size.Z))
    mask = Pos(0,0,deck_z+50)*Box(150,150,100)
    unit = (unit-mask) + shell
    for tool in [*service, ray]:
        unit -= tool
    cover_tools = [*pocket, ray]
    # Check the actual cover above the lens AND the full ray bundle near the lip.
    guard = cylinder(2*rim_radius, height-web, height) - cylinder(lid_radius, height-web-.1, height+.1)
    for tool in cover_tools:
        empty(guard, tool, "circular opening leaves insufficient optical roof")
    for tool in [*service, ray]:
        empty(unit, tool, "printed cup obstructs sensor service or optical path")
    for x,y in seats(g):
        empty(unit, Pos(x,y,g["contact_z"])*Sphere(g["bearing"]), "printed cup obstructs bearing")
    return unit, cover_tools, service, stop, {
        "optical_slide_clearance_mm": travel,
        "circular_top_radius_mm": lid_radius, "bowl_inner_radius_mm": inner_r,
        "bowl_minimum_nominal_wall_mm": round((rim_radius+m*dz)/sqrt(1+m*m)-inner_r,6),
        "bowl_minimum_floor_mm": round(zc-inner_r,6), "rim_outer_radius_mm": rim_radius,
        "wall_run_per_rise": round(m,6), "optical_port_mm": [ray_width, aperture],
        "cover_minimum_mm_outside_opening": web, "support_seats": len(seats(g)),
    }
