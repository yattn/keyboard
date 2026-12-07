"""Independent layout candidates, not a replacement for the official YAML."""
import argparse
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import re

from scripts.calibrate import snapshot
from scripts.layout import ROOT, Part, number, overlaps, read_yaml

ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
FIELDS = {"id", "side", "kind", "x", "y", "width", "height", "angle",
          "pair", "row", "column", "group", "cap", "diameter"}
SHAPE_BOUNDS = {"height": (12, 50), "side": (1, 20), "front": (1, 25), "back": (1, 25),
                "key": (6, 20), "exposure": (4, 55), "gap": (5, 200)}


def catalog(design):
    return read_yaml(design / "catalog.yaml")


def revision(design):
    return sha256(snapshot(design)["revision"].encode()
                  + (design / "catalog.yaml").read_bytes()).hexdigest()


# Catalog and PALM migrations preserve key centers and planar angles.
# Bind compatibility to exact hashes, never arbitrary old designs.
COMPATIBLE_REVISIONS = {
    "96a95ffa29155d07b362a18918474be40f4ce51ee8cf02b644145e8231047237": ("a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f", "30cd91ed9e7f612506721378ab578f846b8236f3c4167d2f38ef4dad3997d215", "72ca9ed59f15be3830e6fc621611a8cad61571cbe0542b4a928f8ac7c79df976"),
    "30cd91ed9e7f612506721378ab578f846b8236f3c4167d2f38ef4dad3997d215": ("72ca9ed59f15be3830e6fc621611a8cad61571cbe0542b4a928f8ac7c79df976",),
    "a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f": ("30cd91ed9e7f612506721378ab578f846b8236f3c4167d2f38ef4dad3997d215", "72ca9ed59f15be3830e6fc621611a8cad61571cbe0542b4a928f8ac7c79df976"),
}


def compatible_revisions(design):
    return COMPATIBLE_REVISIONS.get(revision(design), ())


def initial(design):
    base = snapshot(design)
    cat = catalog(design)
    parts = []
    for p in base["parts"]:
        ident = p["id"]
        m = re.fullmatch(r"[LR]_C(\d+)_R(\d+)", ident)
        match = next((k for k, v in cat["keycaps"].items()
                      if v == [p["width"], p["height"]]), None)
        # Thumb IDs run left to right on both halves; mirror the inner keys.
        pair = {"L_T0": None, "L_T1": "_T1", "L_T2": "_T0",
                "R_T0": "_T0", "R_T1": "_T1", "R_BALL": None}.get(ident, ident[1:])
        parts.append(dict(p, pair=pair, row=int(m[2]) if m else None,
                          column=int(m[1]) if m else None,
                          group="thumb" if p["kind"] == "thumb" else "",
                          cap=match if p["kind"] in ("key", "thumb", "palm") else None,
                          diameter=base["diameter"] if p["kind"] == "ball" else None))
    return dict(version=2, revision=revision(design), name="Prototype",
                parts=parts, guides=[], view={"px_per_mm": 3.78, "zoom": 1})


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
    result = {**data}
    if isinstance(data.get("view"), dict):
        result["view"] = {k: v for k, v in data["view"].items() if k != "gap"}
    if isinstance(data.get("parts"), list):
        width, height = catalog(design)["keycaps"]["1.5U"]
        result["parts"] = []
        for raw in data["parts"]:
            if not isinstance(raw, dict):
                result["parts"].append(raw)
                continue
            p = {k: v for k, v in raw.items() if k not in ("radius", "direction")}
            if data["revision"] != current and set(p) == FIELDS and p["kind"] == "palm" and p["cap"] is None:
                p.update(width=width, height=height, cap="1.5U")
            result["parts"].append(p)
    return result


def validate_candidate(data, design):
    data = normalize_candidate(data, design)
    if not isinstance(data, dict) or set(data) != {"version", "revision", "name", "parts", "guides", "view"}:
        raise ValueError("invalid candidate format")
    if type(data["version"]) is not int or data["version"] != 2 or data["revision"] not in (revision(design), *compatible_revisions(design)):
        raise ValueError("candidate version or source revision mismatch")
    if not isinstance(data["name"], str) or not 1 <= len(data["name"]) <= 100:
        raise ValueError("invalid candidate name")
    cat = catalog(design)
    raw = data["parts"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 200:
        raise ValueError("expected 1..200 parts")
    parts, ids, pairs = [], set(), {}
    diameter = 0
    for item in raw:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("invalid part fields")
        ident, side, kind = item["id"], item["side"], item["kind"]
        if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in ids:
            raise ValueError("invalid or duplicate part ID")
        ids.add(ident)
        if side not in ("left", "right") or kind not in ("key", "thumb", "palm", "ball"):
            raise ValueError("invalid side or kind")
        for k in ("x", "y"):
            bounded(item[k], k, -1000, 1000)
        for k in ("width", "height"):
            bounded(item[k], k, 1, 200)
        bounded(item["angle"], "angle", -360, 360)
        for k in ("row", "column"):
            if item[k] is not None and (type(item[k]) is not int or not 0 <= item[k] <= 99):
                raise ValueError("invalid row or column")
        if not isinstance(item["group"], str) or len(item["group"]) > 64:
            raise ValueError("invalid group")
        pair = item["pair"]
        if pair is not None:
            if not isinstance(pair, str) or not ID.fullmatch(pair) or kind == "ball":
                raise ValueError("invalid mirror pair")
            pairs.setdefault(pair, []).append((side, kind))
        if kind in ("key", "thumb", "palm"):
            if kind == "palm" and item["cap"] != "1.5U":
                raise ValueError("PALM requires a standard 1.5U keycap")
            if not isinstance(item["cap"], str) or cat["keycaps"].get(item["cap"]) != [item["width"], item["height"]]:
                raise ValueError("keycap must use catalog dimensions")
        elif item["cap"] is not None:
            raise ValueError("unexpected keycap")
        if kind == "ball":
            d = number(item["diameter"], "ball diameter", True)
            if diameter or side != "right" or d not in cat["ball_diameters_mm"] or item["width"] != item["height"] or item["width"] < d or item["angle"] != 0:
                raise ValueError("invalid or multiple trackballs")
            diameter = d
        elif item["diameter"] is not None:
            raise ValueError("unexpected diameter")
        p = Part(**{k: item[k] for k in asdict(Part("", "", "", 0, 0, 1, 1))})
        p.check()
        parts.append(p)
    for pair in pairs.values():
        if len(pair) != 2 or pair[0][0] == pair[1][0] or pair[0][1] != pair[1][1]:
            raise ValueError("mirror pair must contain matching kinds on opposite sides")
    for side in ("left", "right"):
        if not any(p.side == side and p.kind in ("key", "thumb") for p in parts):
            raise ValueError(f"{side}: at least one MX key required")
    for a, b in combinations(parts, 2):
        if a.side == b.side and overlaps(a, b):
            raise ValueError(f"overlap: {a.id} / {b.id}")
    guides = data["guides"]
    if not isinstance(guides, list) or len(guides) > 100:
        raise ValueError("invalid guides")
    for g in guides:
        if not isinstance(g, dict) or set(g) != {"side", "kind", "name", "x", "y", "radius"} or g["side"] not in ("left", "right") or g["kind"] not in ("home", "reach") or not isinstance(g["name"], str) or len(g["name"]) > 80:
            raise ValueError("invalid guide")
        bounded(g["x"], "guide x", -1000, 1000)
        bounded(g["y"], "guide y", -1000, 1000)
        bounded(g["radius"], "guide radius", 0, 200)
    v = data["view"]
    if not isinstance(v, dict) or set(v) != {"px_per_mm", "zoom"}:
        raise ValueError("invalid view")
    bounded(v["px_per_mm"], "monitor calibration", 0.5, 30)
    bounded(v["zoom"], "zoom", 0.1, 5)
    return parts, diameter


def extract_candidate(data):
    """Accept the common shape wrapper or the legacy layout-only file."""
    if isinstance(data, dict) and data.get("version") == 1:
        if not isinstance(data.get("dimensions"), dict) or not isinstance(data.get("candidate"), dict):
            raise ValueError("invalid shape format")
        return data["candidate"]
    return data


def load_candidate(path, design):
    return validate_candidate(extract_candidate(json.loads(path.read_text(encoding="utf-8"))), design)


def electronics_placement(data):
    """Validate editable C4 placement; legacy shape files use the standard C4."""
    if "electronics" in data:
        raw = data["electronics"]
    else:
        raw = json.loads((ROOT / "trials/fan-C4.json").read_text(encoding="utf-8"))["electronics"]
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


def validate_shape(data, design):
    if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("dimensions"), dict) or not isinstance(data.get("candidate"), dict)):
        raise ValueError("use common keyboard-shape.json (shape v1)")
    parts, diameter = validate_candidate(data["candidate"], design)
    for name, (lo, hi) in SHAPE_BOUNDS.items():
        bounded(data["dimensions"].get(name), name, lo, hi)

    electronics_placement(data)
    return parts, diameter


def normalize_shape(data, design):
    validate_shape(data, design)
    return {"version": 1, "candidate": {**normalize_candidate(data["candidate"], design), "revision": revision(design)},
            "dimensions": {k: data["dimensions"][k] for k in SHAPE_BOUNDS},
            "electronics": electronics_placement(data)}


def default_shape(design):
    """The provisional trial is independent of the original YAML baseline."""
    data = json.loads((ROOT / "trials/fan-C4.json").read_text(encoding="utf-8"))
    validate_shape(data, design)
    return data


def default_candidate(design):
    # Alternate design directories retain their own initial geometry.
    if design.resolve() != (ROOT / "design").resolve():
        return initial(design)
    return default_shape(design)["candidate"]


def engine_bundle():
    path = Path(os.environ.get("KEYBOARD_3D_BUNDLE", ROOT / "generated/shape-engine.js"))
    if not path.is_file():
        raise SystemExit("3Dエンジンがありません。mise run env で開発コンテナを再構築してください。")
    return path


def editor(design, output, shape=None, outlines=None, meshes=None, engine=None):
    standard = default_shape(ROOT / "design")
    default = standard if shape is None else normalize_shape(shape, design)
    initial_layout = default_candidate(design) if shape is None else default["candidate"]
    trials = {}
    for name, filename in (("A", "ergonomic-A.json"), ("B", "orbit40-B.json")):
        trial = json.loads((ROOT / "trials" / filename).read_text(encoding="utf-8"))
        validate_candidate(trial, ROOT / "design")
        trials[name] = trial
    data = json.dumps({"initial": initial_layout, "catalog": catalog(design), "trials": trials,
                       "build_volume": read_yaml(design / "case.yaml")["printer_build_volume_mm"],
                       "default_dimensions": default["dimensions"], "standard_shape": standard,
                       "case_bay": read_yaml(design / "case.yaml")["c4_bay"],
                       "front_clearance": read_yaml(design / "case.yaml").get("c4_front_clearance_xy_mm", []),
                       "plate_thickness": read_yaml(design / "case.yaml")["prototype_plate"]["thickness_mm"],
                       "orbit": read_yaml(ROOT / "design/orbit40-test.yaml"),
                       "compatible_revisions": compatible_revisions(design),
                       "mirror_axis": 5 * read_yaml(design / "layout.yaml")["pitch_mm"][0],
                       "default_electronics": electronics_placement(default),
                       "electronics_spec": read_yaml(ROOT / "design/electronics.yaml")["c4_placement"],
                       "electronics_floor": read_yaml(ROOT / "design/orbit40-test.yaml")["sensor_case_floor_mm"],
                       "cad_outlines": outlines, "cad_meshes": meshes,
                       "switch_cutout": read_yaml(design / "case.yaml")["prototype_plate"]["switch_cutout_mm"]},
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
    p.add_argument("command", choices=("editor", "validate", "example"))
    p.add_argument("--design", type=Path, default=ROOT / "design")
    p.add_argument("--output", type=Path)
    p.add_argument("--input", type=Path)
    args = p.parse_args()
    if args.command == "editor":
        out = args.output or ROOT / "generated" / "calibration.html"
        editor(args.design, out, engine=engine_bundle())
        print(out)
    elif args.command == "example":
        out = args.output or args.input or ROOT / "generated/keyboard-shape.json"
        data = default_shape(ROOT / "design")
        data["candidate"] = default_candidate(args.design)
        validate_candidate(data["candidate"], args.design)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    else:
        path = args.input or ROOT / "generated/keyboard-shape.json"
        if args.input is None and not path.exists():
            path = ROOT / "generated/layout-candidate.json"
        parts, diameter = load_candidate(path, args.design)
        print(f"Trial: {len(parts)} parts, ball {diameter} mm")


if __name__ == "__main__":
    main()
