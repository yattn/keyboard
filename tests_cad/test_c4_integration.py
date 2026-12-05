import unittest

from scripts.c4_integration import models


class C4IntegrationTests(unittest.TestCase):
    def test_clearance_models(self):
        shapes, report = models()
        self.assertEqual(set(shapes), {"c4-left-plate", "c4-right-plate",
                                       "c4-left-bottom", "c4-right-bottom"})
        self.assertEqual(report["left"]["switch_count"], 22)
        self.assertEqual(report["right"]["switch_count"], 21)
        self.assertEqual(report["ball_center_z_mm"], 25)
        self.assertEqual(report["sensor_tilt_deg"], 56)
        for shape in shapes.values():
            self.assertTrue(shape.is_valid and shape.is_manifold)
        for side in ("left", "right"):
            self.assertAlmostEqual(shapes[f"c4-{side}-plate"].bounding_box().max.Z, 20)
            self.assertAlmostEqual(shapes[f"c4-{side}-bottom"].bounding_box().min.Z, 0)
            self.assertAlmostEqual(report[side]["size_mm"][0], 150.574, places=2)
            self.assertAlmostEqual(report[side]["size_mm"][1], 116.743, places=2)
        self.assertAlmostEqual(shapes["c4-right-bottom"].bounding_box().max.Z,
                               19.3300567, places=5)
