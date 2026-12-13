import unittest

from build123d import Pos, Rot

from scripts.dpad_trial import models, stop_yaw
from scripts.enclosure import volume_intersection
from scripts.layout import ROOT, read_yaml
from scripts.plate import settings


class DpadTrialTests(unittest.TestCase):
    def test_geometry(self):
        data = read_yaml(ROOT/"design/dpad-test.yaml")
        parts, report = models(data, settings(ROOT/"design"))
        self.assertEqual(set(parts), {"upper", "base", "rocker"})
        self.assertEqual(len(report["rigid_sampled_poses"]), 64)
        self.assertEqual(report["radial_yaw_edge_poses"], 144)
        self.assertGreater(report["min_selected_drop_mm"], report["max_unselected_drop_mm"])
        # These neutral offsets were unconstrained by the old flat support.
        for pose in (Pos(.5,0,0), Pos(0,-.5,0), Rot(Z=15), Rot(Z=-15)):
            self.assertGreater(volume_intersection(pose*parts["rocker"],parts["base"]), 1e-6)
        # Formerly admissible at rest, both positions jammed under tilt.
        for pose in (Rot(Z=4), Pos(0,.2,0)*Rot(Z=2)):
            self.assertGreater(volume_intersection(pose*parts["rocker"],parts["base"]), 1e-6)
        for dx, dy in ((0,0),(.2,0),(0,.2)):
            beyond = Pos(dx,dy,0)*Rot(Z=stop_yaw(data,dx,dy)+.2)
            self.assertGreater(volume_intersection(beyond*parts["rocker"],parts["base"]), 1e-6)
        self.assertFalse(report["membrane_verified"])
        self.assertFalse(report["electrical_verified"])
        self.assertFalse(report["print_verified"])
        self.assertTrue(all(p.is_valid and p.is_manifold and len(p.solids()) == 1
                            for p in parts.values()))

    def test_invalid_opening(self):
        data = read_yaml(ROOT/"design/dpad-test.yaml")
        data["opening_diameter_mm"] = data["cap_diameter_mm"]
        with self.assertRaises(ValueError):
            models(data, settings(ROOT/"design"))
