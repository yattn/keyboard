"""Printed shell and cup for the split enclosure. Dimensions are nominal, in mm."""
from math import cos, radians, sin, sqrt

from build123d import Axis, Box, Cone, Cylinder, Face, Pos, Rot, Sphere, Wire, chamfer, extrude, fillet

from scripts.orbit_sensor import holder_parts, holder_pose
from scripts.orbit_support import seats
from scripts.plate import check_solid, empty, volume_intersection


def cylinder(r, lo, hi):
    return Pos(0, 0, (lo + hi) / 2) * Cylinder(r, hi - lo)


def cone(r0, r1, lo, hi):
    return Pos(0, 0, (lo + hi) / 2) * Cone(r0, r1, hi - lo)


def shell_blank(core_xy, radius, wall, deck_z, plate, edge_radius, web, usb_corner=None):
    """Exact parallel arcs from the same core used by the polygon preview."""
    core = Wire.make_polygon([(x, y, 0) for x, y in core_xy], close=True)
    inner = Face(core.offset_2d(radius) if radius else core)
    if usb_corner:
        x,y = usb_corner
        box = core.bounding_box()
        cx = box.min.X if x < box.min.X else box.max.X
        cy = box.max.Y
        patch = Face(Wire.make_polygon([(x,y,0), (cx,y,0), (cx,cy,0), (x,cy,0)], close=True))
        if patch.normal_at().Z < 0:
            patch = -patch
        inner, = inner.fuse(patch).clean().faces()
        outer = Face(inner.outer_wire().offset_2d(wall))
    else:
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


def cup_mount_dimensions(orbit, trial, pcb_top):
    mount = orbit["cup_mount"]
    shaft = trial["press_fit"]["shaft_mm"]
    seat = pcb_top + mount["seat_above_pcb_mm"]
    radius = mount["pin_radius_mm"]
    outer = radius + shaft/2 + mount["seat_lip_mm"]
    return seat, radius, shaft, outer


def cup_mount_reliefs(pose, orbit, trial, pcb_bottom, pcb_top, web):
    """Board reliefs follow the same 45-degree roots, with existing router clearance."""
    mount = orbit["cup_mount"]
    seat, _, shaft, outer = cup_mount_dimensions(orbit, trial, pcb_top)
    margin = trial["pcb_edge_clearance_mm"]
    corner = trial["pcb_cut_radius_mm"]
    inner = mount["root_inner_radius_mm"]
    end = outer-(seat-pcb_top)+margin
    span = shaft+2*margin
    if not (seat-pcb_top > web and inner < end and 0 < corner <= margin):
        raise ValueError("invalid cup mount PCB relief")
    slot = Pos((inner+end)/2,0,(pcb_bottom+pcb_top)/2)*Box(
        end-inner,span,pcb_top-pcb_bottom)
    slot = fillet(slot.edges().filter_by(Axis.Z).group_by(Axis.X)[-1],corner)
    return [pose*Rot(Z=angle)*slot for angle in mount["angles_deg"]]


def mount_cup(upper, bowl, pose, orbit, g, cup, deck_z, pcb_top, trial, s, cover, service, stop):
    """Blind vertical square pins, tapered integral roots, preserved sensor fill."""
    mount = orbit["cup_mount"]
    angles = mount["angles_deg"]
    radius = cup["rim_outer_radius_mm"]
    h = g["case_height"]
    fit = trial["press_fit"]
    seat, pin_radius, shaft, outer = cup_mount_dimensions(orbit, trial, pcb_top)
    length, depth, lead = (fit[k] for k in ("insertion_mm","depth_mm","tip_chamfer_mm"))
    half = shaft/2+s.web
    join = mount["boolean_overlap_mm"]
    inner = mount["root_inner_radius_mm"]
    floor_inner = mount["root_floor_inner_mm"]
    if not (len(angles) == len(set(angles)) == 3 and 0 < lead < length < depth
            and pcb_top+s.web < seat < deck_z and h-seat-depth >= s.web-1e-6
            and 0 < floor_inner < inner < pin_radius-shaft/2
            and 0 < join < h-deck_z-s.web):
        raise ValueError("invalid cup press fit or roof thickness")

    def box(x0,x1,y0,y1,z0,z1):
        return Pos((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)*Box(x1-x0,y1-y0,z1-z0)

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
    # Radial growth is 1:1 from the floor. Across the root, the shaft
    # width is retained through the PCB, then expands 1:1 to the full seat.
    root_bottom = outer-(seat-floor)
    if not floor_inner < root_bottom < outer:
        raise ValueError("invalid cup root floor")
    radial = extrude(Face(Wire.make_polygon(
        [(floor_inner,half,floor),(root_bottom,half,floor),
         (outer,half,seat),(inner,half,seat)],close=True)),
        amount=2*half,dir=(0,-1,0))
    transverse = extrude(Face(Wire.make_polygon(
        [(0,-shaft/2,floor),(0,shaft/2,floor),(0,shaft/2,seat-s.web),
         (0,half,seat),(0,-half,seat),(0,-shaft/2,seat-s.web)],close=True)),
        amount=outer,dir=(1,0,0))
    root_blank = radial & transverse
    centres = []
    for angle in angles:
        loc = pose*Rot(Z=angle)
        root = trim(loc*root_blank)
        if volume_intersection(root,bowl) <= 1e-6:
            raise ValueError("cup pin root lacks attachment")
        foot = loc*box(pin_radius-shaft/2,pin_radius+shaft/2,
                       -shaft/2,shaft/2,seat-lead,seat)
        if abs(volume_intersection(root,foot)-foot.volume) > 1e-5:
            raise ValueError("cup pin lacks full root")
        pin = box(pin_radius-shaft/2,pin_radius+shaft/2,-shaft/2,shaft/2,seat,seat+length)
        pin = loc*chamfer(pin.edges().group_by(Axis.Z)[-1],lead)
        boss = loc*box(pin_radius-half,pin_radius+half,-half,half,seat,deck_z+join)
        roof = loc*box(pin_radius-half,pin_radius+half,-half,half,deck_z,h)
        missing_roof = roof-upper
        if missing_roof is not None and sum(part.volume for part in missing_roof.solids()) > 1e-5:
            raise ValueError("cup receiver outside solid roof")
        bore = loc*box(pin_radius-shaft/2,pin_radius+shaft/2,
                       -shaft/2,shaft/2,seat-join,seat+depth)
        receiver = boss-bore
        for tool in reserved:
            empty(pin,tool,"cup pin obstructs reserved space")
            empty(receiver,tool,"cup receiver obstructs reserved space")
        upper = (upper+boss-bore).clean()
        result = (result+root+pin).clean()
        center = foot.center()
        centres.append([center.X,center.Y])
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
        "type": "blind square press fit", "angles_deg": angles, "centres_xy_mm": centres,
        "shaft_mm": shaft, "insertion_mm": length, "depth_mm": depth, "seat_z_mm": seat,
        "roof_remaining_mm": h-seat-depth, "bridge_added_mm3": added_volume,
        "side_fill_added_mm3": side_added_volume,
        "retention_force_verified": False, "rotation_retention_verified": False,
    }
