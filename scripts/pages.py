"""Stage the editors and the CAD assets from the same C4 generation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

from scripts.candidate import editor, engine_bundle
from scripts.layout import ROOT


PARTS = {
    "plate": ("プレート", "#ff9a35", "#32baff"),
    "bottom": ("底板", "#bc79f2", "#36e58f"),
    "ref-pcb": ("PCB包絡", "#00bd64", "#00bd64"),
    "ref-battery": ("単3ホルダー", "#f2ce00", "#f2ce00"),
    "ref-bmp": ("BMP Boost包絡", "#009dff", "#009dff"),
    "ref-sockets": ("MXソケット・ボス", "#d578ff", "#d578ff"),
    "ref-usb-access": ("USB挿入包絡", "#40dcff", "#40dcff"),
    "ref-hatch": ("電池蓋の包絡", "#ffb15a", "#ffb15a"),
    "ref-switches": ("MX本体包絡", "#bcbfca", "#bcbfca"),
    "ref-caps": ("キーキャップ包絡", "#f2f2f2", "#f2f2f2"),
    "ref-top-pins": ("未切断端子の包絡", "#ffb15a", "#ffb15a"),
    "ref-ball": ("40mm球", "#ff8b00", "#ff8b00"),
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
        for key, (_, *colors) in PARTS.items():
            if side == "left" and key == "ref-ball":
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
