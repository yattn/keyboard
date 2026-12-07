"""Stage the editors and the CAD assets from the same C4 generation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

from scripts.candidate import editor
from scripts.layout import ROOT
from scripts.shape_preview import engine_bundle, generate


PARTS = {
    "plate": ("プレート", "#ff9a35", "#32baff"),
    "bottom": ("底板", "#bc79f2", "#36e58f"),
    "ref-pcb": ("PCB包絡", "#00bd64", "#00bd64"),
    "ref-battery": ("単四ホルダー", "#f2ce00", "#f2ce00"),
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
    outlines, meshes, rows = {}, {}, []
    for index, (side, label) in enumerate((("left", "左"), ("right", "右"))):
        outlines[side] = report[side]["outer_xy_mm"]
        meshes[side] = {}
        for key, (name, *colors) in PARTS.items():
            if side == "left" and key == "ref-ball":
                continue
            reference = key.startswith("ref-")
            filename = f"c4-{side}-{key}.stl"
            data = (integration/filename).read_bytes()
            if not data:
                raise ValueError(f"empty CAD file: {filename}")
            (models/filename).write_bytes(data)
            url = f"cad-models/{filename}?v={sha256(data).hexdigest()[:12]}"
            color = colors[index]
            meshes[side][key] = {"url": url, "color": color}
            name = label+name+("（参考）" if reference else "")
            extra = " data-reference" if reference else ""
            checked = "" if reference else " checked"
            link = "参考 ↓" if reference else "STL ↓"
            rows.append(f'''        <li data-part="{side}"{extra} style="--part-color: {color}">
          <label><input type="checkbox"{checked} disabled><span class="dot" aria-hidden="true"></span>{name}</label>
          <a href="{url}" download aria-label="{name}のSTLを保存">{link}</a>
        </li>''')

    editor(ROOT/"design", output/"index.html", shape, outlines, meshes, engine_bundle())
    generate(output/"shape.html", shape, outlines, meshes)
    template = (ROOT/"scripts/cad.html").read_text(encoding="utf-8")
    (output/"cad.html").write_text(template.replace("__CAD_PARTS__", "\n".join(rows)), encoding="utf-8")
    for name in ("cad-viewer.js", "editor.css"):
        copyfile(ROOT/"scripts"/name, output/name)
    for name in ("c4-clearance-assembly.step", "integration-report.json", "keyboard-shape.json"):
        copyfile(integration/name, models/name)
    copyfile(engine_bundle(), output/"shape-engine.js")
    (output/".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integration", type=Path, default=ROOT/"generated/c4-integration")
    parser.add_argument("--output", type=Path, default=ROOT/"generated/pages")
    args = parser.parse_args()
    stage(args.integration, args.output)
