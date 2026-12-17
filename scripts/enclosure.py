"""Printed shell and cup for the split enclosure. Dimensions are nominal, in mm."""
from math import cos, radians, sin, sqrt

from build123d import Axis, Box, Cone, Cylinder, Face, Pos, Rot, Sphere, Wire, chamfer, extrude

from scripts.orbit_sensor import holder_parts, holder_pose
from scripts.orbit_support import seats
from scripts.plate import check_solid, empty, volume_intersection


def cylinder(r, lo, hi):
    return Pos(0, 0, (lo + hi) / 2) * Cylinder(r, hi - lo)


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
    # Once the main ball is lifted the three loose bearings enter/leave from above.
    seat_path = (Pos(0,0,g["contact_z"])*Sphere(g["bearing"])
                 + cylinder(g["bearing"], g["contact_z"], height))
    for x,y in seats(g):
        empty(unit, Pos(x,y,0)*seat_path, "printed cup obstructs bearing access")
    return unit, cover_tools, service, stop, {
        "optical_slide_clearance_mm": travel,
        "circular_top_radius_mm": lid_radius, "bowl_inner_radius_mm": inner_r,
        "bowl_minimum_nominal_wall_mm": round((rim_radius+m*dz)/sqrt(1+m*m)-inner_r,6),
        "bowl_minimum_floor_mm": round(zc-inner_r,6), "rim_outer_radius_mm": rim_radius,
        "wall_run_per_rise": round(m,6), "optical_port_mm": [ray_width, aperture],
        "cover_minimum_mm_outside_opening": web, "support_seats": len(seats(g)),
    }


def mount_cup(upper, bowl, pose, orbit, g, fit, deck_z, pcb_top, s, cover, service):
    """Separate the right cup with three blind, integral square press fits."""
    mount = orbit["cup_mount"]
    angles = mount["angles_deg"]
    radius = mount["pin_radius_mm"]
    inner = mount["tab_inner_radius_mm"]
    low = pcb_top + mount["pcb_clearance_mm"]
    seat = low + mount["tab_thickness_mm"]
    shaft, length, depth = (fit[k] for k in ("shaft_mm", "insertion_mm", "depth_mm"))
    lead = fit["tip_chamfer_mm"]
    half = shaft/2 + s.web
    h = g["case_height"]
    if not (len(angles) == len(set(angles)) == 3 and 0 < lead < length < depth
            and 0 < inner < radius-half and pcb_top < low < seat < deck_z
            and h-seat-depth >= s.web-1e-6 and mount["tab_thickness_mm"] >= s.web):
        raise ValueError("invalid cup press-fit or roof thickness")

    def box(x0, x1, y0, y1, z0, z1):
        return Pos((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)*Box(x1-x0, y1-y0, z1-z0)

    clearance = pose*Pos(Z=g["ball_center_z"])*Sphere(g["radius"]+orbit["sphere_clearance_at_rim_mm"])
    result = bowl
    centres = []
    for angle in angles:
        loc = pose*Rot(Z=angle)
        tab = loc*box(inner, radius+half, -half, half, low, seat)
        tab -= clearance
        for tool in (*cover, *service):
            tab -= tool
        check_solid(tab, None, s)
        if volume_intersection(tab, bowl) <= 1e-6:
            raise ValueError("cup tab lacks attachment")
        boss = loc*box(radius-half, radius+half, -half, half, seat, deck_z+.2)
        # A complete patch of existing roof must cover the blind bore.
        roof = loc*box(radius-half, radius+half, -half, half, deck_z, h)
        if abs(volume_intersection(upper, roof)-roof.volume) > 1e-5:
            raise ValueError("cup press-fit boss outside solid roof")
        bore = loc*box(radius-shaft/2, radius+shaft/2,
                       -shaft/2, shaft/2, seat-.1, seat+depth)
        pin = box(radius-shaft/2, radius+shaft/2,
                  -shaft/2, shaft/2, seat, seat+length)
        pin = loc*chamfer(pin.edges().group_by(Axis.Z)[-1], lead)
        upper = (upper + boss - bore).clean()
        result = (result + tab + pin).clean()
        center = (loc*box(radius-.5, radius+.5, -.5, .5, seat, seat+1)).center()
        centres.append([center.X, center.Y])
    upper = check_solid(upper, None, s)
    result = check_solid(result, None, s)
    # Measure missing material directly. Reintegrating the common solid's
    # curved faces can shift its calculated volume even for an intact bowl.
    missing = bowl - result
    removed = 0.0 if missing is None else sum(part.volume for part in missing.solids())
    if removed > 1e-5:
        raise ValueError(f"original cup material removed: {removed:.9g} mm^3")
    empty(upper, result, "cup meets upper shell")
    for tool in (*cover, *service):
        empty(upper, tool, "cup mount obstructs sensor or optical beam")
        empty(result, tool, "cup mount obstructs sensor or optical beam")
    return upper, result, {
        "centres_xy_mm": centres, "shaft_mm": shaft, "insertion_mm": length,
        "depth_mm": depth, "seat_z_mm": seat, "tab_low_z_mm": low,
        "roof_remaining_mm": h-seat-depth, "retention_force_verified": False,
    }
