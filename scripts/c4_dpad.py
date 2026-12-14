"""Integrate the common PCB-plane rocker (unpowered trial, retention not yet validated)."""
from build123d import Box, Pos, Rot

from scripts import dpad_common, dpad_trial
from scripts.enclosure import cylinder
from scripts.plate import empty, volume_intersection
from scripts.layout import dpad_projection


class MountedDpad:
    def __init__(self, dp, d, h, floor, s, pcb_top, pcb_bottom, gap):
        self.dp, self.d, self.s = dp, d, s
        self.z, self.low, self.h, self.floor = pcb_top, pcb_bottom, h, floor
        self.gap = gap
        self.parts, self.feet, self.feet_z, self.pivot = dpad_common.geometry(
            d, s, h-pcb_top, d["common_foot_extension_mm"])
        self.seat = Pos(dp.x, -dp.y, self.z)*Rot(Z=-dp.angle)
        self.center = Pos(dp.x, -dp.y, 0)
        self.rocker = {name: self.seat*self.parts[name] for name in ("cap", "face")}
        # Nominal neutral clearance envelope, not a measured rubber solid.
        self.membrane = self.seat*cylinder(d["gauge_diameter_mm"]/2, 0, self.feet_z)
        self.radius = d["contact_radius_mm"]+d["foot_diameter_mm"]/2+s.web
        self.landing = self.center*cylinder(self.radius, self.low, self.z)
        self.support = self.center*cylinder(self.radius, floor-.2, self.low)

    def mount(self, upper, bottom, board):
        d, s = self.d, self.s
        if volume_intersection(self.landing, board) < self.landing.volume-1e-5:
            raise ValueError("D-pad contacts lack continuous PCB landing")
        # Use the very same bearing and four apertures as the measured coupon.
        lo, hi = self.h-self.z-s.thickness-1, self.h-self.z+1
        upper -= self.seat*cylinder(d["common_bearing_diameter_mm"]/2, lo, hi)
        for x, y in self.feet:
            upper -= self.seat*Pos(x, y, 0)*cylinder(d["common_foot_opening_mm"]/2, lo, hi)
        # The old bottom seat and PCB window are gone. Four roof-side guides
        # leave the rubber on the board and clear its downward removal.
        # The ear/hole position is not measured, so no invented locating pin.
        roof = self.h-self.z-s.thickness
        height = roof-self.gap
        if height <= 0:
            raise ValueError("no space for common-plane rubber guides")
        t = d["plate_thickness_mm"]
        radial = d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]+t/2
        for angle in range(0,360,90):
            guide = self.seat*Rot(Z=angle)*Pos(radial,0,self.gap+(height+.1)/2)*Box(
                t, 2*d["post_width_mm"], height+.1)
            if volume_intersection(upper, guide) < t*t*.05:
                raise ValueError("D-pad guide lacks roof attachment")
            upper += guide
        bottom += self.support
        return upper, bottom

    def check(self, upper, bottom, board, references, removal):
        dp, d = self.dp, self.d
        cap, face = self.rocker["cap"], self.rocker["face"]
        empty(cap, face, "D-pad face peg meets disk")
        fixed = (upper, bottom, board, removal, *references.values())
        for obstacle in fixed:
            empty(self.membrane, obstacle, "D-pad neutral rubber envelope overlaps")
        for obstacle in (removal, *[v for k,v in references.items() if k != "pcb"]):
            empty(self.support, obstacle, "D-pad PCB support meets component or service envelope")
        # Bound the swept region by the existing top envelope; no separate
        # moving actuator or window below the board.
        travel = self.center*cylinder(d["surface_envelope_mm"]/2, self.z, self.h+dp.width)
        for obstacle in (bottom, board, removal, *references.values()):
            empty(travel, obstacle, "D-pad swept region obstructed")
        motion = dpad_trial.check_motion(
            {**d, "opening_diameter_mm": d["common_bearing_diameter_mm"]},
            self.parts, self.feet, self.feet_z, self.pivot, (upper & travel,),
            self.seat, travel)
        # Cap can lift from above in the nominal unretained candidate.
        lift = self.center*cylinder(d["cap_diameter_mm"]/2, self.h, self.h*2)
        empty(lift, references["caps"], "D-pad cap extraction meets keycaps")
        return {**motion, "center_xy_mm": [dp.x, dp.y], "angle_deg": dp.angle,
                "cap_diameter_mm": d["cap_diameter_mm"], "projection_mm": dpad_projection(d),
                "surface_envelope_mm": d["surface_envelope_mm"],
                "opening_diameter_mm": d["common_bearing_diameter_mm"],
                "contact_plane_z_mm": self.z, "pivot_z_mm": self.z+self.pivot,
                "foot_extension_mm": d["common_foot_extension_mm"],
                "contact_centers_xy_mm": [[p.X,-p.Y] for p in
                    ((self.seat*Pos(x,y,0)).position for x,y in self.feet)],
                "sample_tilt_deg": d["trial_tilt_deg"], "sample_yaw_deg": d["trial_yaw_deg"],
                "sample_offset_mm": d["trial_offset_mm"], "full_yaw_range_verified": False,
                "retention_verified": False, "physical_fit_verified": False,
                "nominal_service_path_clear": False}
