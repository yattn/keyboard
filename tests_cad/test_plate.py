import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from build123d import import_step
from scripts.layout import ROOT
from scripts.plate import coupon, save, settings


class PlateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = settings(ROOT / "design")

    def test_coupons(self):
        for size in self.s.coupons:
            with self.subTest(size=size):
                shape = coupon(size, self.s)
                self.assertTrue(shape.is_valid)
                self.assertAlmostEqual(shape.bounding_box().size.Z, self.s.thickness)
                self.assertEqual(len(shape.solids()), 1)

    def test_build_volume_rejected(self):
        with self.assertRaisesRegex(ValueError, "build volume"):
            coupon(self.s.coupons[0], replace(self.s, build_volume=(10, 10, 10)))

    def test_exports(self):
        shape = coupon(self.s.coupons[0], self.s)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "coupon"
            save(shape, path)
            loaded = import_step(str(path.with_suffix(".step")))
            self.assertAlmostEqual(shape.volume, loaded.volume, places=5)
            data = path.with_suffix(".stl").read_bytes()
            triangles = struct.unpack_from("<I", data, 80)[0]
            self.assertGreater(triangles, 0)
            self.assertEqual(len(data), 84+50*triangles)


if __name__ == "__main__":
    unittest.main()
