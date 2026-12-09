import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from scripts.layout import overlaps, Part, read_yaml


class LayoutGeometryTests(unittest.TestCase):
    def test_geometry(self):
        a = Part("A", "left", "key", 0, 0, 18, 18)
        self.assertFalse(overlaps(a, replace(a, x=18)))
        self.assertTrue(overlaps(a, replace(a, x=18, angle=45)))
        ball = Part("B", "left", "ball", 20, 0, 24, 24)
        self.assertTrue(overlaps(a, ball))
        self.assertFalse(overlaps(a, replace(ball, x=22)))

    def test_duplicate_yaml_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("x: 1\nx: 2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
                read_yaml(path)
