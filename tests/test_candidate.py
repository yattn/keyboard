import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts.candidate import extract_candidate, load_candidate, initial, editor, validate_candidate, compatible_revisions, revision, default_shape, default_candidate, electronics_placement, validate_shape
from scripts.layout import ROOT


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.design = ROOT / "design"
        self.data = initial(self.design)

    def test_initial(self):
        parts, diameter = validate_candidate(self.data, self.design)
        self.assertEqual(len(parts), 56)
        self.assertEqual(diameter, 19)

    def test_thumb_mirror_pairs(self):
        by_id = {p["id"]: p for p in self.data["parts"]}
        self.assertIsNone(by_id["L_T0"]["pair"])
        self.assertIsNone(by_id["R_BALL"]["pair"])
        self.assertEqual(by_id["L_T2"]["pair"], by_id["R_T0"]["pair"])
        self.assertEqual(by_id["L_T1"]["pair"], by_id["R_T1"]["pair"])
        self.assertNotEqual(by_id["L_T1"]["pair"], by_id["L_T2"]["pair"])

    def test_orbit_trials_and_compatibility(self):
        a = json.loads((ROOT / "trials/ergonomic-A.json").read_text(encoding="utf-8"))
        b = json.loads((ROOT / "trials/orbit40-B.json").read_text(encoding="utf-8"))
        self.assertIn(a["revision"], compatible_revisions(self.design))
        self.assertIn("30cd91ed9e7f612506721378ab578f846b8236f3c4167d2f38ef4dad3997d215", compatible_revisions(self.design))
        legacy = dict(b, revision="30cd91ed9e7f612506721378ab578f846b8236f3c4167d2f38ef4dad3997d215")
        self.assertEqual(validate_candidate(legacy, self.design), validate_candidate(b, self.design))
        self.assertEqual(b["revision"], revision(self.design))
        self.assertEqual(validate_candidate(a, self.design)[1], 34)
        self.assertEqual(validate_candidate(b, self.design)[1], 40)
        self.assertEqual([p for p in a["parts"] if p["kind"] != "ball"],
                         [p for p in b["parts"] if p["kind"] != "ball"])

    def test_default_c4(self):
        raw = json.loads((ROOT / "trials/fan-C4.json").read_text(encoding="utf-8"))
        self.assertEqual(default_shape(self.design), raw)
        self.assertEqual(default_candidate(self.design), raw["candidate"])
        parts, diameter = validate_candidate(raw["candidate"], self.design)
        self.assertEqual((len(parts), diameter), (44, 40))
        self.assertEqual(sum(p.kind in ("key", "thumb") for p in parts), 41)
        d = raw["dimensions"]
        self.assertEqual((d["height"], d["exposure"], d["key"], d["palm"]), (20, 25, 12, 14.5))
        self.assertEqual(raw["palm_caps"], {"left": "C", "right": "C"})
        self.assertEqual(d["height"] + d["exposure"] - diameter, 5)
        self.assertEqual(raw["candidate"]["revision"], revision(self.design))
        c3 = json.loads((ROOT / "trials/fan-C3.json").read_text(encoding="utf-8"))
        validate_candidate(c3["candidate"], self.design)
        self.assertEqual([p for p in raw["candidate"]["parts"] if p["kind"] != "palm"],
                         [p for p in c3["candidate"]["parts"] if p["kind"] != "palm"])
        palms = [p for p in raw["candidate"]["parts"] if p["kind"] == "palm"]
        self.assertEqual([(p["x"], p["y"], p["width"], p["height"], p["angle"]) for p in palms],
                         [(8, 83.5, 28, 20, 0), (87.25, 83.5, 28, 20, 0)])

    def test_electronics_placement(self):
        data = default_shape(self.design)
        expected = electronics_placement(data)
        self.assertEqual(expected["battery"], {"x": 75, "y": 68, "angle": 0})
        self.assertEqual(expected["controller"], {"x": -28, "y": 38.5, "angle": 0, "header_gap": 2.5})
        del data["electronics"]
        self.assertEqual(electronics_placement(data), expected)
        data["electronics"] = copy.deepcopy(expected)
        data["electronics"]["controller"]["angle"] = 12.5
        validate_shape(data, self.design)
        data["electronics"]["controller"]["header_gap"] = 0
        with self.assertRaisesRegex(ValueError, "header_gap"):
            validate_shape(data, self.design)
        data["electronics"] = None
        with self.assertRaisesRegex(ValueError, "electronics"):
            validate_shape(data, self.design)

    def test_common_shape_input(self):
        path = ROOT / 'trials/balanced-C.json'
        raw = json.loads(path.read_text())
        self.assertEqual(load_candidate(path, self.design), validate_candidate(raw['candidate'], self.design))
        self.assertEqual(extract_candidate(self.data), self.data)
        with self.assertRaises(ValueError):
            extract_candidate({'version': 1, 'candidate': self.data})

    def test_variable_parts_and_diameter(self):
        self.data["parts"] = [p for p in self.data["parts"] if p["pair"] != "_C0_R0"]
        ball = next(p for p in self.data["parts"] if p["kind"] == "ball")
        ball.update(x=45, y=145, diameter=34, width=39, height=39)
        parts, diameter = validate_candidate(self.data, self.design)
        self.assertEqual(len(parts), 54)
        self.assertEqual(diameter, 34)

    def test_reject_non_catalog(self):
        ball = next(p for p in self.data["parts"] if p["kind"] == "ball")
        ball["diameter"] = 19.5
        with self.assertRaisesRegex(ValueError, "trackball"):
            validate_candidate(self.data, self.design)

    def test_reject_overlap_and_stale(self):
        a, b = self.data["parts"][:2]
        a.update(x=b["x"], y=b["y"])
        with self.assertRaisesRegex(ValueError, "overlap"):
            validate_candidate(self.data, self.design)
        self.data["revision"] = "old"
        with self.assertRaisesRegex(ValueError, "revision"):
            validate_candidate(self.data, self.design)

    def test_editor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "designer.html"
            editor(self.design, path)
            s = path.read_text()
            self.assertNotIn("__MODEL_JS__", s)
            self.assertNotIn("__UI_JS__", s)
            self.assertIn("application/json", s)
            self.assertIn("Prototype C4 - PALM mechanical fit", s)
