import unittest
from math import sqrt

from build123d import Box, Pos, Rot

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

    def test_release_leaf(self):
        # Cut the straight shank and its inner slot out of the actual lid.
        t = self.trial["lid_thickness_mm"]
        start = self.opening[0]/2+self.trial["lid_side_clearance_mm"]
        width, slot = (self.report[k] for k in ("beam_width_mm", "beam_slot_mm"))
        section = Pos(start+(slot+width)/2, 0, 1.5*t)*Box(slot+width, t, 3*t)
        cut = (self.lid & section).solids()
        self.assertEqual(len(cut), 1)
        self.assertAlmostEqual(cut[0].volume, width*t*3*t)
        self.assertAlmostEqual(cut[0].bounding_box().min.X-start, slot)
        self.assertGreater(width, slot)
        self.assertGreater(self.report["trial_shank_gap_mm"], 0)

    def test_closed_play(self):
        fit = self.report["seat_gap_mm"]
        self.assertLess(fit, self.trial["lid_side_clearance_mm"])
        for sign in (-1, 1):
            for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
                def contact(distance):
                    pose = Pos(*(distance*sign*v for v in axis))
                    return volume_intersection(pose*self.lid, self.frame)

                self.assertAlmostEqual(contact(fit), 0)
                self.assertGreater(contact(fit+.01), 0)

    def test_pullout(self):
        fit = self.report["seat_gap_mm"]
        # Opposing flanks must remain behind each throat even at the tip.
        for pull, count in ((fit+.01, 1), (self.lid.bounding_box().max.Z-fit, 2)):
            hits = ((Pos(0, 0, -pull)*self.lid) & self.frame).solids()
            for sign in (-1, 1):
                self.assertGreaterEqual(sum(sign*p.center().X > 0 for p in hits), count)

    def test_lifting_without_pressing(self):
        # Tilt about the fixed end. The button, not just the fixed end,
        # must collide with the frame when the user skips the release.
        pivot = self.lid.bounding_box().min.X
        tilt = Pos(pivot, 0, 0)*Rot(Y=.5)*Pos(-pivot, 0, 0)
        fit = self.report["seat_gap_mm"]
        for dx in (-fit, fit):
            for dy in (-fit, fit):
                hits = ((Pos(dx, dy, 0)*tilt*self.lid) & self.frame).solids()
                self.assertTrue(any(p.center().X > self.opening[0]/2 for p in hits))
