import unittest
from math import hypot, sqrt, pi

from scripts.layout import ROOT, read_yaml
from scripts.candidate import default_shape
from scripts.orbit_support import geometry, seats, seat_post, seat_coupon, coupon_diameters, seat_name
from scripts.plate import settings


class OrbitSupportTests(unittest.TestCase):
    def test_contact_and_fit(self):
        design = ROOT / "design"
        data = read_yaml(design / "orbit40-test.yaml")
        g = geometry(data, default_shape(ROOT/"design")["dimensions"])
        self.assertAlmostEqual(hypot(g["contact_r"], g["ball_center_z"]-g["contact_z"]), 21.5)
        dims = default_shape(design)["dimensions"]
        self.assertAlmostEqual(g["ball_center_z"]-20, dims["height"]+dims["exposure"]-40)
        self.assertAlmostEqual(g["depth"], 1.1)
        self.assertGreater(g["contact_r"]-g["pocket"]-g["opening"], 1)
        self.assertGreater(g["opening"]-sqrt(20**2-(g["ball_center_z"]-g["height"])**2), .79)
        for x,y in seats(g):
            shape = seat_post(g,x,y)
            self.assertTrue(shape.is_valid and shape.is_manifold)
            self.assertAlmostEqual(shape.bounding_box().size.X, 2*g["post_radius"])
            self.assertAlmostEqual(shape.bounding_box().size.Z, g["height"])
            self.assertAlmostEqual(shape.volume, pi*(g["post_radius"]**2*g["height"]-g["pocket"]**2*g["depth"]))

    def test_reject_thin_wall(self):
        data = read_yaml(ROOT/"design/orbit40-test.yaml")
        data["min_web_mm"] = 5
        with self.assertRaises(ValueError):
            geometry(data, default_shape(ROOT/"design")["dimensions"])

    def test_seat_coupons(self):
        design = ROOT / "design"
        data = read_yaml(design / "orbit40-test.yaml")
        g, s = geometry(data, default_shape(ROOT/"design")["dimensions"]), settings(design)
        self.assertEqual(coupon_diameters(data, g), (3.1, 3.2, 3.3))
        for diameter in coupon_diameters(data, g):
            shape = seat_coupon(g, diameter, s)
            self.assertTrue(shape.is_valid and shape.is_manifold)
            radius = diameter/2 + g["post_radius"]-g["pocket"]
            self.assertAlmostEqual(shape.bounding_box().size.X, 2*radius)
            self.assertAlmostEqual(shape.bounding_box().size.Y, 2*radius)
            self.assertAlmostEqual(shape.bounding_box().size.Z, g["height"])
            self.assertAlmostEqual(shape.volume, pi*(radius**2*g["height"]-(diameter/2)**2*g["depth"]), places=5)
        # The nominal coupon must be exactly the same geometry as a case post.
        self.assertAlmostEqual(seat_coupon(g, 2*g["pocket"], s).volume, seat_post(g, 0, 0).volume)
        with self.assertRaises(ValueError):
            seat_coupon(g, 2.9, s)
        data["support_seat_coupon_diameters_mm"] = [3.1, 3.3]
        with self.assertRaises(ValueError):
            coupon_diameters(data, g)

    def test_seat_filenames(self):
        from pathlib import Path
        self.assertEqual(
            [Path(seat_name(d)).with_suffix(".stl").name for d in (3.1, 3.2, 3.3)],
            ["seat-3p10mm.stl", "seat-3p20mm.stl", "seat-3p30mm.stl"],
        )
