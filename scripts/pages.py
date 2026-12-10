"""Stage the editors and the CAD assets from the same C4 generation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

from scripts.candidate import editor, engine_bundle
from scripts.layout import ROOT


PARTS = {
    "plate": ("#ff9a35", "#32baff"),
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


def stage(integration, output):
    shape = json.loads((integration/"keyboard-shape.json").read_text(encoding="utf-8"))
    report = json.loads((integration/"integration-report.json").read_text(encoding="utf-8"))
    models = output/"cad-models"
    models.mkdir(parents=True, exist_ok=True)
    outlines, meshes = {}, {}
    for index, side in enumerate(("left", "right")):
        outlines[side] = report[side]["outer_xy_mm"]
        meshes[side] = {}
        for key, colors in PARTS.items():
            if side == "left" and key in ("ref-ball", "ref-fpc-entry"):
                continue
            filename = f"c4-{side}-{key}.stl"
            data = (integration/filename).read_bytes()
            if not data:
                raise ValueError(f"empty CAD file: {filename}")
            (models/filename).write_bytes(data)
            url = f"cad-models/{filename}?v={sha256(data).hexdigest()[:12]}"
            color = colors[index]
            meshes[side][key] = {"url": url, "color": color}
    editor(ROOT/"design", output/"index.html", shape, outlines, meshes, engine_bundle())
    # Old public bookmarks lead to the same application, not a second editor.
    for filename, view in (("shape.html", "3d"), ("cad.html", "cad")):
        target = "./?view="+view
        (output/filename).write_text(
            '<!doctype html><html lang="ja"><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0;url={target}">'
            f'<title>統合エディター</title><a href="{target}">統合エディターを開く</a></html>\\n',
            encoding="utf-8")
    for name in ("c4-clearance-assembly.step", "integration-report.json", "keyboard-shape.json"):
        copyfile(integration/name, models/name)
    (output/".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration", type=Path, default=ROOT/"generated/c4-integration")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/pages")
    args = parser.parse_args()
    stage(args.integration, args.output)
