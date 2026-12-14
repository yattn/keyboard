import unittest

from build123d import Pos, Rot

from scripts.c4_latch import block
from scripts.c4_latch_coupon import FLOOR, FIXED_Y, HEIGHT, LENGTH, SHELF_Z, models, validate
from scripts.layout import ROOT
from scripts.plate import check_solid, settings


class LatchCouponTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = models()

    def test_print_and_rigid_assembly(self):
        upper, bottom = self.parts[:2]
        roof_down = Pos(0, LENGTH, HEIGHT)*Rot(X=180)*upper
        setup = settings(ROOT/"design")
        for part in (roof_down, bottom):
            check_solid(part, None, setup)
            self.assertAlmostEqual(part.bounding_box().min.Z, 0)
        report = validate(*self.parts)
        self.assertGreater(report["nominal_closed_shoulder_overlap_mm"],
                           report["closed_xy_guide_play_each_direction_mm"]
                           + report["shoulder_probe_residual_retraction_mm"])
        self.assertFalse(report["physical_retention_verified"])

    def test_closed_position_without_one_shoulder_is_not_retention(self):
        upper, *parts = self.parts
        lost_shelf = upper-block(.9, 3.1, FIXED_Y-1.36, FIXED_Y+1.36, FLOOR-.1, SHELF_Z+.02)
        with self.assertRaisesRegex(ValueError, "releases at a guide limit"):
            validate(lost_shelf, *parts)

    def test_force_stop_requires_both_bridges(self):
        upper, bottom, rigid, fixed, moving, braces = self.parts
        with self.assertRaisesRegex(ValueError, "heel lacks a rigid bearing stop"):
            validate(upper, bottom, rigid, fixed, moving, [braces[0], Pos(X=-22)*braces[1]])


if __name__ == "__main__":
    unittest.main()
