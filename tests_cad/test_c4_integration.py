import unittest

from build123d import Box, Pos, Rot

from scripts.c4_integration import models, volume_intersection, extend_region, planar_rectangle, contains, check_usb_exit, cap_envelope
from scripts.layout import Part
from math import radians, tan
from scripts.candidate import default_shape
from scripts.layout import ROOT


class C4IntegrationTests(unittest.TestCase):
    def test_intersection_volume(self):
        frame = Box(10, 10, 2) - Box(8, 8, 4)
        # The bounding boxes overlap, but the inner box is in the empty opening.
        self.assertEqual(volume_intersection(frame, Box(2, 2, 1)), 0.0)
        self.assertEqual(volume_intersection(Box(2, 2, 2), Pos(5, 0, 0)*Box(2, 2, 2)), 0.0)
        self.assertAlmostEqual(volume_intersection(Box(2, 2, 2), Pos(1, 0, 0)*Box(2, 2, 2)), 4.0)

    def test_clearance_models(self):
        shapes, report = models(include_references=True)
        parts = {"c4-left-plate", "c4-right-plate", "c4-left-bottom", "c4-right-bottom"}
        refs = {f"c4-{side}-ref-{kind}" for side in ("left", "right")
                for kind in ("pcb", "battery", "bmp", "sockets", "usb-access",
                             "hatch", "switches", "caps", "top-pins")}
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
            self.assertEqual(report[side]["automatic_extensions"], {"outer": 0, "inner": 0, "pcb": 0})
            x, y = zip(*report[side]["outer_xy_mm"])
            self.assertAlmostEqual(max(x)-min(x), report[side]["size_mm"][0])
            self.assertAlmostEqual(max(y)-min(y), report[side]["size_mm"][1])
            self.assertEqual(len(shapes[f"c4-{side}-ref-top-pins"].solids()), 26)
        self.assertAlmostEqual(shapes["c4-right-bottom"].bounding_box().max.Z,
                               19.3300567, places=5)

    def test_usb_exit(self):
        outside = Box(40, 20, 20)
        for angle in (0, 90, 180, 270):
            case = Rot(Z=angle)*outside
            pose = Rot(Z=angle)
            check_usb_exit(case, pose, 10, 12, -4, 4)
            with self.assertRaisesRegex(ValueError, "unobstructed exterior"):
                check_usb_exit(case, pose, 10, 8, -4, 4)
        # A narrow passage that opens at the center but is still blocked at its edges.
        with self.assertRaisesRegex(ValueError, "unobstructed exterior"):
            check_usb_exit(outside+Pos(8, 20, 0)*Box(10, 25, 20),
                           Pos(0, 0, 0), 10, 12, -4, 4)

    def test_palm_reference_roof(self):
        p = Part("L_PALM", "left", "palm", 0, 0, 28, 20)
        dims = default_shape(ROOT/"design")["dimensions"]
        for tilt in (0, 5, 10, 15):
            roof = cap_envelope(p, dims, tilt)
            bb = roof.bounding_box()
            delta = tan(radians(tilt))*20*.955/2
            self.assertAlmostEqual(bb.max.Z, dims["height"]+dims["palm"]+delta)
            self.assertAlmostEqual(bb.min.Z, dims["height"]+dims["palm"]-delta-1.5)
            self.assertAlmostEqual(roof.volume, 28*20*.955**2*1.5)

    def test_additive_region(self):
        base = planar_rectangle([(0, 0), (10, 0), (10, 100), (0, 100)], 95.25, "right")
        inside = [(2, 10), (5, 10), (5, 20), (2, 20)]
        same, changed = extend_region(base, inside, 95.25, "right", 80)
        self.assertFalse(changed)
        self.assertAlmostEqual(same.volume, base.volume)
        extra = [(8, 10), (12, 10), (12, 20), (8, 20)]
        grown, changed = extend_region(base, extra, 95.25, "right", 80)
        self.assertTrue(changed)
        self.assertAlmostEqual(grown.volume-base.volume, 20)
        self.assertTrue(contains(grown, base))
        with self.assertRaisesRegex(ValueError, "protected front"):
            extend_region(base, [(8, 79), (12, 79), (12, 90), (8, 90)], 95.25, "right", 80)
        with self.assertRaisesRegex(ValueError, "disconnected"):
            extend_region(base, [(20, 10), (22, 10), (22, 20), (20, 20)], 95.25, "right", 80)

    def test_controller_expands_case(self):
        data = default_shape(ROOT/"design")
        data["electronics"]["controller"]["x"] -= 2
        _, report = models(shape=data, include_references=True)
        for side in ("left", "right"):
            self.assertGreater(report[side]["automatic_extensions"]["outer"], 0)
            self.assertGreater(report[side]["added_area_mm2"], 280.124)
            self.assertAlmostEqual(report[side]["size_mm"][0], 150.574, places=2)
            self.assertAlmostEqual(report[side]["size_mm"][1], 116.743, places=2)
            self.assertTrue(report[side]["placement"]["nominal_clearance_pass"])
        data["electronics"]["controller"]["x"] -= 100
        with self.assertRaises(ValueError):
            models(shape=data)

    def test_edited_shape(self):
        data = default_shape(ROOT/"design")
        key = next(p for p in data["candidate"]["parts"] if p["id"] == "L_C2_R2")
        key["y"] += .2
        data["electronics"]["battery"]["x"] += .2
        data["electronics"]["controller"]["y"] += .2
        data["electronics"]["controller"]["angle"] = .1
        shapes, _ = models(shape=data, include_references=True)
        for side, x in (("right", 75.2), ("left", 95.25-75.2)):
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-battery"].center().X, x, places=5)
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-hatch"].center().X, x, places=5)
            pins = shapes[f"c4-{side}-ref-top-pins"].solids()
            self.assertAlmostEqual(sum(p.center().Y for p in pins)/26,
                                   -(38.7+16.52), delta=.001)
        switches = shapes["c4-left-ref-switches"].solids()
        centers = [(s.center().X, -s.center().Y) for s in switches]
        self.assertTrue(any(abs(x-key["x"]) < 1e-6 and abs(y-key["y"]) < 1e-6 for x, y in centers))
        data["dimensions"]["height"] += 1
        with self.assertRaisesRegex(ValueError, "C4 ball height"):
            models(shape=data)
