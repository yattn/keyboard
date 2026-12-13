import copy
import json
import tempfile
import shutil
import unittest
from pathlib import Path

from scripts.candidate import load_candidate, editor, validate_candidate, compatible_revisions, revision, default_shape, electronics_placement, validate_shape, normalize_shape
from scripts.layout import ROOT


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.design = ROOT / "design"
        self.data = default_shape(self.design)["candidate"]

    def test_standard_geometry(self):
        parts, diameter = validate_candidate(self.data, self.design)
        self.assertEqual((len(parts), diameter), (45, 40))
        for side, count in (("left", 3), ("right", 2)):
            raw = [p for p in self.data["parts"] if p["side"] == side]
            self.assertEqual({(p["row"], p["column"]) for p in raw if p["kind"] == "key"},
                             {(r, c) for r in range(1, 4) for c in range(6)})
            self.assertEqual(sum(p["kind"] == "thumb" for p in raw), count)
            self.assertEqual(sum(p["kind"] == "palm" for p in raw), 1)
        self.assertEqual([sum(p.side == side and p.kind in ("key", "thumb", "palm") for p in parts)
                          for side in ("left", "right")], [22, 21])
        right = sorted((p for p in parts if p.side == "right" and p.kind in ("thumb", "ball")),
                       key=lambda p: p.x)
        self.assertEqual([p.kind for p in right], ["thumb", "thumb", "ball"])
        from scripts.layout import read_yaml
        axis = read_yaml(self.design/"case.yaml")["mirror_axis_mm"]
        for p in self.data["parts"]:
            if p["side"] != "left" or p["pair"] is None:
                continue
            q = next(q for q in self.data["parts"] if q["side"] == "right" and q["pair"] == p["pair"])
            self.assertAlmostEqual(p["x"]+q["x"], axis, places=3)
            self.assertAlmostEqual(p["y"], q["y"], places=3)
            self.assertAlmostEqual(p["angle"], -q["angle"], places=3)

    def test_dpad_placement_and_migration(self):
        data = copy.deepcopy(self.data)
        dp = next(p for p in data["parts"] if p["kind"] == "dpad")
        dp.update(x=55, angle=15)
        validate_candidate(data, self.design)
        old = copy.deepcopy(self.data)
        old["revision"] = compatible_revisions(self.design)[0]
        old["parts"] = [p for p in old["parts"] if p["kind"] != "dpad"]
        self.assertEqual(validate_candidate(old, self.design), validate_candidate(self.data, self.design))
        dp["width"] += 1
        with self.assertRaises(ValueError):
            validate_candidate(data, self.design)

    def test_corrupted_standard_mirror_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = Path(tmp)/"design"
            shutil.copytree(self.design, design)
            data = default_shape(self.design)
            a, b = (next(p for p in data["candidate"]["parts"] if p["id"] == ident)
                    for ident in ("R_C0_R1", "R_C0_R2"))
            a["row"], b["row"] = b["row"], a["row"]
            (design/"keyboard-shape.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "mirrored layout"):
                validate_candidate(data["candidate"], design)

    def test_thumb_mirror_pairs(self):
        by_id = {p["id"]: p for p in self.data["parts"]}
        self.assertIsNone(by_id["L_T0"]["pair"])
        self.assertIsNone(by_id["R_BALL"]["pair"])
        self.assertEqual(by_id["L_T2"]["pair"], by_id["R_T0"]["pair"])
        self.assertEqual(by_id["L_T1"]["pair"], by_id["R_T1"]["pair"])
        self.assertNotEqual(by_id["L_T1"]["pair"], by_id["L_T2"]["pair"])

    def test_revision_compatibility(self):
        self.assertIn("a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f", compatible_revisions(self.design))
        legacy = dict(self.data, revision="30cd91ed9e7f612506721378ab578f846b8236f3c4167d2f38ef4dad3997d215")
        self.assertEqual(validate_candidate(legacy, self.design), validate_candidate(self.data, self.design))

    def test_default_c4(self):
        raw = json.loads((ROOT / "design/keyboard-shape.json").read_text(encoding="utf-8"))
        self.assertEqual(default_shape(self.design), raw)
        parts, diameter = validate_candidate(raw["candidate"], self.design)
        self.assertEqual((len(parts), diameter), (45, 40))
        self.assertEqual(sum(p.kind in ("key", "thumb") for p in parts), 41)
        d = raw["dimensions"]
        self.assertNotIn("palm", d)
        self.assertNotIn("palm_caps", raw)
        self.assertGreater(d["height"] + d["exposure"] - diameter, 0)
        self.assertEqual(raw["candidate"]["revision"], revision(self.design))
        palms = [p for p in raw["candidate"]["parts"] if p["kind"] == "palm"]
        self.assertEqual([(p["width"], p["height"]) for p in palms], [(27.525, 18)]*2)
        self.assertTrue(all(p["cap"] == "1.5U" for p in palms))

    def test_design_directory_supplies_json_and_legacy_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = Path(tmp)/"design"
            shutil.copytree(self.design, design)
            standard = default_shape(self.design)
            standard["dimensions"]["height"] = 20
            standard["candidate"]["name"] = "alternate"
            standard["electronics"]["battery"]["x"] -= 1
            (design/"keyboard-shape.json").write_text(json.dumps(standard))
            self.assertEqual(default_shape(design), standard)
            legacy = dict(standard)
            del legacy["electronics"]
            self.assertEqual(normalize_shape(legacy, design)["electronics"], standard["electronics"])
            html = Path(tmp)/"designer.html"
            editor(design, html)
            self.assertIn('"name": "alternate"', html.read_text())

    def test_legacy_palm_migrates_without_moving_keys(self):
        data = default_shape(self.design)
        data["candidate"]["revision"] = "a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f"
        data["dimensions"]["palm"] = 14.5
        data["palm_caps"] = {"left": "C", "right": "C"}
        data["candidate"]["view"]["gap"] = 65
        for p in data["candidate"]["parts"]:
            p.update(radius=0, direction=0)
            if p["kind"] == "palm":
                p.update(cap=None, width=28, height=20)
        new = normalize_shape(data, self.design)
        self.assertNotIn("palm_caps", new)
        self.assertNotIn("palm", new["dimensions"])
        self.assertNotIn("gap", new["candidate"]["view"])
        self.assertTrue(all("radius" not in p and "direction" not in p for p in new["candidate"]["parts"]))
        for old, part in zip(data["candidate"]["parts"], new["candidate"]["parts"]):
            self.assertEqual((old["id"], old["x"], old["y"], old["angle"]),
                             (part["id"], part["x"], part["y"], part["angle"]))
            if part["kind"] == "palm":
                self.assertEqual((part["cap"], part["width"], part["height"]), ("1.5U", 27.525, 18))
            else:
                self.assertEqual({k: v for k, v in old.items() if k not in ("radius", "direction")}, part)
        current = default_shape(self.design)
        palm = next(p for p in current["candidate"]["parts"] if p["kind"] == "palm")
        palm.update(cap="1U", width=18, height=18)
        with self.assertRaisesRegex(ValueError, "1.5U"):
            validate_shape(current, self.design)

    def test_electronics_placement(self):
        data = default_shape(self.design)
        expected = electronics_placement(data)
        self.assertEqual(expected, data["electronics"])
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

    def test_preview_cannot_silently_generate_mirrored_cad(self):
        trial = json.loads((self.design/"left-bmp-preview.json").read_text())
        data = default_shape(self.design)
        data["electronics"]["left_controller"] = trial["left_controller"]
        with self.assertRaisesRegex(ValueError, "左BMP"):
            validate_shape(data, self.design)

    def test_common_shape_input(self):
        path = ROOT / 'design/keyboard-shape.json'
        raw = json.loads(path.read_text())
        self.assertEqual(load_candidate(path, self.design), validate_candidate(raw['candidate'], self.design))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"candidate.json"
            path.write_text(json.dumps(self.data), encoding="utf-8")
            self.assertEqual(load_candidate(path, self.design), validate_candidate(self.data, self.design))
            path.write_text(json.dumps({"version": 1, "candidate": self.data}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_candidate(path, self.design)

    def test_fixed_layout(self):
        for edit in ("remove", "add", "diameter", "pair", "row", "mirror", "thumb_order"):
            with self.subTest(edit=edit):
                data = copy.deepcopy(self.data)
                parts = data["parts"]
                ball = next(p for p in parts if p["kind"] == "ball")
                if edit == "remove":
                    parts.pop()
                elif edit == "add":
                    parts.append(dict(parts[0], id="extra"))
                elif edit == "diameter":
                    ball.update(diameter=34)
                elif edit == "pair":
                    parts[0]["pair"] = None
                elif edit == "row":
                    parts[0]["row"] = 99
                elif edit == "mirror":
                    parts[0]["y"] += .1
                else:
                    ball.update(x=-100, y=150)
                with self.assertRaises(ValueError):
                    validate_candidate(data, self.design)
        parts = self.data["parts"]
        pair = parts[0]["pair"]
        for p in parts:
            if p["pair"] == pair:
                p["y"] += .1
        validate_candidate(self.data, self.design)

    def test_reject_non_catalog(self):
        ball = next(p for p in self.data["parts"] if p["kind"] == "ball")
        ball["diameter"] = 19.5
        with self.assertRaisesRegex(ValueError, "trackball"):
            validate_candidate(self.data, self.design)

    def test_manual_outlines_roundtrip(self):
        data = default_shape(self.design)
        data["outlines"] = {"case": [[0, 0], [100, 0], [100, 100], [0, 100]]}
        self.assertEqual(normalize_shape(data, self.design)["outlines"], data["outlines"])
        for poly in ([[0, 0], [10, 10], [0, 10], [10, 0]],
                     [[0, 0], [1, 0], [2, 0]],
                     [[0, 0], [1, 0], [0, None]]):
            data["outlines"]["case"] = poly
            with self.assertRaises(ValueError):
                validate_shape(data, self.design)

    def test_wall_legacy_and_validation(self):
        data = default_shape(self.design)
        wall = data["dimensions"].pop("wall")
        self.assertEqual(normalize_shape(data, self.design)["dimensions"]["wall"], wall)
        data["dimensions"]["wall"] = 2.1
        data["dimensions"].pop("left_rotation")
        data["dimensions"]["right_rotation"] = 25
        normalized = normalize_shape(data, self.design)["dimensions"]
        self.assertEqual(normalized["wall"], 2.1)
        self.assertEqual(normalized["left_rotation"], 0)
        self.assertEqual(normalized["right_rotation"], 25)
        data["dimensions"]["wall"] = None
        with self.assertRaises(ValueError):
            validate_shape(data, self.design)

    def test_legacy_margin_and_obsolete_fields(self):
        data = default_shape(self.design)
        legacy = copy.deepcopy(data)
        margin = legacy["dimensions"].pop("margin")
        legacy["dimensions"].update(side=margin, front=margin, back=margin)
        legacy["candidate"]["guides"] = []
        legacy["candidate"]["parts"][0]["group"] = "old"
        self.assertEqual(normalize_shape(legacy, self.design), data)
        legacy["dimensions"]["front"] += 1
        with self.assertRaises(ValueError):
            normalize_shape(legacy, self.design)

    def test_dimension_consistency(self):
        for field, value in (("margin", 0), ("exposure", 41)):
            data = default_shape(self.design)
            data["dimensions"][field] = value
            with self.assertRaises(ValueError):
                validate_shape(data, self.design)

    def test_invalid_shape_input(self):
        data = default_shape(self.design)
        data["electronics"]["controller"]["header_gap"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"shape.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "header_gap"):
                load_candidate(path, self.design)

    def test_reject_overlap_and_stale(self):
        a, b = self.data["parts"][:2]
        a.update(x=b["x"], y=b["y"])
        with self.assertRaisesRegex(ValueError, "overlap"):
            validate_candidate(self.data, self.design)
        self.data["revision"] = "old"
        with self.assertRaisesRegex(ValueError, "revision"):
            validate_candidate(self.data, self.design)

    def test_partial_or_mixed_bundle_is_not_published(self):
        from scripts.cad_output import design_hashes, fresh_output
        from scripts.pages import stage
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root/"public"
            with self.assertRaises(RuntimeError):
                with fresh_output(output) as run:
                    (run/"half.stl").write_bytes(b"partial")
                    raise RuntimeError("interrupted")
            self.assertFalse(output.exists())
            (root/"keyboard-shape.json").write_text("{}")
            report = {"asset_sha256": {"keyboard-shape.json": "wrong"},
                      "design_sha256": design_hashes(self.design)}
            (root/"integration-report.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "mixed"):
                stage(root, output)
            self.assertFalse(output.exists())
            report["design_sha256"]["case.yaml"] = "changed"
            (root/"integration-report.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "design inputs changed"):
                stage(root, output)
            self.assertFalse(output.exists())
            with fresh_output(output) as run:
                (run/"ready").write_text("original")
            with self.assertRaisesRegex(ValueError, "empty"):
                with fresh_output(output): pass
            self.assertEqual((output/"ready").read_text(), "original")

    def test_editor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "designer.html"
            editor(self.design, path)
            s = path.read_text()
            self.assertNotIn("__MODEL_JS__", s)
            self.assertNotIn("__UI_JS__", s)
            self.assertIn("application/json", s)
            self.assertIn(json.dumps("キーボード設計", ensure_ascii=True), s)
            self.assertNotIn('id="studio-trial"', s)
            self.assertNotIn('"trials":', s)
            self.assertNotIn('"standard_shape":', s)
            self.assertNotIn('"matrix_candidate"', s)
