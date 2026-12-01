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
