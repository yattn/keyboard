"""REQ-038: install the coupon's moving parts, not its test stand, in the left shell."""
import json
from math import hypot

from build123d import Pos, Rot, extrude

from scripts import dpad_trial
from scripts.candidate import default_shape
from scripts.enclosure import cylinder
from scripts.plate import empty
from scripts.layout import dpad_projection


def proposed_shape(design):
    """Start from the common shape, with a linked (mirrored) pair of USB ports."""
    data = default_shape(design)
    trial = json.loads((design/"left-bmp-preview.json").read_text(encoding="utf-8"))
    next(p for p in data["candidate"]["parts"] if p["kind"] == "dpad").update(trial["dpad"])
    data["electronics"]["controller"].update(trial["c4_controller"])
    return data


class MountedDpad:
    def __init__(self, dp, d, h, floor, s):
        self.dp, self.d, self.s = dp, d, s
        self.parts, self.feet, self.feet_z, self.pivot = dpad_trial.geometry(d, s)
        # Align bearing rims, not undersides: C4 uses a different roof thickness.
        self.z = h-self.parts["upper"].bounding_box().max.Z
        self.seat = Pos(dp.x, -dp.y, self.z)*Rot(Z=-dp.angle)
        self.h, self.floor = h, floor
        self.rocker = {name: self.seat*self.parts[name] for name in ("cap", "face", "actuator")}
        gauge = d["gauge_diameter_mm"]/2
        self.membrane = self.seat*cylinder(gauge, 0, self.feet_z)
        # Leave a full landing under all four guide corners, including the bed-facing side.
        self.radius = hypot(gauge+d["guide_clearance_mm"]+d["plate_thickness_mm"],
                            d["post_width_mm"]) + d["guide_clearance_mm"]
        self.center = Pos(dp.x, -dp.y, 0)
        self.window = self.center*cylinder(dp.width/2, floor, h)

    def mount(self, upper, bottom, board):
        d, web = self.d, self.s.web
        bb = board.bounding_box()
        rim = self.center*cylinder(self.dp.width/2+web, bb.min.Z, bb.max.Z)-self.window
        if (rim-board).volume > 1e-5:
            raise ValueError("D-pad window lacks fit-board web")
        if self.z < self.floor+web or self.z+self.feet_z >= bb.min.Z:
            raise ValueError("D-pad seat does not fit below the board")
        # Keep the platform and loose rubber clear of sidewalls, battery ribs and board seats.
        bay = self.center*cylinder(self.radius, self.floor, self.z+self.feet_z)
        empty(bay, upper, "D-pad bay meets upper shell")
        empty(bay, bottom, "D-pad bay meets bottom support")
        roof = self.h-self.z-self.s.thickness
        hole = self.seat*cylinder(d["opening_diameter_mm"]/2, roof-1, self.h-self.z+1)
        upper -= hole
        for x in (-1, 1):
            for y in (-1, 1):
                upper += self.seat*dpad_trial.yaw_stop(d, roof, x, y)
        # Non-electrical replacement for the flat contact surface. The guides and
        # the rubber leave with the floor, before the fit board slides straight out.
        bottom += self.center*cylinder(self.radius, self.floor, self.z)
        for guide in dpad_trial.guides(d):
            bottom += self.seat*guide
        return upper, bottom

    def check(self, upper, bottom, board, references, removal):
        dp, d = self.dp, self.d
        cap, arm = self.rocker["cap"], self.rocker["actuator"]
        face = self.rocker["face"]
        empty(cap, arm, "D-pad peg meets actuator")
        empty(cap, face, "D-pad face peg meets disk")
        empty(face, arm, "D-pad face meets actuator")
        # The downward projection of the cross (including the square socket) also
        # covers the smaller feet. Leave the disk in the bearing during removal.
        arm_top = max((f for f in arm.faces() if f.normal_at().Z > 1-1e-7), key=lambda f: f.area)
        path = extrude(arm_top, amount=self.h+1, dir=(0, 0, -1))
        for fixed in (upper, board, cap, *references.values()):
            empty(path, fixed, "D-pad actuator cannot be removed from below")
        # Moving up, every section below the bearing rim shrinks; above the roof
        # reserve the entire disk, not just the portion beside the keycaps.
        lift = self.center*cylinder(d["cap_diameter_mm"]/2, self.h, self.h*2)
        empty(lift, references["caps"], "D-pad cap cannot be lifted past keycaps")
        # The rubber envelope describes neutral height only; it is deliberately
        # not a rigid obstacle for the pressed poses.
        fixed = (upper, bottom, board, removal, *references.values())
        for part in (*fixed, cap, face, arm):
            empty(self.membrane, part, "D-pad membrane overlaps at rest")
        # Check the common window once against every fixed part except the roof.
        # Each pose must then be wholly inside this volume and clear of the actual
        # roof section (rim and yaw stops). Avoid thousands of whole-board booleans.
        # Only the cap and face need the wider sweep above the bearing rim.
        travel = self.center*(cylinder(dp.width/2, self.z, self.h)
                             + cylinder(d["surface_envelope_mm"]/2, self.h, self.h+dp.width))
        for obstacle in (bottom, board, removal, *references.values()):
            empty(travel, obstacle, "D-pad swept window obstructed")
        motion = dpad_trial.check_motion(d, self.parts, self.feet, self.feet_z,
                                         self.pivot, (upper & travel,), self.seat, travel)
        return {**motion, "center_xy_mm": [dp.x, dp.y], "angle_deg": dp.angle,
                "cap_diameter_mm": d["cap_diameter_mm"], "projection_mm": dpad_projection(d),
                "surface_envelope_mm": d["surface_envelope_mm"],
                "opening_diameter_mm": d["opening_diameter_mm"], "board_window_mm": dp.width,
                "contact_plane_z_mm": self.z, "pivot_z_mm": self.z+self.pivot,
                "contact_centers_xy_mm": [[p.X, -p.Y] for p in
                                          ((self.seat*Pos(x, y, 0)).position for x, y in self.feet)],
                "sample_tilt_deg": d["trial_tilt_deg"], "sample_yaw_deg": d["trial_yaw_deg"],
                "sample_offset_mm": d["trial_offset_mm"], "full_yaw_range_verified": False,
                "physical_fit_verified": False, "nominal_service_path_clear": True}
