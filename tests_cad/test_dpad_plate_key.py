import unittest
from math import cos, radians, sin, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

from build123d import Pos, Rot

from scripts import dpad_clearance, dpad_common, dpad_plate_key
from scripts.enclosure import cylinder
from scripts.layout import ROOT
from scripts.plate import save, volume_intersection
from tests_cad.check_c4_stls import check


class PlateKeyTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.parts, cls.feet, cls.tip, cls.pivot = dpad_plate_key.geometry(ROOT/"design")
        cls.cap, cls.upper, cls.pin = (cls.parts[k] for k in ("cap", "upper", "pin"))

    def test_print_and_shared_pin(self):
        with TemporaryDirectory() as tmp:
            for name in ("cap", "upper"):
                shape = dpad_common.print_pose(name, self.parts[name])
                self.assertAlmostEqual(shape.bounding_box().min.Z, 0)
                save(shape, Path(tmp)/name)
                check(Path(tmp)/(name+".stl"))
        coupon = dpad_clearance.models(ROOT/"design")["pin"]
        seated = Pos(0, -1, 0)*Rot(X=-90)*coupon
        self.assertAlmostEqual(volume_intersection(seated, self.pin), self.pin.volume)
        self.assertAlmostEqual(seated.volume, self.pin.volume)
        self.assertAlmostEqual(self.tip, 3.8)
        self.assertAlmostEqual(self.pivot, 7.8)
        for x, y in self.feet:
            flat = Pos(x, y)*cylinder(self.d["common_tip_flat_mm"]/2, self.tip, self.pivot)
            self.assertAlmostEqual(volume_intersection(self.cap, flat), flat.volume, places=5)

    def test_insertion_and_reverse(self):
        # Seat face and disk from above before the pin goes in from below.
        for dz in (0, .2, .5, 1, 1.5, 2, 2.2, 3, 4, 5):
            self.assertAlmostEqual(volume_intersection(Pos(0, 0, dz)*self.parts["face"], self.cap), 0)
            self.assertAlmostEqual(volume_intersection(Pos(0, 0, dz)*self.cap, self.upper), 0)
            for obstacle in (self.cap, self.upper):
                self.assertAlmostEqual(volume_intersection(Pos(0, 0, -dz)*self.pin, obstacle), 0)
        for wrong in (Rot(Z=90), Pos(0, 0, .1), Pos(.05, 0), Pos(0, .25)):
            self.assertGreater(volume_intersection(wrong*self.pin, self.cap), 1e-6)
        # The roof captures the head before all four feet can leave their guides.
        # This assumes the pin stays seated; retention force requires a physical test.
        self.assertAlmostEqual(volume_intersection(Pos(0, 0, .85)*self.pin, self.upper), 0)
        self.assertGreater(self.upper.bounding_box().max.Z-self.tip-.9, .29)
        for lift in (.9, 1.201, 1.33):
            self.assertGreater(volume_intersection(Pos(0, 0, lift)*self.pin, self.upper), 1e-6)
        # Previous failure: lifted by 1.201 mm, the disk could drift 3.52 mm
        # along the diagonal with all four feet above the guide holes.
        slip = Rot(Z=315)*Pos(3.52, 0, 1.201)*Rot(Z=-315)
        self.assertAlmostEqual(volume_intersection(slip*self.cap, self.upper), 0)
        self.assertGreater(volume_intersection(slip*self.pin, self.upper), 1e-6)

    def test_orientation_about_square_stem(self):
        # Rotating the stem in its own socket is not rotation about the disk.
        # All four orientations seat, but only the centred bar can rock freely.
        axis = Pos(Y=(self.d["peg_width_mm"]-dpad_clearance.HEAD_THICKNESS)/2)
        pivot = Pos(Z=self.pivot)
        for angle in range(0, 360, 90):
            key = axis*Rot(Z=angle)*axis.inverse()*self.pin
            for obstacle in (self.cap, self.upper):
                self.assertAlmostEqual(volume_intersection(key, obstacle), 0)
            collisions = []
            for az in range(0, 360, 45):
                tilt = Rot(Z=az)*Rot(Y=self.d["trial_tilt_deg"])*Rot(Z=-az)
                collisions.append(volume_intersection(pivot*tilt*pivot.inverse()*key, self.upper))
            self.assertEqual(max(collisions) > 1e-6, angle != 0, angle)

    def test_rocking(self):
        report = dpad_common.check_motion(self.d, self.parts, self.feet, self.tip, self.pivot,
                                         (self.upper, self.parts["base"]))
        self.assertGreater(report["min_selected_drop_mm"], .5)
        self.assertGreater(report["min_selected_edge_drop_mm"], report["max_adjacent_edge_drop_mm"])
        self.assertLess(report["max_idle_drop_mm"], 0)
        # Check the key separately: a compound boolean may mask individual collisions.
        d, pivot = self.d, self.pivot
        off, yaw, tilt = d["trial_offset_mm"], d["trial_yaw_deg"], d["trial_tilt_deg"]
        rise = pivot-self.upper.bounding_box().max.Z
        lift = sqrt(rise**2+off*(d["common_bearing_diameter_mm"]-off))-rise
        for az in range(0, 360, 45):
            for side in (-1, 1):
                pos = Pos(off*cos(radians(az)), off*sin(radians(az)), pivot+lift)
                move = pos*Rot(Z=az)*Rot(Y=tilt)*Rot(Z=side*yaw-az)*Pos(0, 0, -pivot)
                key = move*self.pin
                self.assertAlmostEqual(volume_intersection(key, self.upper), 0)
                self.assertGreater(key.bounding_box().min.Z, 1.2)
                self.assertGreater(volume_intersection(Pos(0, 0, 1)*key, self.upper), 1e-6)
