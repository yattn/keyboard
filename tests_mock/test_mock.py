import copy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import trimesh

from scripts.candidate import default_shape
from scripts.layout import ROOT
from scripts.mock import Mock, generate, footprint, OPEN_RIM, OPEN_CLEARANCE


class PrintMockTests(unittest.TestCase):
    def setUp(self):
        self.data = default_shape(ROOT/"design")

    def test_c4(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            generate(self.data, out)
            report = json.loads((out/"report.json").read_text())
            self.assertEqual(json.loads((out/"keyboard-shape.json").read_text()), self.data)
            self.assertEqual(set(report["parts"]), {"shell-left", "shell-right", "palm-L_PALM", "palm-R_PALM"})
            self.assertEqual(report["ball_bottom_mm"], 5)
            self.assertEqual(report["ball_mouth_mm"], 41.5)
            self.assertEqual(report["palm_tilt_deg"], 10)
            for name in report["parts"]:
                mesh = trimesh.load_mesh(out/(name+".stl"))
                self.assertTrue(mesh.is_watertight and mesh.is_winding_consistent)
                self.assertTrue(np.all(mesh.extents <= 180.001))
                self.assertAlmostEqual(mesh.bounds[0, 2], 0, places=6)
            self.assertEqual(report["parts"]["shell-left"]["size_mm"], report["parts"]["shell-right"]["size_mm"])
            with self.assertRaisesRegex(ValueError, "empty"):
                generate(self.data, out)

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
            self.assertEqual(a["palm_wall_mm"], b["palm_wall_mm"])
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
            for name in ("palm-L_PALM", "palm-R_PALM"):
                self.assertEqual(a["parts"][name], b["parts"][name])
            self.assertLess(b["total_volume_mm3"], a["total_volume_mm3"])
        with self.assertRaisesRegex(ValueError, "profile"):
            Mock(self.data, profile="unknown")

    def test_open_deck_preserves_all_mounts(self):
        standard = Mock(self.data)
        opened = Mock(self.data, profile="open")
        self.assertEqual(standard.parts, opened.parts)
        self.assertEqual(standard.wall, opened.wall)
        self.assertEqual(standard.t, opened.t)
        self.assertEqual(standard.cut, opened.cut)
        self.assertEqual(standard.seat_depth, opened.seat_depth)
        self.assertEqual(standard.open, opened.open)
        self.assertEqual(standard.seat, opened.seat)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            generate(self.data, out, "open")
            for side in ("left", "right"):
                cuts = opened.openings(side)
                self.assertTrue(cuts)
                for g in cuts:
                    self.assertGreaterEqual(g.distance(opened.outlines[side].boundary), OPEN_RIM-1e-6)
                    for part in opened.parts:
                        if part["side"] == side:
                            self.assertGreaterEqual(g.distance(footprint(part)), OPEN_CLEARANCE-1e-6)
                mesh = trimesh.load_mesh(out/("shell-"+side+".stl"))
                baseline = standard.shell(side)
                np.testing.assert_allclose(mesh.extents, baseline.extents, atol=.001)
                self.assertAlmostEqual(baseline.volume-mesh.volume,
                                       sum(g.area for g in cuts)*opened.t, delta=.05)
                self.assertTrue(mesh.is_watertight and mesh.is_winding_consistent)
            self.assertEqual(json.loads((out/"keyboard-shape.json").read_text()), self.data)

    def test_previous_c3(self):
        data = json.loads((ROOT/"trials/fan-C3.json").read_text())
        model = Mock(data)
        for side in ("left", "right"):
            mesh = model.shell(side)
            self.assertTrue(mesh.is_watertight)
            np.testing.assert_allclose(mesh.extents, [150.574, 116.743, 20], atol=.002)
        self.assertAlmostEqual(model.shell("left").volume*.0013, 34.03, places=2)
        self.assertAlmostEqual(model.shell("right").volume*.0013, 33.29, places=2)

    def test_reject_bad_geometry(self):
        data = copy.deepcopy(self.data)
        data["dimensions"]["exposure"] = 15
        with self.assertRaisesRegex(ValueError, "seat"):
            Mock(data)
        data = copy.deepcopy(self.data)
        data["dimensions"]["palm"] = 0
        with self.assertRaisesRegex(ValueError, "PALM"):
            Mock(data).palm(next(p for p in data["candidate"]["parts"] if p["kind"] == "palm"))
