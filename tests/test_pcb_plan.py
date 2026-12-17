import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.cad_output import pcb_geometry, shape_digest
from scripts.candidate import PREVIOUS_REVISION, default_shape
from scripts.layout import ROOT, read_yaml
from scripts.pcb_plan import make_plan, write_plan


class PCBPlanTests(unittest.TestCase):
    def setUp(self):
        self.shape = default_shape(ROOT/"design")
        self.electrical = read_yaml(ROOT/"design/electronics.yaml")
        self.case = read_yaml(ROOT/"design/case.yaml")

    def test_matrix_and_gpio(self):
        plan = make_plan(self.shape, self.electrical, self.case)
        left, right = (plan["sides"][s] for s in ("left", "right"))
        self.assertEqual([len(x["inputs"]) for x in (left, right)], [26, 21])
        self.assertEqual([len(x["rows"]) for x in (left, right)], [5, 4])
        self.assertEqual([len(x["columns"]) for x in (left, right)], [6, 6])
        self.assertEqual(left["unused_bmp_pins"], [1, 2, 5, 6, 7, 8, 12])
        self.assertEqual(right["unused_bmp_pins"], [2, 12, 16])
        dpad = [x for x in left["inputs"] if x["switch"] == "rubber"]
        self.assertEqual([(x["id"], x["row"], x["column"]) for x in dpad],
                         [(f"L_DPAD_{d}", 4, c) for c, d in enumerate(("UP", "DOWN", "LEFT", "RIGHT"))])
        self.assertTrue(all(x["placement"] is None for x in dpad))
        positions = plan["transform"]["map"]
        self.assertEqual(len({(p["row"], p["column"]) for p in positions}), 47)
        self.assertEqual(len({p["id"] for p in positions}), 47)
        self.assertEqual(plan["transform"]["columns"], 12)
        self.assertEqual(plan["transform"]["rows"], 5)
        for side in (left, right):
            for x in side["inputs"]:
                n = x["nets"]
                self.assertEqual(n["diode_anode"], f'ROW{x["row"]}')
                self.assertEqual(n["diode_cathode"], n["switch_a"])
                self.assertEqual(n["switch_b"], f'COL{x["column"]}')
        self.assertAlmostEqual(plan["pcb_top_z_mm"], self.shape["dimensions"]["height"]-
                               self.electrical["c4_placement"]["pcb_top_below_plate_mm"])

    def test_reordering_and_geometry(self):
        original = make_plan(self.shape, self.electrical, self.case)
        changed = copy.deepcopy(self.shape)
        changed["candidate"]["parts"].reverse()
        self.assertEqual(make_plan(changed, self.electrical, self.case), original)
        p = next(x for x in changed["candidate"]["parts"] if x["id"] == "L_T0")
        p["x"] += 0.5
        p["angle"] += 2
        plan = make_plan(changed, self.electrical, self.case)
        self.assertEqual(plan["transform"], original["transform"])
        actual = next(x for x in plan["sides"]["left"]["inputs"] if x["id"] == "L_T0")
        self.assertEqual(actual["placement"], {k: p[k] for k in ("x", "y", "angle")})

    def test_posture_keeps_copper_but_not_the_asset_identity(self):
        saved = copy.deepcopy(self.shape)
        saved["dimensions"].update(gap=50, left_rotation=-25, right_rotation=40)
        saved["candidate"]["view"].update(zoom=1.25, px_per_mm=3.95)
        saved["candidate"]["name"] = "desk"
        original = pcb_geometry(self.shape)
        self.assertEqual(pcb_geometry(saved), original)
        self.assertNotEqual(shape_digest(saved), shape_digest(self.shape))
        for change in ("placement", "controller", "height", "outline"):
            with self.subTest(change=change):
                edited = copy.deepcopy(saved)
                if change == "placement":
                    next(p for p in edited["candidate"]["parts"] if p["id"] == "L_T0")["x"] += .1
                elif change == "controller":
                    edited["electronics"]["controller"]["x"] += .1
                elif change == "height":
                    edited["dimensions"]["height"] += .1
                else:
                    edited["outlines"] = {"pcb": [[0, 0], [120, 0], [120, 110], [0, 110]]}
                self.assertNotEqual(pcb_geometry(edited), original)

    def test_saved_palm_uses_the_same_upgrade_as_cad(self):
        saved = copy.deepcopy(self.shape)
        saved["candidate"]["revision"] = PREVIOUS_REVISION
        right = next(p for p in saved["candidate"]["parts"] if p["id"] == "R_PALM")
        right.update(cap="1.5U", width=27.525, x=87.25)
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp)/"saved.json", Path(tmp)/"matrix"
            source.write_text(json.dumps(saved))
            subprocess.run([sys.executable, "-m", "scripts.pcb_plan", "--input", source, "--output", out],
                           check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
            matrix = json.loads((out/"matrix.json").read_text())
            self.assertEqual(matrix["sides"], make_plan(self.shape, self.electrical, self.case)["sides"])
            self.assertEqual(json.loads(source.read_text()), saved)

    def test_right_connector_follows_case_datum(self):
        case = copy.deepcopy(self.case)
        xy = case["mechanical_trial"]["fpc_connector_xy_mm"]
        xy[0] += .25
        sides = make_plan(self.shape, self.electrical, case)["sides"]
        self.assertNotIn("fpc_connector_xy_mm", sides["left"])
        self.assertEqual(sides["right"]["fpc_connector_xy_mm"], xy)

    def test_aa_connector_follows_case_datum(self):
        case = copy.deepcopy(self.case)
        case["mechanical_trial"]["battery_connector_xy_mm"] = [6.2, 8.75]
        sides = make_plan(self.shape, self.electrical, case)["sides"]
        self.assertEqual(sides["right"]["battery_connector"],
                         {"x": 6.2, "y": 8.75, "angle": 90})
        self.assertAlmostEqual(sides["left"]["battery_connector"]["x"],
                               case["mirror_axis_mm"]-6.2)
        self.assertEqual(sides["left"]["battery_connector"]["y"], 8.75)
        self.assertEqual(sides["left"]["battery_connector"]["angle"], -90)

    def test_rear_controls_follow_common_placement(self):
        shape = copy.deepcopy(self.shape)
        c = shape["electronics"]["controller"]
        c.update(x=12, y=18, angle=33)
        case = copy.deepcopy(self.case)
        case["mechanical_trial"].update(power_switch_body_y_mm=4, power_switch_x_mm=20,
                                         power_switch_body_mm=[9, 6, 3])
        plan = make_plan(shape, self.electrical, case)
        axis = case["mirror_axis_mm"]
        for side, x, angle, sw in (("right", 12, 33, 20), ("left", axis-12, -33, axis-20)):
            data = plan["sides"][side]
            self.assertEqual(data["controller"], {"x": x, "y": 18, "angle": angle})
            self.assertEqual(data["power_switch_xy_mm"], [sw, 7])

    def test_duplicate_cell_and_gpio(self):
        data = copy.deepcopy(self.shape)
        p = next(x for x in data["candidate"]["parts"] if x["id"] == "L_C0_R1")
        p["column"] = 1
        with self.assertRaises(ValueError):
            make_plan(data, self.electrical, self.case)
        data = copy.deepcopy(self.electrical)
        data["matrix_candidate"]["right_sensor"]["motion"] = data["matrix_candidate"]["columns"][0]
        with self.assertRaises(ValueError):
            make_plan(self.shape, data, self.case)

    def test_output(self):
        plan = make_plan(self.shape, self.electrical, self.case)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_plan(plan, out)
            self.assertEqual(json.loads((out/"matrix.json").read_text()), plan)
            self.assertEqual([p.name for p in out.iterdir()], ["matrix.json"])
