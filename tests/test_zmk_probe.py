import json
import re
import tempfile
import unittest
from pathlib import Path

from scripts.candidate import default_shape
from scripts.cad_output import design_hashes
from scripts.layout import ROOT, read_yaml
from scripts.pcb_plan import make_plan, write_plan
from scripts.zmk_probe import generate


class ZMKProbeTests(unittest.TestCase):
    def setUp(self):
        design = ROOT/"design"
        self.plan = make_plan(default_shape(design), read_yaml(design/"electronics.yaml"),
                              read_yaml(design/"case.yaml"))
        self.plan["design_sha256"] = design_hashes(design)

    def test_rejects_mixed_dpad_transform_or_stale_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, config = Path(tmp)/"plan", Path(tmp)/"config"
            entries = self.plan["transform"]["map"]
            entries[-1], entries[-2] = entries[-2], entries[-1]
            write_plan(self.plan, source)
            with self.assertRaisesRegex(ValueError, "Stale PCB matrix"):
                generate(source, config)
            entries[-1], entries[-2] = entries[-2], entries[-1]
            self.plan["design_sha256"]["electronics.yaml"] = "stale"
            write_plan(self.plan, source)
            with self.assertRaisesRegex(ValueError, "Stale PCB matrix"):
                generate(source, config)
            self.assertFalse(config.exists())

    def test_probe_uses_one_generation_and_keeps_both_halves_awake(self):
        plan = self.plan
        with tempfile.TemporaryDirectory() as tmp:
            source, config = Path(tmp)/"plan", Path(tmp)/"config"
            write_plan(plan, source)
            # A previous PCB run left valid DTS fragments with different GPIO order.
            rows = plan["sides"]["left"]["rows"]
            rows[0], rows[1] = rows[1], rows[0]
            (source/"matrix.json").write_text(json.dumps(plan))
            (source/"matrix.dtsi").write_text("// stale transform")
            (source/"right.overlay").write_text("// stale GPIOs")
            generate(source, config)
            shield = config/"boards/shields/c4_probe"
            self.assertIn("RC(", (shield/"matrix.dtsi").read_text())
            for side, data in plan["sides"].items():
                overlay = (shield/f"c4_probe_{side}.overlay").read_text()
                pins = re.findall(r"<&gpio(\d+) (\d+) ", overlay)
                self.assertEqual([(int(a), int(b)) for a, b in pins],
                                 [tuple(p[1:]) for p in data["rows"]+data["columns"]] +
                                 [tuple(data["sensor"][n][1:]) for n in ("cs","motion","power")
                                  if n in data["sensor"]])
                conf = (shield/f"c4_probe_{side}.conf").read_text().splitlines()
                self.assertIn("CONFIG_ZMK_SLEEP=n", conf)
                self.assertIn("CONFIG_ZMK_NON_LIPO_ADV_SLEEP_TIMEOUT=0", conf)
                self.assertIn(f"CONFIG_ZMK_KSCAN_EVENT_QUEUE_SIZE={len(data['inputs'])}", conf)
                role = "PERIPHERAL" if side == "left" else "CENTRAL"
                self.assertIn(f"CONFIG_ZMK_SPLIT_BLE_{role}_POSITION_QUEUE_SIZE=26", conf)
            self.assertEqual((config/"c4-probe.patch").read_bytes(),
                             (ROOT/"firmware/c4-probe.patch").read_bytes())

    def test_bindings_follow_physical_inputs(self):
        plan = self.plan
        with tempfile.TemporaryDirectory() as tmp:
            source, config = Path(tmp)/"plan", Path(tmp)/"config"
            write_plan(plan, source)
            generate(source, config)
            shield = config/"boards/shields/c4_probe"
            cells = {}
            for side, data in plan["sides"].items():
                overlay = (shield/f"c4_probe_{side}.overlay").read_text()
                offset = int(re.search(r"col-offset\s*=\s*<(\d+)>", overlay)[1])
                self.assertEqual(offset, 0 if side == "left" else 6)
                for key in data["inputs"]:
                    cells[key["row"], key["column"]+offset] = key["id"]
            matrix = (shield/"matrix.dtsi").read_text()
            keymap = (shield/"c4_probe.keymap").read_text()

        self.assertIn('diode-direction = "row2col"', matrix)
        self.assertEqual(matrix.count("RC("), 47)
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
