"""Printed shell and cup for the split enclosure. Dimensions are nominal, in mm."""
from math import cos, radians, sin, sqrt

from build123d import Axis, Box, Cone, Cylinder, Face, Pos, Rot, Sphere, Wire, extrude, revolve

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


def mount_cup(upper, bowl, pose, orbit, g, cup, deck_z, pcb_top, s, cover, service, stop):
    """Three self-supporting rim sectors and a bridge outside the functional voids."""
    mount = orbit["cup_mount"]
    angles = mount["angles_deg"]
    width = mount["arc_deg"]
    radius = cup["rim_outer_radius_mm"]
    h = g["case_height"]
    band = deck_z-mount["band_height_mm"]
    start = band-mount["ramp_height_mm"]
    wall = mount["receiver_wall_mm"]
    skin = mount["ramp_skin_mm"]
    extra = mount["receiver_extra_deg"]
    join = mount["boolean_overlap_mm"]
    if not (len(angles) == len(set(angles)) == 3 and 0 < width < width+extra < 120
            and 0 < start < band < deck_z and band > pcb_top
            and 0 < skin < wall and wall >= s.web
            and 0 < join < h-deck_z-s.web):
        raise ValueError("invalid cup rim press fit")

    def sector(profile, angle, span):
        face = Face(Wire.make_polygon([(r, 0, z) for r,z in profile], close=True))
        return pose*Rot(Z=angle-span/2)*revolve(face, axis=Axis.Z, revolution_arc=span)

    # Preserve the inner sphere, sensor slide/beam, and full bearing pockets.
    clearance = pose*Pos(Z=g["ball_center_z"])*Sphere(cup["bowl_inner_radius_mm"])
    # The sensor's bottom-mounted stop rises with the optical assembly.
    # Preserve its entire downward exit, not only its seated envelope.
    stop_top = stop.faces().filter_by(Axis.Z).sort_by(Axis.Z)[-1]
    stop_path = extrude(stop_top, amount=h, dir=(0,0,-1))
    empty(bowl, stop_path, "sensor stop exit meets original cup")
    reserved = [clearance, *cover, *service, stop_path]
    for x,y in seats(g):
        access = (Pos(x,y,g["contact_z"])*Sphere(g["bearing"])
                  + Pos(x,y,0)*cylinder(g["bearing"],g["contact_z"],h))
        pocket = Pos(x,y,0)*cylinder(g["pocket"],g["height"]-g["depth"],h+s.web)
        reserved.extend((pose*access, pose*pocket))

    def trim(shape):
        for tool in reserved:
            shape -= tool
        return shape

    # Close the non-functional bottom gap between the nearest bearing
    # support and the sensor guide. The profile follows existing geometry
    # rather than sampled STL coordinates; the service envelopes cut it back.
    blank,_ = holder_parts(orbit)
    bb = blank.bounding_box()
    a = radians(orbit["sensor_tilt_deg"])
    distance = g["radius"]+orbit["sensor_roof_gap_mm"]
    thick = orbit["sensor_holder_depth_mm"]
    end_x = distance*sin(a)+bb.min.Y*cos(a)
    end_z = g["ball_center_z"]-distance*cos(a)+bb.min.Y*sin(a)
    outer_x = (distance+thick)*sin(a)+bb.min.Y*cos(a)
    outer_z = g["ball_center_z"]-(distance+thick)*cos(a)+bb.min.Y*sin(a)
    floor = orbit["sensor_case_floor_mm"]
    left = g["contact_r"]+s.web
    mid = g["height"]+s.web
    slope = cup["wall_run_per_rise"]
    r0 = radius-slope*deck_z
    if not floor < outer_z < end_z < pcb_top or not floor < g["height"] < mid < pcb_top:
        raise ValueError("invalid bridge height")
    profile = [(left,floor),(outer_x+join,floor),(outer_x+join,outer_z+join),
               (end_x+join,end_z+join),(r0+slope*pcb_top+join,pcb_top),
               (r0+slope*mid-join,mid),(left,g["height"])]
    def guide_prism(profile):
        face = Face(Wire.make_polygon([(x,-bb.min.X,z) for x,z in profile], close=True))
        return pose*extrude(face, amount=bb.size.X, dir=(0,-1,0))

    bridge = trim(guide_prism(profile))
    if volume_intersection(bridge,bowl) <= 1e-6:
        raise ValueError("cup bridge lacks attachment")
    result = (bowl+bridge).clean()
    check_solid(result,None,s)
    added = result-bowl
    added_volume = 0.0 if added is None else sum(part.volume for part in added.solids())
    if added_volume <= 1e-6:
        raise ValueError("cup bridge does not fill a gap")
    # The ramp grows by one mm per mm of rise. The short cylindrical band
    # has nominal zero clearance to the receiver; retention is physical.
    rb = radius-(band-start)
    if rb <= skin:
        raise ValueError("cup rim ramp too narrow")
    for angle in angles:
        patch = trim(sector([(rb-skin,start),(rb,start),(radius,band),
                             (radius,deck_z),(radius-skin,deck_z)],angle,width))
        if volume_intersection(patch,bowl) <= 1e-6:
            raise ValueError("cup rim ramp lacks attachment")
        receiver = sector([(radius,band),(radius+wall,band),
                           (radius+wall,deck_z+join),(radius,deck_z+join)],
                          angle,width+extra)
        roof = sector([(radius,deck_z),(radius+wall,deck_z),
                       (radius+wall,deck_z+join),(radius,deck_z+join)],
                      angle,width+extra)
        missing_roof = roof-upper
        if missing_roof is not None and sum(part.volume for part in missing_roof.solids()) > 1e-5:
            raise ValueError("cup receiver outside solid roof")
        upper = (upper+receiver).clean()
        result = (result+patch).clean()
    # Check preservation in two consecutive unions. Comparing the final
    # side-filled shape directly to the unmounted bowl can misclassify
    # the entire original solid in OpenCascade. The sum of the two
    # missing volumes bounds any loss of the original material.
    check_solid(result,None,s)
    missing = bowl-result
    removed = 0.0 if missing is None else sum(part.volume for part in missing.solids())
    if removed > 1e-5:
        raise ValueError(f"original cup material removed: {removed:.9g} mm^3")
    # Fill the remaining lateral gap along the guide width, outside the
    # cone. The inset overlaps the existing bowl for a solid union; it
    # does not change the internal spherical surface.
    side_profile = [(0,floor),(left+join,floor),(left+join,g["height"]),
                    (r0+slope*mid,mid),(r0+slope*pcb_top+2*join,pcb_top),
                    (radius,deck_z),(0,deck_z)]
    side_fill = trim(guide_prism(side_profile)
                     - pose*cone(r0-join,radius-join,0,deck_z))
    if volume_intersection(side_fill,result) <= 1e-6:
        raise ValueError("cup side fill lacks attachment")
    filled = check_solid((result+side_fill).clean(),None,s)
    side_added = filled-result
    side_added_volume = 0.0 if side_added is None else sum(part.volume for part in side_added.solids())
    if side_added_volume <= 1e-6:
        raise ValueError("cup side fill does not fill a gap")
    # Boolean differences can contain multiple independent solids.
    for additions in (added,side_added):
        for part in additions.solids():
            for tool in reserved:
                empty(part,tool,"cup fill obstructs reserved space")
    missing_base = result-filled
    removed_base = 0.0 if missing_base is None else sum(part.volume for part in missing_base.solids())
    if removed + removed_base > 1e-5:
        raise ValueError(f"cup material removed across unions: {removed + removed_base:.9g} mm^3")
    result = filled

    upper = check_solid(upper,None,s)
    result = check_solid(result,None,s)
    empty(upper,result,"cup meets upper shell")
    empty(result,stop_path,"sensor stop exit meets cup")
    empty(upper,stop_path,"sensor stop exit meets upper shell")
    for tool in (*cover,*service):
        empty(upper,tool,"cup mount obstructs sensor or optical beam")
        empty(result,tool,"cup mount obstructs sensor or optical beam")
    return upper,result,{
        "type": "rim sector press fit", "angles_deg": angles, "arc_deg": width,
        "contact_radius_mm": radius, "contact_height_mm": deck_z-band,
        "roof_remaining_mm": h-deck_z-join, "bridge_added_mm3": added_volume,
        "side_fill_added_mm3": side_added_volume,
        "retention_force_verified": False, "rotation_retention_verified": False,
    }
