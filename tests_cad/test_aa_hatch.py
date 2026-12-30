import unittest
from math import sqrt
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import yaml
from build123d import GeomType, Pos

from scripts.aa_hatch import latch, models, tilt
from scripts.layout import ROOT, read_yaml
from scripts.plate import block, volume_intersection


class SnapHatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        parts, cls.report = models(design)
        cls.frame, cls.lid = parts["frame"], parts["lid"]
        trial = read_yaml(design/"case.yaml")["mechanical_trial"]
        cls.t, cls.gap = trial["lid_thickness_mm"], trial["lid_side_clearance_mm"]
        cls.d = read_yaml(design/"aa-hatch.yaml")
        opening = read_yaml(design/"electronics.yaml")["c4_placement"]["battery_opening_mm"]
        cls.hw, cls.hh = (v/2 for v in opening)

    def test_exchange_opening_and_end_seats(self):
        opening = block(-self.hw, self.hw, -self.hh, self.hh, 0, self.t)
        self.assertAlmostEqual(volume_intersection(opening, self.frame), 0)
        self.assertAlmostEqual(volume_intersection(opening, self.lid), opening.volume)
        # A solid floor beyond each short end. No slide or release slots there.
        for sign in (-1, 1):
            start = self.hw+self.d["end_lip_mm"]+self.gap
            x = sorted((sign*start, sign*(start+2*self.t)))
            end = block(*x, -self.hh, self.hh, 0, self.t)
            self.assertAlmostEqual(volume_intersection(end, self.frame), end.volume)
        self.assertGreater(volume_intersection(Pos(Z=2*self.gap)*self.lid, self.frame), 0)
        self.assertFalse(self.report["release_force_verified"] or self.report["print_verified"])

    def test_missed_tabs_stop_at_both_slot_roofs(self):
        # Isolate each tab: the short end bevels already stop a rigid panel
        # and must not give a false pass if the long edge bows between them.
        low = -self.hh-2*self.gap
        depth = self.d["tab_headroom_mm"]
        for sign in (-1, 1):
            x = sign*self.d["tab_pitch_mm"]/2
            span = self.d["tab_width_mm"]/2
            tab = self.lid & block(x-span, x+span, low-2*self.t, low+2*self.t,
                                   self.t, 3*self.t)
            # Shift towards the button far enough to miss the original ramp.
            missed = Pos(Y=self.d["end_lip_mm"])*tab
            self.assertAlmostEqual(volume_intersection(Pos(Z=depth)*missed, self.frame), 0)
            self.assertGreater(volume_intersection(Pos(Z=depth+self.gap)*missed, self.frame), 0)
            inclined = tilt(tab, low, self.t, 10, 3*self.gap)
            self.assertGreater(volume_intersection(Pos(Z=depth)*inclined, self.frame), 0)

    def test_well_screens_both_sides_and_button(self):
        t, hh, hw = self.t, self.hh, self.hw
        top = self.frame.bounding_box().max.Z
        roof = self.d["bend_axis_z_mm"]+self.d["inside_radius_mm"]+t+2*self.gap
        # The two continuous spans close the line of sight above the latch.
        for y in (-hh-t, hh):
            screen = block(-hw, hw, y, y+t, roof+t, top)
            self.assertAlmostEqual(volume_intersection(screen, self.frame), screen.volume)
        half = self.d["clip_width_mm"]/2
        cover = block(-half, half, hh, self.d["catch_edge_y_mm"], roof, roof+t)
        self.assertAlmostEqual(volume_intersection(cover, self.frame), cover.volume)
        # Only the two tab pockets and the button need unsupported horizontal spans.
        bridges = [f for f in self.frame.faces() if f.normal_at().Z < -.999
                   and f.bounding_box().min.Z > 1e-6]
        self.assertEqual(len(bridges), 3)
        self.assertLessEqual(max(f.bounding_box().size.X for f in bridges), 10.4+1e-6)

    def test_outer_face_gap_on_all_four_edges(self):
        # Take a strip across each axis, clear of the finger opening.
        z = self.t-self.d["end_lip_mm"]
        x = self.d["clip_width_mm"]/2+self.t
        sections = (
            (block(-2*self.hw, 2*self.hw, -self.t, self.t, 0, z), self.d["short_edge_gap_mm"]),
            (block(x, x+self.t, -2*self.hh, 2*self.hh, 0, z), self.d["long_edge_gap_mm"]),
        )
        for strip, expected in sections:
            panel = self.lid & strip
            edges = (self.frame & strip).solids()
            self.assertEqual(len(edges), 2)
            for edge in edges:
                self.assertAlmostEqual(panel.distance_to(edge), expected)

    def test_capture_at_extremes_of_side_play(self):
        x_gap, y_gap = self.d["short_edge_gap_mm"], self.d["long_edge_gap_mm"]
        for x in (-x_gap, 0, x_gap):
            for y in (-y_gap, 0, y_gap):
                seated = Pos(x, y, 0)*self.lid
                self.assertAlmostEqual(volume_intersection(seated, self.frame), 0)
                # Two tabs on one edge and both sides of the finger relief on the other.
                pulled = Pos(Z=-2.5*self.gap)*seated
                hits = (pulled & self.frame).solids()
                self.assertEqual({(p.center().X > 0, p.center().Y > 0) for p in hits},
                                 {(i, j) for i in (False, True) for j in (False, True)})

    def test_press_releases_only_the_button_edge(self):
        anchor = self.hh+self.gap
        low = -self.hh-2*self.gap
        body = self.lid-latch(self.d, self.t, self.gap, anchor)
        locked = tilt(self.lid, low, self.t, 3)
        self.assertGreater(volume_intersection(locked, self.frame), 0)
        for fraction in (.25, .5, .75, 1):
            arm = latch(self.d, self.t, self.gap, anchor, fraction*self.d["press_mm"])
            door = body+arm
            self.assertEqual(len(door.solids()), 1)
            self.assertTrue(door.is_valid)
            self.assertAlmostEqual(volume_intersection(door, self.frame), 0)
        self.assertAlmostEqual(volume_intersection(tilt(door, low, self.t, 3), self.frame), 0)
        hits = (Pos(Z=-2.5*self.gap)*door & self.frame).solids()
        self.assertEqual(len(hits), 2)
        self.assertTrue(all(p.center().Y < 0 for p in hits))

    def test_flat_print_and_short_bridges(self):
        # On the first layer the button and lid both touch the bed. Only the
        # bridge over each catch and the rounded return join above free space.
        self.assertEqual(len(self.lid.solids()), 1)
        for part, count in ((self.lid, 2), (self.frame, 1)):
            bottom = [f for f in part.faces() if f.bounding_box().max.Z < 1e-6]
            self.assertEqual(len(bottom), count)
            self.assertTrue(all(f.area > self.t**2 for f in bottom))
        overhangs = [f for f in self.lid.faces() if f.geom_type == GeomType.PLANE
                     and f.normal_at().Z < -1/sqrt(2)-1e-6 and f.bounding_box().min.Z > 1e-6]
        self.assertEqual(len(overhangs), 2)
        for face in overhangs:
            self.assertAlmostEqual(face.bounding_box().size.X, self.d["clip_width_mm"]/2-2*self.t)
            self.assertAlmostEqual(face.center().Z, self.t+self.gap)
        self.assertTrue(any(f.geom_type == GeomType.CYLINDER and
                            abs(f.radius-self.d["inside_radius_mm"]) < 1e-6 for f in self.lid.faces()))

    def test_no_lock_or_insufficient_release_is_rejected(self):
        with TemporaryDirectory() as tmp:
            design = Path(tmp)/"design"
            copytree(ROOT/"design", design)
            for change in ({"catch_overlap_mm": self.gap}, {"press_mm": self.d["catch_overlap_mm"]},
                           {"tab_pitch_mm": self.hw}, {"short_edge_gap_mm": self.gap*2},
                           {"long_edge_gap_mm": self.gap*2}):
                (design/"aa-hatch.yaml").write_text(yaml.safe_dump({**self.d, **change}))
                with self.assertRaisesRegex(ValueError, "invalid AA snap fit"):
                    models(design)
