import copy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import trimesh

from scripts.candidate import default_shape
from scripts.layout import ROOT, read_yaml
from scripts.mock import Mock, generate


class PrintMockTests(unittest.TestCase):
    def setUp(self):
        self.data = default_shape(ROOT/"design")

    def test_c4(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            model = Mock(self.data)
            generate(self.data, out)
            report = json.loads((out/"report.json").read_text())
            self.assertEqual(json.loads((out/"keyboard-shape.json").read_text()), self.data)
            self.assertEqual(set(report["parts"]), {"shell-left", "shell-right"})
            self.assertNotIn("total_estimated_g_at_1_30", report)
            self.assertTrue(all("estimated_g_at_1_30" not in part for part in report["parts"].values()))
            self.assertAlmostEqual(report["ball_bottom_mm"], self.data["dimensions"]["height"]+self.data["dimensions"]["exposure"]-40)
            self.assertEqual(report["ball_mouth_mm"], 41.5)
            self.assertEqual(report["dpad_opening_mm"], read_yaml(ROOT/"design/dpad-test.yaml")["opening_diameter_mm"])
            for name in report["parts"]:
                mesh = trimesh.load_mesh(out/(name+".stl"))
                self.assertTrue(mesh.is_watertight and mesh.is_winding_consistent)
                self.assertTrue(np.all(mesh.extents <= 180.001))
                x0,y0,x1,y1 = model.outlines[name.removeprefix("shell-")].bounds
                np.testing.assert_allclose(mesh.extents, [x1-x0, y1-y0, self.data["dimensions"]["height"]], atol=.002)
                self.assertAlmostEqual(mesh.bounds[0, 2], 0, places=6)
            self.assertEqual(report["parts"]["shell-left"]["size_mm"], report["parts"]["shell-right"]["size_mm"])
            with self.assertRaisesRegex(ValueError, "empty"):
                generate(self.data, out)

    def test_shared_outline_changes_with_battery(self):
        baseline = Mock(self.data)
        data = copy.deepcopy(self.data)
        data["electronics"]["battery"]["x"] -= 2
        moved = Mock(data)
        self.assertGreater(moved.outlines["right"].area, baseline.outlines["right"].area)
        data["electronics"]["battery"]["x"] += 4
        self.assertLessEqual(Mock(data).outlines["right"].area, baseline.outlines["right"].area+1e-6)
        data["electronics"]["battery"]["x"] = -1000
        with self.assertRaises(ValueError):
            Mock(data)

    def test_reject_nonintegrated_outline(self):
        data = copy.deepcopy(self.data)
        data["dimensions"]["margin"] = data["dimensions"]["wall"]
        with self.assertRaises(ValueError):
            Mock(data)

    def test_fast_keeps_reference_geometry(self):
        standard = Mock(self.data)
        fast = Mock(self.data, profile="fast")
        self.assertEqual(standard.parts, fast.parts)
        self.assertEqual(standard.t, fast.t)
        self.assertEqual(standard.cut, fast.cut)
        self.assertEqual(standard.seat_depth, fast.seat_depth)
        self.assertEqual(standard.open, fast.open)
        self.assertEqual(standard.seat, fast.seat)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for profile in ("standard", "fast"):
                generate(self.data, root/profile, profile)
            a, b = (json.loads((root/p/"report.json").read_text()) for p in ("standard", "fast"))
            self.assertEqual((a["wall_mm"], b["wall_mm"]), (1.2, .9))
            self.assertEqual(a["deck_mm"], b["deck_mm"])
            for side in ("left", "right"):
                outer = standard.outlines[side]
                self.assertTrue(outer.equals(fast.outlines[side]))
                left = a["parts"]["shell-"+side]
                right = b["parts"]["shell-"+side]
                self.assertEqual(left["size_mm"], right["size_mm"])
                expected = (outer.buffer(-fast.wall, join_style=1).area -
                            outer.buffer(-standard.wall, join_style=1).area) * (standard.h-standard.t)
                self.assertAlmostEqual(left["volume_mm3"]-right["volume_mm3"], expected, delta=.002)
                self.assertGreater(left["volume_mm3"], right["volume_mm3"])
            self.assertLess(b["total_volume_mm3"], a["total_volume_mm3"])
        with self.assertRaisesRegex(ValueError, "profile"):
            Mock(self.data, profile="unknown")

    def test_reject_bad_geometry(self):
        data = copy.deepcopy(self.data)
        data["dimensions"]["exposure"] = 15
        with self.assertRaisesRegex(ValueError, "seat"):
            Mock(data)
        data = copy.deepcopy(self.data)
        palm = next(p for p in data["candidate"]["parts"] if p["kind"] == "palm")
        palm.update(cap="1U", width=18, height=18)
        with self.assertRaisesRegex(ValueError, "PALM"):
            Mock(data)
