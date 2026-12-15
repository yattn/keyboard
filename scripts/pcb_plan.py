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
            "sides": {}, "transform": {"rows": len(rows), "columns": 2*len(cols), "map": []}}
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
        if side == "right":
            plan["sides"][side]["fpc_connector_xy_mm"] = case["mechanical_trial"]["fpc_connector_xy_mm"]
        for item in entries:
            plan["transform"]["map"].append({"id": item["id"], "row": item["row"],
                                             "column": item["column"]+offset})
    # Logical layout order follows visual columns (the right half is mirrored).
    plan["transform"]["map"].sort(key=lambda p: (p["row"], p["column"] if p["column"] < len(cols)
                                                else 3*len(cols)-1-p["column"]))
    return plan


def write_plan(plan, output):
    """DTS fragments are not a complete shield; no keymap or power policy is assumed."""
    output.mkdir(parents=True, exist_ok=True)
    (output/"matrix.json").write_text(json.dumps(plan, indent=2)+"\n", encoding="utf-8")
    for name, text in matrix_fragments(plan).items():
        (output/name).write_text(text, encoding="utf-8")


def matrix_fragments(plan):
    """Render both GPIO overlays and the transform from one matrix snapshot."""
    transform = plan["transform"]
    mapping = " ".join(f'RC({p["row"]},{p["column"]})' for p in transform["map"])
    header = "// Preliminary matrix only; not a verified firmware build.\n"
    common = header + f"""#include <zephyr/dt-bindings/gpio/gpio.h>
#include <dt-bindings/zmk/matrix_transform.h>
/ {{
    c4_transform: c4_matrix_transform {{
        compatible = "zmk,matrix-transform";
        rows = <{transform["rows"]}>;
        columns = <{transform["columns"]}>;
        map = <{mapping}>;
    }};
    c4_kscan: c4_kscan {{
        compatible = "zmk,kscan-gpio-matrix";
        diode-direction = "row2col";
        wakeup-source;
    }};
}};
"""
    fragments = {"matrix.dtsi": common}
    for side, data in plan["sides"].items():
        def gpios(pins, flags):
            return ",\n        ".join(f"<&gpio{port} {pin} ({flags})>" for _, port, pin in pins)
        overlay = header + f"""#include "matrix.dtsi"
&c4_kscan {{
    row-gpios = {gpios(data["rows"], "GPIO_ACTIVE_HIGH")};
    col-gpios = {gpios(data["columns"], "GPIO_ACTIVE_HIGH | GPIO_PULL_DOWN")};
}};
&c4_transform {{
    col-offset = <{data["column_offset"]}>;
}};
"""
        fragments[f"{side}.overlay"] = overlay
    return fragments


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
