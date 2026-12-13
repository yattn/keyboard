import unittest
from dataclasses import replace

from build123d import Box, Pos, Rot

from scripts.c4_dpad import MountedDpad, proposed_shape
from scripts.candidate import default_shape, validate_shape
from scripts.enclosure import cylinder
from scripts.layout import ROOT, dpad_projection, read_yaml
from scripts.plate import settings, volume_intersection


class MountedDpadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        data = proposed_shape(design)
        cls.dp = next(p for p in validate_shape(data, design)[0] if p.kind == "dpad")
        cls.d, cls.s = read_yaml(design/"dpad-test.yaml"), settings(design)
        cls.h = data["dimensions"]["height"]
        cls.floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
        e = read_yaml(design/"electronics.yaml")["c4_placement"]
        cls.top = cls.h-e["pcb_top_below_plate_mm"]
        cls.low = cls.top-e["pcb_thickness_mm"]

    def test_proposal_keeps_standard_separate(self):
        design = ROOT/"design"
        base, data = default_shape(design), proposed_shape(design)
        self.assertEqual((self.dp.x, self.dp.y, self.dp.angle), (46.5, 85.5, 0))
        self.assertEqual(data["electronics"]["controller"],
                         {"x": -35.5, "y": 7.5, "angle": -90, "header_gap": 2.5})
        self.assertNotIn("left_controller", data["electronics"])
        self.assertEqual([p for p in data["candidate"]["parts"] if p["kind"] != "dpad"],
                         [p for p in base["candidate"]["parts"] if p["kind"] != "dpad"])
        self.assertEqual(default_shape(design), base)

    def test_installed_rim_board_and_stops_follow_edited_pose(self):
        # A local section, not another full, slow C4 build. CI also generates both halves.
        dp = replace(self.dp, x=self.dp.x+1, angle=20)
        pad = MountedDpad(dp, self.d, self.h, self.floor, self.s)
        offset = Pos(dp.x, -dp.y, 0)
        deck = offset*cylinder(25, self.h-self.s.thickness, self.h)
        base = offset*cylinder(25, 0, self.floor)
        board = offset*cylinder(25, self.low, self.top)-pad.window
        upper, bottom = pad.mount(deck, base, board)
        self.assertAlmostEqual(pad.z, 6)
        self.assertAlmostEqual(pad.window.bounding_box().size.X, self.d["footprint_diameter_mm"])
        self.assertLess(self.dp.width, self.d["cap_diameter_mm"])
        self.assertAlmostEqual(pad.membrane.bounding_box().min.Z, pad.z)
        self.assertAlmostEqual(pad.rocker["actuator"].bounding_box().min.Z,
                               pad.membrane.bounding_box().max.Z)
        self.assertAlmostEqual(pad.rocker["face"].bounding_box().max.Z, self.h+dpad_projection(self.d))
        for fixed in (upper, bottom, board):
            for part in (*pad.rocker.values(), pad.membrane):
                self.assertLess(volume_intersection(part, fixed), 1e-6)
        for part in (upper, bottom, board):
            self.assertTrue(part.is_valid and part.is_manifold and len(part.solids()) == 1)
        # The sample yaw is not a mechanical limit: excessive spin can bind on tilt.
        arm = pad.parts["actuator"]
        pivot = Pos(0, 0, pad.pivot)
        for spin in (-4, 4):
            self.assertLess(volume_intersection(pad.seat*Rot(Z=spin)*arm, upper), 1e-6)
            tilted = pad.seat*pivot*Rot(Y=self.d["trial_tilt_deg"])*Rot(Z=spin)*pivot.inverse()*arm
            self.assertGreater(volume_intersection(tilted, upper), 1e-6)
        damage = Pos(dp.x+dp.width/2, -dp.y, self.low)*Box(1, 1, 4)
        with self.assertRaisesRegex(ValueError, "window lacks"):
            pad.mount(deck, base, board-damage)
