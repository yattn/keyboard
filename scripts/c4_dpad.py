"""Integrate the accepted Saturn B rocker on the shared contact PCB."""
from math import cos, radians, sin

from build123d import Box, Pos, Rot

from scripts import dpad_geometry as b
from scripts.enclosure import cone, cylinder
from scripts.plate import check_solid, empty, volume_intersection
from scripts.layout import dpad_landing_radius, dpad_projection


class MountedDpad:
    def __init__(self, dp, d, h, floor, s, pcb_top, pcb_bottom, gap):
        self.dp, self.d, self.s = dp, d, s
        self.z, self.low, self.h, self.floor = pcb_top, pcb_bottom, h, floor
        self.gap = gap
        self.parts = b.geometry(d)
        self.seat = Pos(dp.x, -dp.y, self.z)*Rot(Z=-dp.angle)
        self.center = Pos(dp.x, -dp.y, 0)
        self.rocker = {name: self.seat*part for name, part in self.parts.items()}
        # Nominal envelope only; the soft rubber and its centre are not measured.
        self.membrane = self.seat*cylinder(d["gauge_diameter_mm"]/2, 0, d["trial_membrane_height_mm"])
        self.landing = self.center*cylinder(dpad_landing_radius(d, s.web), self.low, self.z)
        span = 2*d["contact_radius_mm"]+d["foot_diameter_mm"]
        height = self.low-floor+.2
        pose = Pos(dp.x, -dp.y, self.low-height/2)*Rot(Z=-dp.angle)
        # Leave the established PCB support ribs on the bottom unchanged.
        self.support = pose*(Box(span, 2*s.web, height)+Box(2*s.web, span, height))

    def mount(self, upper, bottom, board):
        d, s = self.d, self.s
        if volume_intersection(self.landing, board) < self.landing.volume-1e-5:
            raise ValueError("D-pad contacts lack continuous PCB landing")
        roof = self.h-self.z
        membrane_top = d["trial_membrane_height_mm"]
        rise = d["dome_seat_mm"]-roof
        if roof-membrane_top < s.web-1e-7 or rise <= 0:
            raise ValueError("D-pad seat is incompatible with the PCB and roof datums")
        # Retain ordinary wall and plate heights. A 1:1 transition raises only
        # the local dome seat and keeps the trial through-openings supported.
        rim = b.SLOT_RADIUS + s.web
        root = rim + rise
        seat_base = self.seat*cylinder(root, roof-.2, roof)
        if volume_intersection(seat_base, upper) < seat_base.volume-1e-5:
            raise ValueError("D-pad raised seat is not fully supported by the deck")
        upper += self.seat*cone(root, rim, roof, d["dome_seat_mm"])
        upper -= self.seat*cylinder(d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]/2,
                                    0, membrane_top)
        for cut in b.upper_cut(d, membrane_top-.1, d["dome_seat_mm"]+.1):
            upper -= self.seat*cut
        # Four existing roof-side guides; retain the same open removal route.
        height = roof-self.gap-s.web/2
        t = d["plate_thickness_mm"]
        radial = d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]+t/2
        for angle in range(0,360,90):
            guide = self.seat*Rot(Z=angle)*Pos(radial,0,self.gap+height/2)*Box(
                t, 2*d["post_width_mm"], height)
            if volume_intersection(upper, guide) < t*t*.05:
                raise ValueError("D-pad guide lacks roof attachment")
            upper += guide
        bottom += self.support
        return check_solid(upper, None, s), check_solid(bottom, None, s)

    def check_membrane_exit(self, upper, switches):
        height = self.d["trial_membrane_height_mm"]
        sweep = self.center*cylinder(self.d["gauge_diameter_mm"]/2, -height, self.z+height)
        empty(sweep, upper, "D-pad nominal rubber exit meets upper shell")
        empty(sweep, switches, "D-pad nominal rubber exit meets switch")

    def check(self, upper, bottom, board, references, removal):
        dp, d = self.dp, self.d
        moving = ("cap", "face", "press")
        dome = self.rocker["dome"]
        fixed = {"upper":upper, "bottom":bottom, "fit-board":board, "battery-exchange":removal, **references}
        for name, obstacle in fixed.items():
            empty(self.membrane, obstacle, f"D-pad neutral rubber envelope overlaps {name}")
            empty(dome, obstacle, f"D-pad fixed dome meets {name}")
        for obstacle in (removal, *[v for k,v in references.items() if k != "pcb"]):
            empty(self.support, obstacle, "D-pad PCB support meets component or service envelope")
        self.check_membrane_exit(upper, references["switches"])
        offset, angle, yaw = (d[key] for key in ("trial_offset_mm", "trial_tilt_deg", "trial_yaw_deg"))
        # Conservative enclosing cylinder over the tested motion. For any
        # point, rotation cannot enlarge its XY radius except by its height
        # above the pivot times sin(tilt). This is not the old φ40 limit.
        radius = d["cap_diameter_mm"]/2 + (d["cap_top_mm"]+d["face_thickness_mm"]-b.PIVOT)*sin(radians(angle)) + offset
        bounds = self.center*cylinder(radius, self.z, self.h+dpad_projection(d)+3)
        key_gap = bounds.distance_to(references["caps"])
        # Coarse crop only to limit solid boolean calls.
        clip = self.center*cylinder(radius+1, self.z-1, self.h+20)
        obstacles = [(name, obstacle & clip) for name, obstacle in [*fixed.items(), ("dome", dome)]
                     if volume_intersection(obstacle, clip) > 1e-6]
        poses = [(0, 0, 0, (0, 0, 0))]
        for az in range(0, 360, 45):
            dx, dy = offset*cos(radians(az)), offset*sin(radians(az))
            poses.append((angle/2, az, 0, (0, 0, 0)))
            poses.append((angle, az, 0, (0, 0, 0)))
            for y in (-yaw, yaw):
                poses.append((angle, az, y, (dx, dy, 0)))
                poses.append((angle, az, y, (-dx, -dy, 0)))
        for a, az, y, off in poses:
            pose = self.seat*b.tilt(a, az, y, off)
            for part in moving:
                moved = pose*self.parts[part]
                for name, obstacle in obstacles:
                    empty(moved, obstacle, f"D-pad {part} meets {name}, tilt={a}°/{az}°, yaw={y}°, offset={off}")
        # Check straight part insertion/removal separately from press-fit force.
        for part, sign, dist, others in (
            ("dome", 1, 5, ("upper", "caps", "switches")),
            ("press", -1, 15, ("upper", "switches", "dome")),
            ("cap", 1, 10, ("upper", "caps", "dome", "press")),
            ("face", 1, 4, ("caps", "cap", "press")),
        ):
            extra = {**fixed, **self.rocker}
            for i in range(21):
                p = Pos(Z=sign*dist*i/20)*self.rocker[part]
                for name in others:
                    empty(p, extra[name], f"D-pad {part} insertion meets {name}")
        if volume_intersection(Pos(Z=.5)*self.rocker["press"], dome) <= 1e-6:
            raise ValueError("D-pad press plate is not captured by the dome")
        r = d["contact_radius_mm"]
        return {"mechanism": "saturn-b-detached-dome-v1", "center_xy_mm": [dp.x, dp.y],
                "angle_deg": dp.angle, "cap_diameter_mm": d["cap_diameter_mm"],
                "projection_mm": dpad_projection(d), "contact_plane_z_mm": self.z,
                "pivot_z_mm": self.z+b.PIVOT, "dome_seat_z_mm": self.z+d["dome_seat_mm"],
                "nominal_foot_height_above_pcb_mm": b.PRESS_BOTTOM,
                "sample_tilt_deg": angle, "sample_yaw_deg": yaw, "sample_offset_mm": offset,
                "sampled_pose_count": len(poses), "min_keycap_clearance_bound_mm": key_gap,
                "geometric_capture": True, "nominal_membrane_body_downward_exit_clear": True,
                "nominal_rubber_preload_mm": d["trial_membrane_height_mm"]-b.PRESS_BOTTOM,
                "physical_fit_verified": False, "electrical_verified": False,
                "contact_centers_xy_mm": {name: [p.X, -p.Y] for name, p in
                    zip(("right", "left", "up", "down"), ((self.seat*Pos(x,y)).position for x,y in
                        ((r,0),(-r,0),(0,r),(0,-r))))}}
