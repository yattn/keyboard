"""Compare the dynamic editor polygons against CAD."""
import json
from pathlib import Path
import sys

from shapely.geometry import Polygon

from scripts.candidate import electronics_placement, validate_shape, manual_outlines
from scripts.case_outline import case_plan, mirror
from math import cos, pi
from scripts.layout import ROOT, read_yaml

def same(actual, expected, label):
    assert actual.is_valid, label + ": invalid polygon"
    difference = actual.symmetric_difference(expected).area
    assert difference < 1e-5, f"{label}: polygon difference {difference:.9f} mm²"


def main(path):
    design = ROOT / "design"
    case = read_yaml(design / "case.yaml")
    axis = case["mirror_axis_mm"]
    spec = read_yaml(design / "electronics.yaml")["c4_placement"]
    cases = json.loads(Path(path).read_text())
    for item in cases:
        name, shape = item["name"], item["shape"]
        if item.get("input"):
            try:
                validate_shape(shape, design)
            except ValueError:
                accepted = False
            else:
                accepted = True
            assert accepted == item["valid"], f"{name}: input validation differs"
            print(f"{name}: both manufacturing input checks agree")
            continue
        parts, _ = validate_shape(shape, design)
        electronics = {**spec, **electronics_placement(shape)}
        try:
            plan = case_plan(parts, axis, shape["dimensions"], electronics, case, manual_outlines(shape))
        except ValueError as error:
            assert not item["valid"], f"{name}: unexpected CAD rejection: {error}"
            assert item["warnings"], f"{name}: editor missed CAD rejection"
            print(f"{name}: both reject/warn ({error})")
            continue
        assert item["valid"], f"{name}: CAD unexpectedly accepted invalid placement"
        assert not item["warnings"], f"{name}: unexpected editor warning {item['warnings']}"
        assert plan["outer"].symmetric_difference(plan["outer"].convex_hull).area < 1e-6
        assert plan["minimum_wall_mm"] >= shape["dimensions"]["wall"]*cos(pi/20)-1e-4
        assert {h["side"] for h in item["halves"]} == {"left", "right"}
        for half in item["halves"]:
            for region in ("outer", "inner", "pcb") if "pcb" in shape.get("outlines", {}) else ("outer", "inner"):
                expected = plan[region]
                if half["side"] == "left":
                    expected = mirror(expected, axis)
                actual = Polygon([(x, -y) for x, y in half[region]])
                same(actual, expected, f"{name}: {half['side']} {region}")
        print(f"{name}: both outer/inner polygons match")


if __name__ == "__main__":
    main(sys.argv[1])
