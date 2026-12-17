"""Generate the preliminary electrical matrix contract; not a PCB or firmware build."""
import argparse
import json
from pathlib import Path

from scripts.cad_output import design_hashes, shape_digest
from scripts.candidate import default_shape, normalize_shape, read_shape
from scripts.layout import ROOT, read_yaml

DIRECTIONS = ("UP", "DOWN", "LEFT", "RIGHT")


def inputs(shape):
    """Use canonical IDs for non-grid switches; positions come from the common JSON."""
    result = {"left": [], "right": []}
    thumb_cols = {"L_T0": 3, "L_T1": 4, "L_T2": 5, "R_T1": 4, "R_T0": 5}
    seen = set()
    for part in shape["candidate"]["parts"]:
        name, side, kind = (part[k] for k in ("id", "side", "kind"))
        if kind == "ball":
            continue
        if kind == "key":
            cells = [(name, part["row"]-1, part["column"], "mx")]
        elif kind == "palm":
            cells = [(name, 3, 0, "mx")]
        elif kind == "thumb":
            cells = [(name, 3, thumb_cols[name], "mx")]
        elif kind == "dpad" and side == "left":
            cells = [(name+"_"+d, 4, c, "rubber") for c, d in enumerate(DIRECTIONS)]
        else:
            raise ValueError(f"unsupported electrical input: {name}")
        for key, row, col, switch in cells:
            if key in seen:
                raise ValueError(f"duplicate input ID: {key}")
            seen.add(key)
            item = {"id": key, "row": row, "column": col, "switch": switch}
            if switch == "mx":
                item["placement"] = {k: part[k] for k in ("x", "y", "angle")}
            else:
                # The four electrode coordinates must come from the measured membrane.
                item["placement"] = None
            result[side].append(item)
    return result


def make_plan(shape, electrical, case):
    spec = electrical["matrix_candidate"]
    result = inputs(shape)
    rows, cols = spec["rows"], spec["columns"]
    available = set(spec["available_pins"])
    if len(rows) != 5 or len(cols) != 6 or len(available) != 18:
        raise ValueError("unexpected matrix or GPIO budget")
    plan = {"status": "preliminary-not-for-manufacture",
            "pcb_top_below_plate_mm": electrical["c4_placement"]["pcb_top_below_plate_mm"],
            "pcb_thickness_mm": electrical["c4_placement"]["pcb_thickness_mm"],
            "sides": {}}
    plan["pcb_top_z_mm"] = shape["dimensions"]["height"]-plan["pcb_top_below_plate_mm"]
    for side, entries in result.items():
        nrows = 5 if side == "left" else 4
        offset = 0 if side == "left" else len(cols)
        entries.sort(key=lambda x: (x["row"], x["column"]))
        if len(entries) != (26 if side == "left" else 21):
            raise ValueError(f"unexpected input count: {side}")
        cells = set()
        for item in entries:
            r, c = item["row"], item["column"]
            if type(r) is not int or type(c) is not int or not (0 <= r < nrows and 0 <= c < len(cols)) or (r, c) in cells:
                raise ValueError(f"invalid or duplicate matrix cell: {side} {r},{c}")
            cells.add((r, c))
            # LP M/L topology: ROW -> diode A (2) -> K (1) -> switch -> COL.
            # These are logical terminals, not assignments to an unverified footprint.
            junction = item["id"]+"_J"
            item["nets"] = {"diode_anode": f"ROW{r}", "diode_cathode": junction,
                            "switch_a": junction, "switch_b": f"COL{c}"}
        pins = rows[:nrows]+cols
        sensor = spec["right_sensor"] if side == "right" else {}
        pins += list(sensor.values())
        if any(len(p) != 3 or p[1] not in (0, 1) or not 0 <= p[2] < 32 for p in pins):
            raise ValueError(f"invalid GPIO: {side}")
        physical = {p[0] for p in pins}
        nrf = {tuple(p[1:]) for p in pins}
        if len(physical) != len(pins) or len(nrf) != len(pins) or not physical <= available:
            raise ValueError(f"GPIO conflict: {side}")
        plan["sides"][side] = {"rows": rows[:nrows], "columns": cols, "sensor": sensor,
                              "column_offset": offset, "unused_bmp_pins": sorted(available-physical),
                              "inputs": entries}
        controller = shape["electronics"]["controller"]
        t = case["mechanical_trial"]

        def x_coord(x):
            return case["mirror_axis_mm"]-x if side == "left" else x

        plan["sides"][side]["controller"] = {
            "x": x_coord(controller["x"]), "y": controller["y"],
            "angle": -controller["angle"] if side == "left" else controller["angle"]}
        plan["sides"][side]["power_switch_xy_mm"] = [
            x_coord(t["power_switch_x_mm"]), t["power_switch_body_y_mm"]+t["power_switch_body_mm"][1]/2]
        bx, by = t["battery_connector_xy_mm"]
        plan["sides"][side]["battery_connector"] = {
            "x": x_coord(bx), "y": by, "angle": 90 if side == "right" else -90}
        if side == "right":
            plan["sides"][side]["fpc_connector_xy_mm"] = case["mechanical_trial"]["fpc_connector_xy_mm"]
    plan["transform"] = matrix_transform(plan["sides"])
    return plan


def matrix_transform(sides):
    """Keep the right half in visual order while using its own local column numbers."""
    left = len(sides["left"]["columns"])
    positions = [{"id": item["id"], "row": item["row"], "column": item["column"]+data["column_offset"]}
                 for data in sides.values() for item in data["inputs"]]
    positions.sort(key=lambda p: (p["row"], p["column"] if p["column"] < left else 3*left-1-p["column"]))
    return {"rows": len(sides["left"]["rows"]), "columns": left+len(sides["right"]["columns"]),
            "map": positions}


def write_plan(plan, output):
    output.mkdir(parents=True, exist_ok=True)
    (output/"matrix.json").write_text(json.dumps(plan, indent=2)+"\n", encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--input", type=Path)
    p.add_argument("--output", type=Path, default=ROOT/"generated/pcb-plan")
    a = p.parse_args()
    raw = default_shape(a.design) if a.input is None else read_shape(a.input, a.design)
    shape = normalize_shape(raw, a.design)
    plan = make_plan(shape, read_yaml(a.design/"electronics.yaml"), read_yaml(a.design/"case.yaml"))
    plan["shape_sha256"] = shape_digest(shape)
    plan["design_sha256"] = design_hashes(a.design)
    write_plan(plan, a.output)
    print(a.output)


if __name__ == "__main__":
    main()
