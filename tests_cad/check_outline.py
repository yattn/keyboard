"""Compare editor polygons against CAD and the approved pre-1.5U C4 front."""
import json
from pathlib import Path
import sys

from shapely.geometry import Polygon, box

from scripts.candidate import default_shape, electronics_placement, validate_shape
from scripts.case_outline import case_plan, mirror
from scripts.layout import ROOT, read_yaml

# Right-side contour at Y >= 80 in CAD coordinates, from the approved C4
# at 0c755698, before the PALM dimensions changed. Frozen independently
# of the current layout and front-clearance settings.
OLD_FRONT = Polygon([
    (-34.225397461, -109.238088146), (-35.461465439, -109.042314211),
    (-36.576538470, -108.474156124), (-37.461465439, -107.589229155),
    (-38.029623526, -106.474156124), (-43.292314211, -89.260670516),
    (-43.488088146, -88.024602539), (-43.292314211, -86.788534561),
    (-41.307862133, -80), (106.176665570, -80), (105.25, -93.5),
    (105.054226065, -94.736067977), (104.486067977, -95.851141009),
    (103.601141009, -96.736067977), (102.486067977, -97.304226065),
    (35.117473216, -114.735383619), (32.975600223, -115.271894874),
    (31.739532245, -115.467668809), (29.555385657, -115.791656350),
    (27.35, -115.9), (25.144614343, -115.791656350),
])
FRONT = box(-1000, -1000, 1000, -80)


def same(actual, expected, label):
    assert actual.is_valid, label + ": invalid polygon"
    difference = actual.symmetric_difference(expected).area
    assert difference < 1e-5, f"{label}: polygon difference {difference:.9f} mm²"


def main(path):
    design = ROOT / "design"
    standard = default_shape(design)
    reference, _ = validate_shape(standard, design)
    axis = 5 * read_yaml(design / "layout.yaml")["pitch_mm"][0]
    case = read_yaml(design / "case.yaml")
    spec = read_yaml(design / "electronics.yaml")["c4_placement"]
    cases = json.loads(Path(path).read_text())
    for item in cases:
        name, shape = item["name"], item["shape"]
        parts, _ = validate_shape(shape, design)
        electronics = {**spec, **electronics_placement(shape)}
        try:
            plan = case_plan(parts, axis, shape["dimensions"], electronics,
                             case, reference, standard["dimensions"])
        except ValueError as error:
            assert not item["valid"], f"{name}: unexpected CAD rejection: {error}"
            assert item["warnings"], f"{name}: editor missed CAD rejection"
            print(f"{name}: both reject/warn ({error})")
            continue
        assert item["valid"], f"{name}: CAD unexpectedly accepted invalid placement"
        assert not item["warnings"], f"{name}: unexpected editor warning {item['warnings']}"
        same(plan["outer"].intersection(FRONT), OLD_FRONT, name + ": approved front")
        assert {h["side"] for h in item["halves"]} == {"left", "right"}
        for half in item["halves"]:
            for region in ("outer", "inner"):
                expected = plan[region]
                if half["side"] == "left":
                    expected = mirror(expected, axis)
                actual = Polygon([(x, -y) for x, y in half[region]])
                same(actual, expected, f"{name}: {half['side']} {region}")
        print(f"{name}: front and both outer/inner polygons match")


if __name__ == "__main__":
    main(sys.argv[1])
