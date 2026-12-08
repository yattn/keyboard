import copy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import trimesh

from scripts.candidate import default_shape
from scripts.layout import ROOT
from scripts.mock import Mock, generate


class PrintMockTests(unittest.TestCase):
    def setUp(self):
        self.data = default_shape(ROOT/"design")

    def test_c4(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            generate(self.data, out)
            report = json.loads((out/"report.json").read_text())
            self.assertEqual(json.loads((out/"keyboard-shape.json").read_text()), self.data)
            self.assertEqual(set(report["parts"]), {"shell-left", "shell-right"})
            self.assertEqual(report["ball_bottom_mm"], 5)
            self.assertEqual(report["ball_mouth_mm"], 41.5)
            for name in report["parts"]:
                mesh = trimesh.load_mesh(out/(name+".stl"))
                self.assertTrue(mesh.is_watertight and mesh.is_winding_consistent)
                self.assertTrue(np.all(mesh.extents <= 180.001))
                self.assertAlmostEqual(mesh.bounds[0, 2], 0, places=6)
            self.assertEqual(report["parts"]["shell-left"]["size_mm"], report["parts"]["shell-right"]["size_mm"])
            with self.assertRaisesRegex(ValueError, "empty"):
                generate(self.data, out)

    def test_shared_outline_changes_with_controller(self):
        baseline = Mock(self.data)
        self.assertAlmostEqual(baseline.outlines["right"].area, 14983.510509, places=3)
        data = copy.deepcopy(self.data)
        data["electronics"]["controller"]["x"] -= 2
        moved = Mock(data)
        self.assertGreater(moved.outlines["right"].area, baseline.outlines["right"].area)
        data["electronics"]["controller"]["x"] += 4
        self.assertLess(Mock(data).outlines["right"].area, baseline.outlines["right"].area)
        data["electronics"]["controller"]["x"] = -1000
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

    def test_previous_c3(self):
        data = json.loads((ROOT/"trials/fan-C3.json").read_text())
        model = Mock(data)
        for side in ("left", "right"):
            mesh = model.shell(side)
            self.assertTrue(mesh.is_watertight)
            np.testing.assert_allclose(mesh.extents, [150.574, 116.743, 20], atol=.002)
        self.assertTrue(all(p["cap"] == "1.5U" for p in model.parts if p["kind"] == "palm"))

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
