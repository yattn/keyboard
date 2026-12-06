import unittest

from scripts.c4_integration import models


class C4IntegrationTests(unittest.TestCase):
    def test_clearance_models(self):
        shapes, report = models(include_references=True)
        parts = {"c4-left-plate", "c4-right-plate", "c4-left-bottom", "c4-right-bottom"}
        refs = {f"c4-{side}-ref-{kind}" for side in ("left", "right")
                for kind in ("pcb", "battery", "bmp", "sockets", "usb-access")}
        self.assertEqual(set(shapes), parts | refs | {"c4-right-ref-ball"})
        self.assertEqual(report["left"]["switch_count"], 22)
        self.assertEqual(report["right"]["switch_count"], 21)
        self.assertEqual(report["ball_center_z_mm"], 25)
        self.assertEqual(report["sensor_tilt_deg"], 56)
        for name in parts:
            self.assertTrue(shapes[name].is_valid and shapes[name].is_manifold)
        for name in refs:
            self.assertGreater(shapes[name].volume, 0)
        self.assertFalse(report["final_fit_verified"])
        self.assertEqual(report["protected_front_y_mm"], 80)
        for side in ("left", "right"):
            self.assertAlmostEqual(shapes[f"c4-{side}-plate"].bounding_box().max.Z, 20)
            self.assertAlmostEqual(shapes[f"c4-{side}-bottom"].bounding_box().min.Z, 0)
            self.assertAlmostEqual(report[side]["size_mm"][0], 150.574, places=2)
            self.assertAlmostEqual(report[side]["size_mm"][1], 116.743, places=2)
            self.assertTrue(report[side]["placement"]["nominal_clearance_pass"])
            self.assertEqual(report[side]["placement"]["top_pin_conflicts"], 0)
            self.assertAlmostEqual(report[side]["placement"]["battery_pcb_gap_mm"], 1.2)
            self.assertAlmostEqual(report[side]["added_area_mm2"], 280.124, delta=.1)
        self.assertAlmostEqual(shapes["c4-right-bottom"].bounding_box().max.Z,
                               19.3300567, places=5)
