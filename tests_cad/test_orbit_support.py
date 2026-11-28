import unittest
from math import hypot, sqrt

from scripts.layout import ROOT, read_yaml
from scripts.orbit_support import geometry, ring
from scripts.plate import settings


class OrbitSupportTests(unittest.TestCase):
    def test_contact_and_fit(self):
        design = ROOT / "design"
        data = read_yaml(design / "orbit40-test.yaml")
        g = geometry(data)
        self.assertAlmostEqual(hypot(g["contact_r"], g["ball_center_z"]-g["contact_z"]), 21.5)
        self.assertAlmostEqual(g["ball_center_z"]-20, 5)
        self.assertAlmostEqual(g["depth"], 1.1)
        self.assertGreater(g["contact_r"]-g["pocket"]-g["opening"], 1)
        self.assertGreater(g["opening"]-sqrt(20**2-(g["ball_center_z"]-g["height"])**2), .79)
        shape = ring(g, settings(design))
        self.assertTrue(shape.is_valid)
        self.assertTrue(shape.is_manifold)
        self.assertAlmostEqual(shape.bounding_box().size.X, 45)
        self.assertAlmostEqual(shape.bounding_box().size.Z, g["height"])

    def test_reject_thin_wall(self):
        data = read_yaml(ROOT/"design/orbit40-test.yaml")
        data["outer_diameter_mm"] = 35
        with self.assertRaises(ValueError):
            geometry(data)
