import unittest

from scripts.dpad_trial import models
from scripts.layout import ROOT, read_yaml
from scripts.plate import settings


class DpadTrialTests(unittest.TestCase):
    def test_geometry(self):
        data = read_yaml(ROOT/"design/dpad-test.yaml")
        parts, report = models(data, settings(ROOT/"design"))
        self.assertEqual(set(parts), {"upper", "base", "rocker"})
        self.assertEqual(len(report["rigid_sampled_poses"]), 64)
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
