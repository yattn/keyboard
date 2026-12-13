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
        cls.trial = read_yaml(design/"case.yaml")["mechanical_trial"]
        cls.opening = read_yaml(design/"electronics.yaml")["c4_placement"]["battery_opening_mm"]
        parts, cls.report = models(design)
        cls.frame, cls.lid = parts["frame"], parts["lid"]

    def test_print_pose(self):
        for part in (self.frame, self.lid):
            # One continuous bed face and no other underside beyond 45°.
            down = [f for f in part.faces() if f.normal_at().Z < -1/sqrt(2)-1e-6]
            self.assertEqual(len(down), 1)
            self.assertAlmostEqual(down[0].bounding_box().max.Z, 0)
            self.assertGreater(down[0].area, self.opening[0]*self.opening[1]/2)

    def test_opening(self):
        t = self.trial["lid_thickness_mm"]
        cover = Pos(0, 0, t/2)*Box(*self.opening, t)
        self.assertAlmostEqual(volume_intersection(cover, self.lid), cover.volume)
        self.assertAlmostEqual(volume_intersection(cover, self.frame), 0)
        self.assertGreater(self.report["nominal_dummy_gap_mm"], 0)
        self.assertFalse(self.report["print_verified"])
        self.assertFalse(self.report["release_force_verified"])

    def test_seating_and_pullout(self):
        g = self.trial["lid_side_clearance_mm"]
        for sign in (-1, 1):
            for step in ((g, 0, 0), (0, g, 0), (0, 0, g)):
                pose = Pos(*(sign*v for v in step))
                self.assertAlmostEqual(volume_intersection(pose*self.lid, self.frame), 0)
                self.assertGreater(volume_intersection(pose*pose*self.lid, self.frame), 0)
        # One tongue and one button, both supported on opposing flanks.
        hits = ((Pos(0, 0, -2*g)*self.lid) & self.frame).solids()
        for sign in (-1, 1):
            self.assertEqual(sum(sign*p.center().X > 0 for p in hits), 2)
