import re
import tempfile
import unittest
from pathlib import Path

from scripts.candidate import default_shape
from scripts.layout import ROOT, read_yaml
from scripts.pcb_plan import make_plan, write_plan
from scripts.zmk_probe import generate


class ZMKProbeTests(unittest.TestCase):
    def test_bindings_follow_physical_inputs(self):
        design = ROOT/"design"
        plan = make_plan(default_shape(design), read_yaml(design/"electronics.yaml"),
                         read_yaml(design/"case.yaml"))
        with tempfile.TemporaryDirectory() as tmp:
            source, config = Path(tmp)/"plan", Path(tmp)/"config"
            write_plan(plan, source)
            generate(source, config)
            shield = config/"boards/shields/c4_probe"
            cells = {}
            for side, data in plan["sides"].items():
                overlay = (shield/f"c4_probe_{side}.overlay").read_text()
                offset = int(re.search(r"col-offset\s*=\s*<(\d+)>", overlay)[1])
                for key in data["inputs"]:
                    cells[key["row"], key["column"]+offset] = key["id"]
            matrix = (shield/"matrix.dtsi").read_text()
            keymap = (shield/"c4_probe.keymap").read_text()

        # Resolve the generated RC map, not just the number of bindings.
        ids = [cells[int(r), int(c)] for r, c in re.findall(r"RC\((\d+),(\d+)\)", matrix)]
        self.assertEqual(len(set(ids)), 47)
        base, pointer, numbers = [
            dict(zip(ids, re.split(r"\s+(?=&)", row.strip()), strict=True))
            for row in re.findall(r"bindings\s*=\s*<([^>]+)>", keymap)
        ]
        self.assertTrue(all(b.startswith(("&kp ", "&mo ")) for b in base.values()))
        self.assertEqual((base["R_PALM"], base["L_T2"]), ("&mo 1", "&mo 2"))
        self.assertEqual((base["R_T0"], base["R_T1"]), ("&kp DEL", "&kp SPACE"))
        for c, letter in zip((4, 3, 2), "JKL"):
            key = f"R_C{c}_R2"
            self.assertEqual(base[key], "&kp "+letter)
            self.assertEqual(pointer[key], "&mkp "+{"J": "LCLK", "K": "MCLK", "L": "RCLK"}[letter])
        for direction in ("UP", "DOWN", "LEFT", "RIGHT"):
            key = "L_DPAD_"+direction
            self.assertEqual(base[key], "&kp "+direction)
            self.assertEqual(pointer[key], "&msc SCRL_"+direction)
        self.assertEqual({b for b in numbers.values() if b.startswith("&kp N")},
                         {f"&kp N{n}" for n in range(10)})
