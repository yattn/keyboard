import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build123d import Pos, Rot

from scripts import dpad_common, dpad_trial
from scripts.enclosure import cylinder
from scripts.layout import ROOT, dpad_projection, read_yaml
from scripts.plate import save, settings, volume_intersection
from tests_cad.check_c4_stls import check


class CommonPlaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        cls.d = read_yaml(design/"dpad-test.yaml")
        cls.s = settings(design)
        cls.deck = read_yaml(design/"electronics.yaml")["c4_placement"]["pcb_top_below_plate_mm"]

    def test_common_datum_and_exchange(self):
        d = self.d
        for lift in (0, *(n/10 for n in dpad_trial.HEIGHT_LIFTS)):
            with self.subTest(lift=lift):
                parts, feet, tip, pivot = dpad_common.geometry(d, self.s, self.deck, lift)
                cap, face, upper = parts["cap"], parts["face"], parts["upper"]
                self.assertEqual(set(parts), {"upper", "cap", "face", "base"})
                self.assertAlmostEqual(upper.bounding_box().min.Z, 0)
                self.assertAlmostEqual(upper.bounding_box().max.Z, self.deck)
                self.assertAlmostEqual(face.bounding_box().max.Z-self.deck, dpad_projection(d))
                self.assertAlmostEqual(tip, d["trial_membrane_height_mm"]-lift)
                self.assertAlmostEqual(cap.bounding_box().min.Z, tip)
                # A continuous, flat floor underneath every contact; no riser or bore.
                t = d["plate_thickness_mm"]
                land = cylinder(d["gauge_diameter_mm"]/2, -t, 0)
                self.assertAlmostEqual(volume_intersection(land, parts["base"]), land.volume)
                self.assertAlmostEqual(volume_intersection(Pos(0, 0, t)*land, parts["base"]), 0)
                for x, y in feet:
                    probe = Pos(x, y)*cylinder(d["common_tip_flat_mm"]/2, tip, pivot)
                    self.assertAlmostEqual(volume_intersection(probe, cap), probe.volume)
                for dz in (0, 0.5, 1, self.deck):
                    self.assertAlmostEqual(volume_intersection(Pos(0, 0, dz)*cap, upper), 0)
                with TemporaryDirectory() as tmp:
                    cap_path = Path(tmp)/"cap"
                    save(dpad_trial.print_pose("cap", cap), cap_path)
                    check(cap_path.with_suffix(".stl"))
                for yaw in (-15, 15):
                    self.assertGreater(volume_intersection(Rot(Z=yaw)*cap, upper), 0)

    def test_unworkable_geometry(self):
        for change in ({"common_bearing_diameter_mm": 7.8}, {"common_tip_flat_mm": 0.2},
                       {"common_foot_opening_mm": 5}, {"common_foot_opening_mm": 12}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                dpad_common.geometry({**self.d, **change}, self.s, self.deck, 0)
