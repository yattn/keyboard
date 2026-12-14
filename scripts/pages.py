"""Stage the editors and the CAD assets from the same C4 generation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from scripts.cad_output import design_hashes, fresh_output

from scripts.candidate import editor, engine_bundle
from scripts.layout import ROOT


PARTS = {
    "upper": ("#ff9a35", "#32baff"),
    "bottom": ("#bc79f2", "#36e58f"),
    "lid": ("#ffb15a", "#ffb15a"),
    "fit-board": ("#aaaaaa", "#aaaaaa"),
    "ref-pcb": ("#00bd64", "#00bd64"),
    "ref-battery": ("#f2ce00", "#f2ce00"),
    "ref-bmp": ("#009dff", "#009dff"),
    "ref-sockets": ("#d578ff", "#d578ff"),
    "ref-usb-access": ("#40dcff", "#40dcff"),
    "ref-hatch": ("#ffb15a", "#ffb15a"),
    "ref-switches": ("#bcbfca", "#bcbfca"),
    "ref-caps": ("#f2f2f2", "#f2f2f2"),
    "ref-top-pins": ("#ffb15a", "#ffb15a"),
    "ref-ball": ("#ff8b00", "#ff8b00"),
    "ref-power-switch": ("#ff6060", "#ff6060"),
    "ref-fpc-entry": ("#00ed8a", "#00ed8a"),
}


def pcb_view(directory, cad_digest):
    if directory is None:
        return None
    report = json.loads((directory/"report.json").read_bytes())
    view = (directory/"pcb-view.json").read_bytes()
    if (report.get("cad_report_sha256") != cad_digest or
            report.get("pcb_view_sha256") != sha256(view).hexdigest()):
        raise ValueError("PCB and CAD must come from the same generation")
    for side in ("left", "right"):
        native = (directory/f"matrix-{side}.kicad_pcb").read_bytes()
        if report["sides"][side]["board_sha256"] != sha256(native).hexdigest():
            raise ValueError(f"PCB preview and {side} board differ")
    return json.loads(view)


def stage(integration, output, pcb=None):
    with fresh_output(output) as staged:
        _stage(integration, staged, pcb)


def _stage(integration, output, pcb):
    report_bytes = (integration/"integration-report.json").read_bytes()
    report = json.loads(report_bytes)
    hashes = report.get("asset_sha256", {})
    if report.get("design_sha256") != design_hashes(ROOT/"design"):
        raise ValueError("CAD design inputs changed; regenerate C4")
    # A stale tab must receive its own files or 404, never files from a newer export.
    cad_digest = sha256(report_bytes).hexdigest()
    board = pcb_view(pcb, cad_digest)
    models = output/"cad-models"/cad_digest
    models.mkdir(parents=True, exist_ok=True)

    def publish(name):
        manifest = name == "integration-report.json"
        data = report_bytes if manifest else (integration/name).read_bytes()
        digest = sha256(data).hexdigest()
        if not data or (not manifest and hashes.get(name) != digest):
            raise ValueError(f"CAD bundle incomplete or mixed: {name}; regenerate C4")
        (models/name).write_bytes(data)
        return (models/name).relative_to(output).as_posix()

    design = publish("keyboard-shape.json")
    shape = json.loads((models/"keyboard-shape.json").read_bytes())
    outlines, meshes = {}, {}
    for index, side in enumerate(("left", "right")):
        outlines[side] = report[side]["outer_xy_mm"]
        meshes[side] = {}
        for key, colors in PARTS.items():
            if side == "left" and key in ("ref-ball", "ref-fpc-entry"):
                continue
            filename = f"c4-{side}-{key}.stl"
            meshes[side][key] = {"url": publish(filename), "color": colors[index]}
    for key, color in (("dpad-cap", "#ff9a00"), ("dpad-face", "#ffbc55"), ("ref-membrane", "#60bd90")):
        filename = f"c4-left-{key}.stl"
        meshes["left"][key] = {"url": publish(filename), "color": color}
    downloads = {
        "B2 嵌合試験片 上面 STL": publish("c4-latch-coupon-b2-upper-roof-down.stl"),
        "B2 嵌合試験片 底板 STL": publish("c4-latch-coupon-b2-bottom.stl"),
        "登録組立STEP": publish("c4-clearance-assembly.step"),
        "登録設計JSON": design,
        "登録検証結果": publish("integration-report.json"),
    }
    editor(ROOT/"design", output/"index.html", shape, outlines, meshes, engine_bundle(), downloads, board)
    # Old public bookmarks lead to the same application, not a second editor.
    for filename, view in (("shape.html", "3d"), ("cad.html", "cad")):
        target = "./?view="+view
        (output/filename).write_text(
            '<!doctype html><html lang="ja"><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0;url={target}">'
            f'<title>統合エディター</title><a href="{target}">統合エディターを開く</a></html>\\n',
            encoding="utf-8")
    (output/".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration", type=Path, default=ROOT/"generated/c4-dpad")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/pages")
    parser.add_argument("--pcb", type=Path, help="PCB draft generated from this integration")
    args = parser.parse_args()
    stage(args.integration, args.output, args.pcb)
