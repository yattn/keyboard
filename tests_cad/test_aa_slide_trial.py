import unittest
from math import sqrt

from build123d import GeomType, Pos, Rot

from scripts.aa_slide_trial import models
from scripts.c4_latch import block
from scripts.layout import ROOT, read_yaml
from scripts.plate import volume_intersection


class SlideHatchTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        parts, cls.report = models(design)
        cls.frame, cls.lid = parts["frame"], parts["lid"]
        trial = read_yaml(design/"case.yaml")["mechanical_trial"]
        cls.t, cls.gap = trial["lid_thickness_mm"], trial["lid_side_clearance_mm"]
        cls.fit = read_yaml(design/"aa-hatch-test.yaml")["seat_gap_mm"]
        opening = read_yaml(design/"electronics.yaml")["c4_placement"]["battery_opening_mm"]
        cls.hw, cls.hh = (v/2 for v in opening)

    def test_unpowered_coupon(self):
        for part in (self.frame, self.lid):
            down = [f for f in part.faces() if f.normal_at().Z < -1/sqrt(2)-1e-6]
            self.assertEqual(len(down), 1)
            self.assertAlmostEqual(down[0].bounding_box().max.Z, 0)
        opening = block(-self.hw, self.hw, -self.hh, self.hh, 0, self.t)
        self.assertAlmostEqual(volume_intersection(opening, self.frame), 0)
        for dx in (-self.fit, self.gap):
            for dy in (-self.fit, self.fit):
                closed = Pos(dx, dy, 0)*self.lid
                self.assertAlmostEqual(volume_intersection(opening, closed), opening.volume)
        self.assertFalse(self.report["release_force_verified"] or self.report["print_verified"])

    def test_rounded_root_keeps_full_depth_to_the_rib(self):
        # Measure the solid between the two radii, not the straight beam.
        arcs = sorted((f.bounding_box() for f in self.lid.faces()
                       if f.geom_type == GeomType.CYLINDER and f.center().Y > self.hh),
                      key=lambda b: b.min.X)
        self.assertEqual(len(arcs), 2)
        left, right = arcs
        for arc in arcs:
            self.assertAlmostEqual(arc.size.Z, 2*self.t)
        self.assertGreaterEqual(right.min.X-left.max.X, self.t)
        web = block(left.max.X, right.min.X, self.hh, left.max.Y, 0, 2*self.t)
        self.assertAlmostEqual(volume_intersection(self.lid, web), web.volume)

    def test_remove_stop_leaves_retention_but_loses_lock(self):
        # Subtract the entire moving strip. A pull must still hit all four
        # rigid seats, while the same in-plane movement is now unrestricted.
        bb = self.frame.bounding_box()
        bare = self.lid-block(-self.hw, self.hw, self.hh+self.fit, bb.max.Y, 0, 3*self.t)
        for dy in (-self.fit, self.fit):
            slip = Pos(self.gap+self.fit, dy, 0)
            self.assertGreater(volume_intersection(slip*self.lid, self.frame), 0)
            self.assertAlmostEqual(volume_intersection(slip*bare, self.frame), 0)
            pulled = Pos(self.gap, dy, -2*self.gap)*bare
            hits = (pulled & self.frame).solids()
            self.assertEqual({(s.center().X > self.hw, s.center().Y > 0) for s in hits},
                             {(x, y) for x in (False, True) for y in (False, True)})
            for hit in hits:
                self.assertGreater(abs(hit.center().X), self.hw)
                self.assertGreaterEqual(hit.bounding_box().size.X+1e-6,
                                        self.report["minimum_locked_jaw_length_mm"])

        # Releasing just the stop or stopping the slide early cannot free the cover.
        travel = self.report["slide_mm"]
        early = Pos(travel/2, 0, -self.t)*bare
        self.assertGreater(volume_intersection(early, self.frame), 0)
        full = Pos(travel, 0, -self.t)*bare
        self.assertAlmostEqual(volume_intersection(full, self.frame), 0)

    def test_one_end_out_must_not_catch_return_stop(self):
        # Reproduce both tilted poses. Extending the tooth to full arm
        # height must reverse the verdict, without changing either dovetail.
        bb = self.lid.bounding_box()
        jaw = read_yaml(ROOT/"design"/"aa-slide-test.yaml")["jaw_length_mm"]
        y = bb.max.Y-self.report["return_stop_overlap_mm"]
        tooth = self.lid & block(-self.hw, self.hw, y, bb.max.Y, 0, 2*self.t)
        for pivot, angle, dx in ((bb.min.X-self.fit+jaw/2, 3.5, 0),
                                 (bb.max.X-jaw/2, -3.5, -self.fit/2)):
            tilted = Pos(pivot+dx, 0, self.t)*Rot(Y=angle)*Pos(-pivot, 0, -self.t)
            door = tilted*self.lid
            self.assertAlmostEqual(volume_intersection(door, self.frame), 0)
            self.assertLess(door.bounding_box().min.Z, -3*self.t)
            slip = Pos(2*self.gap, 0, 0)*tilted
            self.assertAlmostEqual(volume_intersection(slip*tooth, self.frame), 0)
            high = Pos(0, 0, self.t)*tooth
            self.assertGreater(volume_intersection(slip*high, self.frame), 0)

    def test_integral_seats_clear_terminal_channels(self):
        parts, report = models(ROOT/"design", integrated=True)
        for name in ("frame", "lid"):
            self.assertAlmostEqual(volume_intersection(parts["terminals"], parts[name]), 0)
        self.assertAlmostEqual(parts["lid"].volume, self.lid.volume)
        x = self.lid.bounding_box().min.X-self.fit
        nail = block(x-3*self.t, x, -3*self.t, 3*self.t, 0, 2*self.t)
        self.assertAlmostEqual(volume_intersection(nail, parts["service"]), nail.volume)
        self.assertFalse(report["terminal_fit_verified"] or report["insulation_verified"])
