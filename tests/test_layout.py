import tempfile
import shutil
import yaml
import unittest
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.layout import load_parts, overlaps, Part, read_yaml, render_svg, validate

DESIGN = Path(__file__).resolve().parents[1] / "design"


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.parts, self.diameter = load_parts(DESIGN)

    def test_counts(self):
        self.assertEqual(len(self.parts), 56)
        self.assertEqual(sum(p.kind == "key" for p in self.parts), 48)
        self.assertEqual(sum(p.kind == "thumb" for p in self.parts), 5)
        self.assertEqual(sum(p.kind == "palm" for p in self.parts), 2)
        self.assertEqual(self.diameter, 19)

    def test_mirror(self):
        # Check the base grid, not the independently calibrated key overrides.
        with tempfile.TemporaryDirectory() as tmp:
            design = Path(tmp)
            for name in ("layout.yaml", "trackball.yaml", "palm.yaml"):
                shutil.copyfile(DESIGN / name, design / name)
            # Use only the unmodified grid calculation; thumb/palm positions may
            # no longer fit that grid, so test the actual generator in isolation.
            from unittest.mock import patch
            layout = read_yaml(design / "layout.yaml")
            layout["overrides"] = {}
            (design / "layout.yaml").write_text(yaml.safe_dump(layout), encoding="utf-8")
            with patch("scripts.layout.validate"):
                parts, _ = load_parts(design)
        by_id = {p.id: p for p in parts}
        pitch = layout["pitch_mm"][0]
        for col in range(6):
            for row in range(4):
                left = by_id[f"L_C{col}_R{row}"]
                right = by_id[f"R_C{col}_R{row}"]
                self.assertAlmostEqual(left.x + right.x, 5 * pitch)
                self.assertEqual(left.y, right.y)

    def test_right_order(self):
        right = sorted((p for p in self.parts if p.side == "right" and p.kind in ("thumb", "ball")),
                       key=lambda p: p.x)
        self.assertEqual([p.kind for p in right], ["thumb", "thumb", "ball"])
        invalid = [replace(p, x=min(q.x for q in right)-30) if p.kind == "ball" else p for p in self.parts]
        with self.assertRaisesRegex(ValueError, "right thumb order"):
            validate(invalid)

    def test_duplicate(self):
        invalid = self.parts + [self.parts[0]]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate(invalid)

    def test_overlap(self):
        a, b = self.parts[:2]
        invalid = [replace(p, x=a.x, y=a.y) if p.id == b.id else p for p in self.parts]
        with self.assertRaisesRegex(ValueError, "overlap"):
            validate(invalid)

    def test_geometry(self):
        a = Part("A", "left", "key", 0, 0, 18, 18)
        self.assertFalse(overlaps(a, replace(a, x=18)))
        self.assertTrue(overlaps(a, replace(a, x=18, angle=45)))
        ball = Part("B", "left", "ball", 20, 0, 24, 24)
        self.assertTrue(overlaps(a, ball))
        self.assertFalse(overlaps(a, replace(ball, x=22)))

    def test_svg(self):
        svg = render_svg(self.parts, self.diameter)
        self.assertEqual(svg, render_svg(self.parts, self.diameter))
        root = ET.fromstring(svg)
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertEqual(len(root.findall(".//s:g[@data-kind]", ns)), 56)

    def test_duplicate_yaml_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("x: 1\nx: 2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
                read_yaml(path)


if __name__ == "__main__":
    unittest.main()
