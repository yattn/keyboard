import unittest
from math import sqrt

from build123d import GeomType, Pos, Rot

from scripts.aa_hatch import models
from scripts.layout import ROOT, read_yaml
from scripts.plate import block, volume_intersection


class SlideHatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        parts, cls.report = models(design)
        cls.frame, cls.lid = parts["frame"], parts["lid"]
        trial = read_yaml(design/"case.yaml")["mechanical_trial"]
        cls.t, cls.gap = trial["lid_thickness_mm"], trial["lid_side_clearance_mm"]
        cls.fit = read_yaml(design/"aa-hatch.yaml")["seat_gap_mm"]
        opening = read_yaml(design/"electronics.yaml")["c4_placement"]["battery_opening_mm"]
        cls.hw, cls.hh = (v/2 for v in opening)

    def test_print_face_and_closed_hatch(self):
        # Only the anchored contact-guide crosspieces may face downward
        # above the frame's print plane. This does not replace real slicing.
        for part in (self.frame, self.lid):
            down = [f for f in part.faces() if f.normal_at().Z < -1/sqrt(2)-1e-6]
            self.assertEqual(sum(abs(f.bounding_box().max.Z) < 1e-6 for f in down), 1)
            bridges = [f for f in down if f.bounding_box().min.Z > 1e-6]
            if part is self.lid:
                self.assertEqual(len(bridges), 0)
                continue
            self.assertTrue(bridges)
            for face in bridges:
                self.assertAlmostEqual(face.bounding_box().min.Z, self.report["terminal_bridge_z_mm"])
                self.assertAlmostEqual(face.bounding_box().max.Z, self.report["terminal_bridge_z_mm"])
                self.assertGreater(abs(face.center().X), self.hw)
            for sign in (-1, 1):
                area = sum(f.area for f in bridges if sign*f.center().X > 0)
                self.assertGreater(area, 0)
                self.assertLessEqual(area, 25)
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
        width = read_yaml(ROOT/"design"/"aa-hatch.yaml")["leaf_width_mm"]
        self.assertGreaterEqual(right.min.X-left.max.X, width)
        web = block(left.max.X, right.min.X, self.hh, left.max.Y, 0, 2*self.t)
        self.assertAlmostEqual(volume_intersection(self.lid, web), web.volume)

    def test_finger_access_and_release_openings(self):
        bb = self.lid.bounding_box()
        t = self.t
        # Keep usable finger access beside the enlarged pad and fill the
        # backing strip beyond it. Neither recess is a full-length slot.
        wall = bb.max.Y-self.report["return_stop_overlap_mm"]
        pad = self.lid & block(-self.hw, self.hw, wall, bb.max.Y, 0, t)
        face = pad.bounding_box()
        self.assertGreater(face.size.X, 4*t)
        x = bb.min.X-self.fit
        a, b = face.min.X, face.max.X
        for access, back in (
            (block(x-2*t, x, -3*t, 3*t, 0, t), block(x-3*t, x-2*t, -3*t, 3*t, 0, t)),
            (block(a, b, bb.max.Y, bb.max.Y+2*t, 0, t),
             block(a, b, bb.max.Y+2*t, bb.max.Y+3*t, 0, t)),
        ):
            self.assertAlmostEqual(volume_intersection(access, self.frame), 0)
            self.assertAlmostEqual(volume_intersection(back, self.frame), back.volume)
        # Only the flared tongue passes through the far end at full slide.
        tip = bb.max.X
        jaw = self.lid & block(tip-t, tip, -self.hh, self.hh, 0, 3*t)
        edge = jaw.bounding_box().max.Y+self.fit+self.gap
        end = tip+self.report["slide_mm"]
        opening = block(tip, end, -edge, edge, 0, t)
        self.assertAlmostEqual(volume_intersection(opening, self.frame), 0)
        for y0, y1 in ((-self.hh, -edge), (edge, self.hh)):
            cheek = block(tip, end, y0, y1, 0, t)
            self.assertAlmostEqual(volume_intersection(cheek, self.frame), cheek.volume)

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
        jaw = read_yaml(ROOT/"design"/"aa-hatch.yaml")["jaw_length_mm"]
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
