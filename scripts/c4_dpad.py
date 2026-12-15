"""Integrate the common PCB-plane rocker (unpowered trial, retention not yet validated)."""
from build123d import Box, Pos, Rot

from scripts import dpad_common
from scripts.enclosure import cylinder
from scripts.plate import check_solid, empty, volume_intersection
from scripts.layout import dpad_landing_radius, dpad_projection


class MountedDpad:
    def __init__(self, dp, d, h, floor, s, pcb_top, pcb_bottom, gap):
        self.dp, self.d, self.s = dp, d, s
        self.z, self.low, self.h, self.floor = pcb_top, pcb_bottom, h, floor
        self.gap = gap
        self.parts, self.feet, self.feet_z, self.pivot = dpad_common.geometry(
            d, s, h-pcb_top, d["common_foot_extension_mm"])
        self.seat = Pos(dp.x, -dp.y, self.z)*Rot(Z=-dp.angle)
        self.center = Pos(dp.x, -dp.y, 0)
        self.rocker = {name: self.seat*self.parts[name] for name in ("cap", "face", "pin")}
        # Nominal neutral clearance envelope, not a measured rubber solid.
        self.membrane = self.seat*dpad_common.membrane_envelope(d)
        self.radius = dpad_landing_radius(d, s.web)
        self.landing = self.center*cylinder(self.radius, self.low, self.z)
        span = 2*d["contact_radius_mm"]+d["foot_diameter_mm"]
        height = self.low-floor+.2
        pose = Pos(dp.x, -dp.y, self.low-height/2)*Rot(Z=-dp.angle)
        # Two straight ribs support the four load centres without a solid plinth.
        self.support = pose*(Box(span, 2*s.web, height)+Box(2*s.web, span, height))

    def mount(self, upper, bottom, board):
        d, s = self.d, self.s
        if volume_intersection(self.landing, board) < self.landing.volume-1e-5:
            raise ValueError("D-pad contacts lack continuous PCB landing")
        # The nominal 4 mm membrane envelope exceeds the 3.5 mm under-roof
        # space. Relieve only its footprint; the top rim datum is unchanged.
        membrane_top = d["trial_membrane_height_mm"]
        if self.h-self.z-membrane_top < s.web-1e-7:
            raise ValueError("D-pad membrane relief would thin the roof below minimum web")
        # Keep the relief boundary inside the guides. Equal radii create a
        # tangent line at the guide inner face in the boolean union.
        upper -= self.seat*cylinder(d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]/2,
                                    0, membrane_top)
        # Use the very same bearing and four apertures as the measured coupon.
        lo, hi = self.h-self.z-s.thickness-1, self.h-self.z+1
        upper -= self.seat*cylinder(d["common_bearing_diameter_mm"]/2, lo, hi)
        for x, y in self.feet:
            upper -= self.seat*Pos(x, y, 0)*cylinder(d["common_foot_opening_mm"]/2, lo, hi)
        # Four roof-side guides leave the rubber on the board during removal.
        # The ear/hole position is not measured, so no invented locating pin.
        roof = self.h-self.z
        # Attach through the roof thickness rather than a 0.1 mm overlap.
        height = roof-self.gap-s.web/2
        if height <= 0:
            raise ValueError("no space for common-plane rubber guides")
        t = d["plate_thickness_mm"]
        radial = d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]+t/2
        for angle in range(0,360,90):
            guide = self.seat*Rot(Z=angle)*Pos(radial,0,self.gap+height/2)*Box(
                t, 2*d["post_width_mm"], height)
            if volume_intersection(upper, guide) < t*t*.05:
                raise ValueError("D-pad guide lacks roof attachment")
            upper += guide
        bottom += self.support
        for name, part in (("upper", upper), ("bottom", bottom)):
            try:
                check_solid(part, None, s)
            except ValueError as error:
                raise ValueError(f"D-pad {name}: solids={len(part.solids())}, valid={part.is_valid}, manifold={part.is_manifold}") from error
        return upper, bottom

    def check_membrane_exit(self, upper, switches):
        # First remove the floor and PCB. The central opening must pass
        # over the T head as the nominal rubber body drops past the guides.
        height = self.d["trial_membrane_height_mm"]
        sweep = self.center*cylinder(self.d["gauge_diameter_mm"]/2, -height, self.z+height)
        empty(self.membrane, self.rocker["pin"], "D-pad pin misses nominal rubber relief")
        empty(sweep, upper, "D-pad nominal rubber exit meets upper shell")
        empty(sweep, switches, "D-pad nominal rubber exit meets switch")

    def check(self, upper, bottom, board, references, removal):
        dp, d = self.dp, self.d
        cap, face = self.rocker["cap"], self.rocker["face"]
        empty(cap, face, "D-pad face peg meets disk")
        fixed = {"upper":upper, "bottom":bottom, "fit-board":board, "battery-exchange":removal, **references}
        for name, obstacle in fixed.items():
            empty(self.membrane, obstacle, f"D-pad neutral rubber envelope overlaps {name}")
        for obstacle in (removal, *[v for k,v in references.items() if k != "pcb"]):
            empty(self.support, obstacle, "D-pad PCB support meets component or service envelope")
        # Bound the swept region by the existing top envelope; no separate
        # moving actuator or window below the board.
        travel = self.center*cylinder(d["surface_envelope_mm"]/2, self.z, self.h+dp.width)
        for name, obstacle in fixed.items():
            if name != "upper":
                empty(travel, obstacle, f"D-pad swept region obstructed by {name}")
        motion = dpad_common.check_motion(
            d, self.parts, self.feet, self.feet_z, self.pivot, (upper & travel,),
            self.seat, travel)
        self.check_membrane_exit(upper, references["switches"])
        # Lower the rubber and remove the retaining pin from below first.
        # A single pull of the retained cap must meet the roof.
        pin = self.rocker["pin"]
        if volume_intersection(Pos(Z=1)*pin, upper) < 1e-6:
            raise ValueError("D-pad T head misses the bearing rim")
        lift = self.center*cylinder(d["cap_diameter_mm"]/2, self.h, self.h*2)
        empty(lift, references["caps"], "D-pad cap extraction meets keycaps")
        return {**motion, "center_xy_mm": [dp.x, dp.y], "angle_deg": dp.angle,
                "cap_diameter_mm": d["cap_diameter_mm"], "projection_mm": dpad_projection(d),
                "surface_envelope_mm": d["surface_envelope_mm"],
                "opening_diameter_mm": d["common_bearing_diameter_mm"],
                "contact_plane_z_mm": self.z, "pivot_z_mm": self.z+self.pivot,
                "foot_extension_mm": d["common_foot_extension_mm"],
                "nominal_foot_height_above_pcb_mm": self.feet_z,
                "nominal_membrane_roof_mm": self.h-self.z-d["trial_membrane_height_mm"],
                "contact_centers_xy_mm": {direction: [p.X, -p.Y] for direction, p in
                    zip(("right", "left", "up", "down"),
                        ((self.seat*Pos(x,y,0)).position for x,y in self.feet))},
                "sample_tilt_deg": d["trial_tilt_deg"], "sample_yaw_deg": d["trial_yaw_deg"],
                "sample_offset_mm": d["trial_offset_mm"], "full_yaw_range_verified": False,
                "retention_verified": False, "physical_fit_verified": False,
                "nominal_membrane_body_downward_exit_clear": True}
