import unittest
from math import sqrt

from build123d import Box, Pos

from scripts.aa_hatch_trial import models
from scripts.c4_integration import volume_intersection
from scripts.layout import ROOT, read_yaml


class HatchTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        cls.data = read_yaml(design/"aa-hatch-test.yaml")
        cls.thickness = read_yaml(design/"case.yaml")["mechanical_trial"]["lid_thickness_mm"]
        cls.opening = read_yaml(design/"electronics.yaml")["c4_placement"]["battery_opening_mm"]
        parts, cls.report = models(design)
        cls.frame, cls.lid = parts["frame"], parts["lid"]

    def test_print_pose(self):
        for shape in (self.frame, self.lid):
            # A single bed face. All subsequent undersides slope >=45°.
            down = [f for f in shape.faces() if f.normal_at().Z < -1/sqrt(2)-1e-6]
            self.assertEqual(len(down), 1)
            self.assertAlmostEqual(down[0].bounding_box().max.Z, 0)
            self.assertAlmostEqual(shape.bounding_box().min.Z, 0)

    def test_opening(self):
        t = self.thickness
        cover = Pos(0, 0, t/2)*Box(*self.opening, t)
        self.assertAlmostEqual(volume_intersection(cover, self.lid), cover.volume)
        self.assertAlmostEqual(volume_intersection(cover, self.frame), 0)
        self.assertGreater(self.report["nominal_dummy_gap_mm"], 0)
        self.assertFalse(self.report["print_verified"])
        self.assertFalse(self.report["release_force_verified"])

    def test_positive_retention(self):
        free = self.data["trial_xy_mm"]
        blocked = 2*self.data["clearance_mm"]-free
        for pose in (Pos(free, 0, 0), Pos(0, 0, -free)):
            self.assertAlmostEqual(volume_intersection(pose*self.lid, self.frame), 0)
        # Pulling must engage both shoulders at each end, not the release.
        hits = ((Pos(0, 0, -blocked)*self.lid) & self.frame).solids()
        self.assertEqual(len(hits), 4)
        self.assertEqual(len({(p.center().X > 0, p.center().Y > 0) for p in hits}), 4)
        self.assertGreater(volume_intersection(Pos(blocked, 0, 0)*self.lid, self.frame), 0)
        self.assertGreater(self.report["stacked_jaw_length_mm"], 0)
