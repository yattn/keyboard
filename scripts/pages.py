"""Stage the editors and the CAD assets from the same C4 generation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from scripts.cad_output import fresh_output

from scripts.candidate import editor, engine_bundle
from scripts.layout import ROOT


PARTS = {
    "upper": ("#ff9a35", "#32baff"),
    "bottom": ("#bc79f2", "#36e58f"),
    "cup": ("#eece86", "#eece86"),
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


def stage(integration, output):
    with fresh_output(output) as staged:
        _stage(integration, staged)


def _stage(integration, output):
    report_bytes = (integration/"integration-report.json").read_bytes()
    report = json.loads(report_bytes)
    hashes = report.get("asset_sha256", {})
    def asset(name):
        data = (integration/name).read_bytes()
        if not data or hashes.get(name) != sha256(data).hexdigest():
            raise ValueError(f"CAD bundle incomplete or mixed: {name}; regenerate C4")
        return data
    source = asset("keyboard-shape.json")
    shape = json.loads(source)
    models = output/"cad-models"
    models.mkdir(parents=True, exist_ok=True)
    outlines, meshes = {}, {}
    for index, side in enumerate(("left", "right")):
        outlines[side] = report[side]["outer_xy_mm"]
        meshes[side] = {}
        for key, colors in PARTS.items():
            if side == "left" and key in ("cup", "ref-ball", "ref-fpc-entry"):
                continue
            filename = f"c4-{side}-{key}.stl"
            data = asset(filename)
            (models/filename).write_bytes(data)
            url = f"cad-models/{filename}?v={hashes[filename][:12]}"
            color = colors[index]
            meshes[side][key] = {"url": url, "color": color}
    for suffix in ("upper-roof-down", "bottom"):
        name = f"c4-latch-coupon-{suffix}.stl"
        (models/name).write_bytes(asset(name))
    editor(ROOT/"design", output/"index.html", shape, outlines, meshes, engine_bundle())
    # Old public bookmarks lead to the same application, not a second editor.
    for filename, view in (("shape.html", "3d"), ("cad.html", "cad")):
        target = "./?view="+view
        (output/filename).write_text(
            '<!doctype html><html lang="ja"><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0;url={target}">'
            f'<title>統合エディター</title><a href="{target}">統合エディターを開く</a></html>\\n',
            encoding="utf-8")
    name = "c4-clearance-assembly.step"
    (models/name).write_bytes(asset(name))
    (models/"integration-report.json").write_bytes(report_bytes)
    (models/"keyboard-shape.json").write_bytes(source)
    (output/".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration", type=Path, default=ROOT/"generated/c4-integration")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/pages")
    args = parser.parse_args()
    stage(args.integration, args.output)
