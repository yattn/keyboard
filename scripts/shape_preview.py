"""Generate the offline 3D shape editor."""
import argparse
import json
import os
from pathlib import Path

from scripts.candidate import default_shape, catalog, compatible_revisions, electronics_placement, validate_candidate
from scripts.layout import ROOT, read_yaml


def engine_bundle():
    path = Path(os.environ.get("KEYBOARD_3D_BUNDLE", ROOT / "generated/shape-engine.js"))
    if not path.is_file():
        raise SystemExit("3Dエンジンがありません。mise run env で開発コンテナを再構築してください。")
    return path


def generate(output, shape=None, outlines=None, meshes=None):
    design = ROOT / "design"
    trials = {}
    for name, filename in (("B", "orbit40-B.json"), ("A", "ergonomic-A.json")):
        data = json.loads((ROOT / "trials" / filename).read_text(encoding="utf-8"))
        validate_candidate(data, design)
        trials[name] = data
    default = default_shape(design) if shape is None else shape
    trials["C"] = default["candidate"]
    case = read_yaml(design / "case.yaml")
    boot = dict(initial=default["candidate"], default_dimensions=default["dimensions"], default_palm_caps=default["palm_caps"], catalog=catalog(design),
                compatible=compatible_revisions(design), trials=trials,
                mirror_axis=5 * read_yaml(design / "layout.yaml")["pitch_mm"][0],
                build_volume=case["printer_build_volume_mm"],
                switch_cutout=case["prototype_plate"]["switch_cutout_mm"],
                default_electronics=electronics_placement(default),
                cad_outlines=outlines, cad_meshes=meshes)
    scripts = ROOT / "scripts"
    html = (scripts/"shape.html").read_text(encoding="utf-8")
    html = html.replace("__SHAPE_BOOT__", json.dumps(boot, ensure_ascii=True).replace("<", "\\u003c"))
    for marker, path in (("__EDITOR_CSS__", scripts / "editor.css"),
                         ("__MODEL_JS__", scripts / "designer-model.js"),
                         ("__SHAPE_JS__", scripts / "shape-model.js"),
                         ("__STATE_JS__", scripts / "shape-state.js"),
                         ("__ENGINE_JS__", engine_bundle()),
                         ("__SCENE_JS__", scripts / "shape-scene.js"),
                         ("__VIEW_JS__", scripts / "shape-ui.js")):
        html = html.replace(marker, path.read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT/"generated/shape.html")
    generate(p.parse_args().output)
