"""Design input validation and the unified editor."""
import argparse
from dataclasses import asdict
from itertools import combinations
import json
import os
from math import hypot
from pathlib import Path
import re

from scripts.layout import ROOT, Part, number, overlaps, read_yaml

ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
FIELDS = {"id", "side", "kind", "x", "y", "width", "height", "angle",
          "pair", "row", "column", "cap", "diameter"}
def dimension_spec(design):
    return json.loads((design / "shape-bounds.json").read_text(encoding="utf-8"))

def catalog(design):
    return read_yaml(design / "catalog.yaml")


def revision(design):
    return catalog(design)["revision"]


def compatible_revisions(design):
    return tuple(catalog(design)["compatible_revisions"])


def bounded(value, name, lo, hi):
    v = number(value, name)
    if not lo <= v <= hi:
        raise ValueError(f"{name}: out of range")
    return v


def normalize_candidate(data, design):
    """Accept recognized old layouts, discarding only obsolete display/cap fields."""
    current = revision(design)
    if not isinstance(data, dict) or data.get("revision") not in (current, *compatible_revisions(design)):
        return data
    result = {k: v for k, v in data.items() if k != "guides"}
    if isinstance(data.get("view"), dict):
        result["view"] = {k: v for k, v in data["view"].items() if k != "gap"}
    if isinstance(data.get("parts"), list):
        width, height = catalog(design)["keycaps"]["1.5U"]
        result["parts"] = []
        for raw in data["parts"]:
            if not isinstance(raw, dict):
                result["parts"].append(raw)
                continue
            p = {k: v for k, v in raw.items() if k not in ("radius", "direction", "group")}
            if data["revision"] != current and set(p) == FIELDS and p["kind"] == "palm" and p["cap"] is None:
                p.update(width=width, height=height, cap="1.5U")
            result["parts"].append(p)
        if data["revision"] != current and not any(isinstance(p, dict) and p.get("id") == "L_DPAD" for p in result["parts"]):
            standard = json.loads((design / "keyboard-shape.json").read_text(encoding="utf-8"))["candidate"]["parts"]
            result["parts"].extend(p for p in standard if p["kind"] == "dpad")
        old = {"L_T0": "_T0", "L_T1": "_T1", "L_T2": None, "R_T0": "_T0", "R_T1": "_T1"}
        by_id = {p["id"]: p for p in result["parts"] if isinstance(p, dict) and isinstance(p.get("id"), str)}
        if all(by_id.get(k, {}).get("kind") == "thumb" and by_id[k].get("pair") == v for k, v in old.items()):
            by_id["L_T0"]["pair"] = None
            by_id["L_T2"]["pair"] = "_T0"
    return result


def column_stagger(parts):
    # Project onto the mean column axis: the test is independent of how a
    # half is turned on the desk. No pitch or minimum stagger is prescribed.
    grid = {(p["row"], p["column"]): p for p in parts if p["side"] == "right" and p["kind"] == "key"}
    dx = sum(grid[3,c]["x"]-grid[1,c]["x"] for c in range(6))
    dy = sum(grid[3,c]["y"]-grid[1,c]["y"] for c in range(6))
    length = hypot(dx, dy)
    if not length:
        return False
    dx, dy = dx/length, dy/length
    def along(p): return dx*p["x"]+dy*p["y"]
    def across(p): return dx*p["y"]-dy*p["x"]
    return (all(along(grid[r+1,c]) > along(grid[r,c]) for r in (1,2) for c in range(6))
            and all(across(grid[r,c+1]) > across(grid[r,c]) for r in (1,2,3) for c in range(5))
            and any(abs(along(grid[r,c])-along(grid[r,0])) > 1e-7 for r in (1,2,3) for c in range(1,6)))


def validate_candidate(data, design):
    data = normalize_candidate(data, design)
    if not isinstance(data, dict) or set(data) != {"version", "revision", "name", "parts", "view"}:
        raise ValueError("invalid candidate format")
    if type(data["version"]) not in (int, float) or data["version"] != 2 or data["revision"] not in (revision(design), *compatible_revisions(design)):
        raise ValueError("candidate version or source revision mismatch")
    if not isinstance(data["name"], str) or not 1 <= len(data["name"]) <= 100:
        raise ValueError("invalid candidate name")
    cat = catalog(design)
    raw = data["parts"]
    standard = json.loads((design / "keyboard-shape.json").read_text(encoding="utf-8"))["candidate"]["parts"]
    expected = {p["id"]: p for p in standard}
    if not isinstance(raw, list) or len(raw) != len(expected):
        raise ValueError("expected fixed 43 keys, ball and D-pad")
    parts, ids = [], set()
    diameter = 0
    for item in raw:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("invalid part fields")
        ident, side, kind = item["id"], item["side"], item["kind"]
        if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in ids:
            raise ValueError("invalid or duplicate part ID")
        ids.add(ident)
        if side not in ("left", "right") or kind not in ("key", "thumb", "palm", "ball", "dpad"):
            raise ValueError("invalid side or kind")
        for k in ("x", "y"):
            bounded(item[k], k, -1000, 1000)
        for k in ("width", "height"):
            bounded(item[k], k, 1, 200)
        bounded(item["angle"], "angle", -360, 360)
        for k in ("row", "column"):
            if item[k] is not None and (type(item[k]) not in (int, float) or not 0 <= item[k] <= 99 or item[k] % 1 != 0):
                raise ValueError("invalid row or column")
        original = expected.get(ident)
        if original is None or any(item[k] != original[k] for k in ("side", "kind", "pair", "row", "column")):
            raise ValueError("invalid fixed layout")
        if kind in ("key", "thumb", "palm"):
            if kind == "palm" and item["cap"] != "1.5U":
                raise ValueError("PALM requires a standard 1.5U keycap")
            if not isinstance(item["cap"], str) or cat["keycaps"].get(item["cap"]) != [item["width"], item["height"]]:
                raise ValueError("keycap must use catalog dimensions")
        elif item["cap"] is not None:
            raise ValueError("unexpected keycap")
        if kind == "ball":
            d = number(item["diameter"], "ball diameter", True)
            if diameter or side != "right" or d != original["diameter"] or item["width"] != item["height"] or item["width"] < d or item["angle"] != 0:
                raise ValueError("invalid or multiple trackballs")
            diameter = d
        elif kind == "dpad":
            flange = read_yaml(design / "dpad-test.yaml")["flange_diameter_mm"]
            if side != "left" or item["diameter"] is not None or item["width"] != flange or item["height"] != flange:
                raise ValueError("invalid D-pad envelope")
        elif item["diameter"] is not None:
            raise ValueError("unexpected diameter")
        p = Part(**{k: item[k] for k in asdict(Part("", "", "", 0, 0, 1, 1))})
        p.check()
        parts.append(p)
    for side, thumbs, balls, dpads in (("left", 3, 0, 1), ("right", 2, 1, 0)):
        members = [p for p in raw if p["side"] == side]
        grid = [(p["row"], p["column"]) for p in members if p["kind"] == "key"]
        if len(grid) != 18 or set(grid) != {(r, c) for r in range(1, 4) for c in range(6)} or any(
                sum(p["kind"] == kind for p in members) != count
                for kind, count in (("thumb", thumbs), ("palm", 1), ("ball", balls), ("dpad", dpads))):
            raise ValueError("invalid fixed 3x6 layout")
    if diameter != 40:
        raise ValueError("trackball diameter must be 40 mm")
    pairs = [p["pair"] for p in raw if p["pair"] is not None]
    if any(not isinstance(pair, str) or not pair for pair in pairs) or len(pairs) != 42 or len(set(pairs)) != 21 or any(
            sum(p["pair"] == pair and p["side"] == side for p in raw) != 1
            for pair in set(pairs) for side in ("left", "right")):
        raise ValueError("invalid fixed mirror pairs")
    for a, b in combinations(parts, 2):
        if a.side == b.side and overlaps(a, b):
            raise ValueError(f"overlap: {a.id} / {b.id}")
    axis = read_yaml(design / "case.yaml")["mirror_axis_mm"]
    by_pair = {p["pair"]: p for p in raw if p["side"] == "right" and p["pair"] is not None}
    for p in raw:
        if p["pair"] is None and not (p["kind"] in ("ball", "dpad") or p["side"] == "left" and p["kind"] == "thumb") or p["kind"] in ("ball", "dpad") and p["pair"] is not None:
            raise ValueError("invalid unpaired part")
        if p["side"] == "left" and p["pair"] is not None:
            q = by_pair[p["pair"]]
            if (abs(p["x"]+q["x"]-axis) > .0001 or abs(p["y"]-q["y"]) > .0001
                    or abs((p["angle"]+q["angle"]+180) % 360-180) > .0001
                    or any(p[k] != q[k] for k in ("kind", "row", "column", "cap", "width", "height"))):
                raise ValueError("invalid mirrored layout")
    if not column_stagger(raw):
        raise ValueError("main keys must form three ordered rows and six staggered columns")
    ball = next(p for p in raw if p["kind"] == "ball")
    if any(p["side"] == "right" and p["kind"] == "thumb" and p["x"] >= ball["x"] for p in raw):
        raise ValueError("invalid right thumb order")
    v = data["view"]
    if not isinstance(v, dict) or set(v) != {"px_per_mm", "zoom"}:
        raise ValueError("invalid view")
    bounded(v["px_per_mm"], "monitor calibration", 0.5, 30)
    bounded(v["zoom"], "zoom", 0.1, 5)
    return parts, diameter


def load_candidate(path, design):
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.get("version") == 1:
        return validate_shape(data, design)
    return validate_candidate(data, design)


def electronics_placement(data, design=ROOT/"design"):
    """Validate editable C4 placement; legacy shape files use the standard C4."""
    if "electronics" in data:
        raw = data["electronics"]
    else:
        raw = json.loads((design / "keyboard-shape.json").read_text(encoding="utf-8"))["electronics"]
    if isinstance(raw, dict) and "left_controller" in raw:
        raise ValueError("左BMPの独立配置はエディタでの検討用です。現行の電池蓋・底板には未対応です")
    if not isinstance(raw, dict) or set(raw) != {"battery", "controller"}:
        raise ValueError("invalid electronics placement")
    result = {}
    for kind in ("battery", "controller"):
        fields = {"x": (-1000, 1000), "y": (-1000, 1000), "angle": (-360, 360)}
        if kind == "controller":
            fields["header_gap"] = (0.5, 8)
        values = raw[kind]
        if not isinstance(values, dict) or set(values) != set(fields):
            raise ValueError(f"invalid electronics fields: {kind}")
        result[kind] = {k: bounded(values[k], f"electronics.{kind}.{k}", *limits)
                        for k, limits in fields.items()}
    return result


def shape_dimensions(raw, design):
    if not isinstance(raw, dict):
        raise ValueError("invalid dimensions")
    # Historical defaults are independent of later standard-design edits.
    raw = {"wall": 2, "left_rotation": 0, "right_rotation": 0, **raw}
    spec = dimension_spec(design)
    legacy = ("side", "front", "back")
    if any(k in raw for k in legacy):
        values = [bounded(raw.get(k), k, *spec["margin"][:2]) for k in legacy]
        if not values[0] == values[1] == values[2] or ("margin" in raw and raw["margin"] != values[0]):
            raise ValueError("equal outer margins required")
        raw["margin"] = values[0]
    return {name: (number(raw.get(name), name) if name in ("gap","left_rotation","right_rotation")
                   else bounded(raw.get(name), name, lo, hi)) for name, (lo, hi, _) in spec.items()}


def manual_outlines(data):
    """Optional right-hand convex profiles in layout coordinates (mm)."""
    raw = data.get("outlines", {})
    if not isinstance(raw, dict) or not set(raw) <= {"case", "pcb"}:
        raise ValueError("invalid manual outlines")
    result = {}
    for key, points in raw.items():
        if not isinstance(points, list) or not 3 <= len(points) <= 256:
            raise ValueError("outline requires 3..256 vertices")
        poly = []
        for point in points:
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError("invalid outline vertex")
            poly.append([bounded(v, "outline coordinate", -1000, 1000) for v in point])
        # Every other vertex must be strictly left of each directed edge.
        # This rejects self intersections, duplicates, concavity and collinearity.
        for i, a in enumerate(poly):
            j = (i+1) % len(poly)
            b = poly[j]
            if any((b[0]-a[0])*(q[1]-a[1])-(b[1]-a[1])*(q[0]-a[0]) <= 1e-8
                   for k, q in enumerate(poly) if k not in (i, j)):
                raise ValueError("outline must be a counterclockwise convex polygon")
        result[key] = poly
    return result


def validate_shape(data, design):
    if (not isinstance(data, dict) or type(data.get("version")) not in (int, float) or data["version"] != 1
            or not isinstance(data.get("dimensions"), dict) or not isinstance(data.get("candidate"), dict)):
        raise ValueError("use common keyboard-shape.json (shape v1)")
    parts, diameter = validate_candidate(data["candidate"], design)
    shape_dimensions(data["dimensions"], design)

    electronics_placement(data, design)
    manual_outlines(data)
    return parts, diameter


def normalize_shape(data, design):
    validate_shape(data, design)
    result = {"version": 1, "candidate": {**normalize_candidate(data["candidate"], design), "revision": revision(design)},
              "dimensions": shape_dimensions(data["dimensions"], design),
              "electronics": electronics_placement(data, design)}
    outlines = manual_outlines(data)
    if outlines:
        result["outlines"] = outlines
    return result


def default_shape(design):
    """Load the standard design."""
    data = json.loads((design / "keyboard-shape.json").read_text(encoding="utf-8"))
    validate_shape(data, design)
    return data


def engine_bundle():
    path = Path(os.environ.get("KEYBOARD_3D_BUNDLE", ROOT / "generated/shape-engine.js"))
    if not path.is_file():
        raise SystemExit("3Dエンジンがありません。mise run env で開発コンテナを再構築してください。")
    return path


def editor(design, output, shape=None, outlines=None, meshes=None, engine=None, cad_downloads=None):
    standard = default_shape(design)
    default = standard if shape is None else normalize_shape(shape, design)
    cat = catalog(design)
    case = read_yaml(design / "case.yaml")
    orbit = read_yaml(design / "orbit40-test.yaml")
    electrical = read_yaml(design / "electronics.yaml")
    recess = case["mechanical_trial"]["lid_recess_margin_mm"]
    data = json.dumps({"initial": default["candidate"], "catalog": {"keycaps": cat["keycaps"]},
                       "build_volume": case["printer_build_volume_mm"],
                       "dimension_spec": dimension_spec(design), "default_dimensions": default["dimensions"], "standard_electronics": standard["electronics"],
                       "plate_thickness": case["prototype_plate"]["thickness_mm"],
                       "outer_corner_radius": case["mechanical_trial"]["outer_corner_radius_mm"],
                       "latch_pocket_y": case["mechanical_trial"]["latch_pocket_y_mm"],
                       "latch_pocket_width": case["mechanical_trial"]["latch_pocket_width_mm"],
                       "minimum_latch_wall": case["mechanical_trial"]["latch_pocket_depth_mm"]+case["prototype_plate"]["min_web_mm"],
                       "pcb_edge_clearance": case["mechanical_trial"]["pcb_edge_clearance_mm"],
                       "pcb_switch_support": case["mechanical_trial"]["fit_board_switch_clearance_mm"]+2*case["prototype_plate"]["min_web_mm"],
                       "battery_lid_web": recess+case["prototype_plate"]["min_web_mm"],
                       "battery_lid_recess": recess,
                       "orbit": orbit, "dpad": read_yaml(design / "dpad-test.yaml"),
                       "compatible_revisions": cat["compatible_revisions"],
                       "mirror_axis": case["mirror_axis_mm"],
                       "default_electronics": electronics_placement(default, design),
                       "electronics_spec": electrical["c4_placement"],
                       "left_bmp_preview": json.loads((design / "left-bmp-preview.json").read_text(encoding="utf-8")),
                       "electronics_floor": orbit["sensor_case_floor_mm"],
                       "default_outlines": manual_outlines(default), "cad_outlines": outlines, "cad_meshes": meshes,
                       "cad_downloads": cad_downloads,
                       "switch_cutout": case["prototype_plate"]["switch_cutout_mm"]},
                      ensure_ascii=True).replace("<", "\\u003c")
    scripts = ROOT / "scripts"
    template = (scripts / "designer.html").read_text(encoding="utf-8")
    html = template.replace("__DESIGN_DATA__", data)
    for marker, name in (("__EDITOR_CSS__", "editor.css"),
                         ("__MODEL_JS__", "designer-model.js"), ("__SHAPE_JS__", "shape-model.js"),
                         ("__STATE_JS__", "shape-state.js"), ("__UI_JS__", "designer-ui.js")):
        html = html.replace(marker, (scripts / name).read_text(encoding="utf-8"))
    # Without an engine (e.g. Python unit tests) the same editor still supports 2D.
    view_scripts = [scripts/"studio-view.js"]
    if engine is not None:
        view_scripts[:0] = [engine, scripts/"shape-scene.js"]
    studio = "\n".join("<script>"+p.read_text(encoding="utf-8")+"</script>" for p in view_scripts)
    html = html.replace("__STUDIO_JS__", studio)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("editor", "validate"))
    p.add_argument("--design", type=Path, default=ROOT / "design")
    p.add_argument("--output", type=Path)
    p.add_argument("--input", type=Path)
    args = p.parse_args()
    if args.command == "editor":
        out = args.output or ROOT / "generated" / "calibration.html"
        editor(args.design, out, engine=engine_bundle())
        print(out)
    else:
        path = args.input or ROOT / "generated/keyboard-shape.json"
        parts, diameter = load_candidate(path, args.design)
        print(f"Design: {len(parts)} parts, ball {diameter} mm")


if __name__ == "__main__":
    main()
