import struct
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from build123d import import_step
from scripts.layout import ROOT
from scripts.candidate import default_shape, validate_shape, validate_candidate
from scripts.plate import coupon, plate, save, settings, main
from unittest.mock import patch


class PlateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = settings(ROOT / "design")
        cls.parts, cls.diameter = validate_shape(default_shape(ROOT/"design"), ROOT/"design")

    def test_coupons(self):
        for size in self.s.coupons:
            with self.subTest(size=size):
                shape = coupon(size, self.s)
                self.assertTrue(shape.is_valid)
                self.assertAlmostEqual(shape.bounding_box().size.Z, self.s.thickness)
                self.assertEqual(len(shape.solids()), 1)

    def test_plates(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                shape = plate(self.parts, self.diameter, side, self.s)
                self.assertTrue(shape.is_manifold)
                self.assertAlmostEqual(shape.bounding_box().size.Z, self.s.thickness)
                # The upper planar face has one inner wire per through hole or marker.
                # Check separate through holes via the bottom face, which has no markers.
                face = min(shape.faces(), key=lambda f: f.center().Z)
                self.assertEqual(len(face.wires()), 1 + sum(p.side == side and p.kind != "ball" for p in self.parts))

    def test_web_rejected(self):
        with self.assertRaisesRegex(ValueError, "insufficient material"):
            plate(self.parts, self.diameter, "left", replace(self.s, web=6, margin=6))

    def test_build_volume_rejected(self):
        with self.assertRaisesRegex(ValueError, "build volume"):
            coupon(self.s.coupons[0], replace(self.s, build_volume=(10, 10, 10)))

    def test_variable_trial(self):
        data = default_shape(ROOT/"design")["candidate"]
        data["parts"] = [p for p in data["parts"] if p["pair"] != "_C0_R1"]
        ball = next(p for p in data["parts"] if p["kind"] == "ball")
        ball.update(x=45, y=145, diameter=34, width=39, height=39)
        parts, diameter = validate_candidate(data, ROOT / "design")
        for side, count in (("left", 21), ("right", 20)):
            shape = plate(parts, diameter, side, self.s)
            self.assertTrue(shape.is_valid)
            face = min(shape.faces(), key=lambda f: f.center().Z)
            self.assertEqual(len(face.wires()), count + 1)

    def test_reject_invalid_common_input_before_export(self):
        data = default_shape(ROOT/"design")
        data["electronics"]["controller"]["header_gap"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"shape.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            output = Path(tmp)/"out"
            with patch("sys.argv", ["plate", "plate", "--candidate", str(path), "--output", str(output)]):
                with self.assertRaisesRegex(ValueError, "header_gap"):
                    main()
            self.assertFalse(output.exists())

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
