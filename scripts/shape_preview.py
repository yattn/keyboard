"""Generate a standalone, offline 3D envelope viewer."""
import argparse
import json
from pathlib import Path

from scripts.candidate import initial, catalog, compatible_revisions, validate_candidate
from scripts.layout import ROOT, read_yaml


def generate(output):
    design = ROOT / "design"
    trials = {}
    for name, filename in (("B", "orbit40-B.json"), ("A", "ergonomic-A.json")):
        data = json.loads((ROOT / "trials" / filename).read_text(encoding="utf-8"))
        validate_candidate(data, design)
        trials[name] = data
    boot = dict(initial=initial(design), catalog=catalog(design),
                compatible=compatible_revisions(design), trials=trials,
                axis=5*read_yaml(design/"layout.yaml")["pitch_mm"][0])
    scripts = ROOT / "scripts"
    html = (scripts/"shape.html").read_text(encoding="utf-8")
    html = html.replace("__SHAPE_BOOT__", json.dumps(boot, ensure_ascii=True).replace("<", "\\u003c"))
    for marker, filename in (("__MODEL_JS__", "designer-model.js"),
                             ("__SHAPE_JS__", "shape-model.js"),
                             ("__VIEW_JS__", "shape-ui.js")):
        html = html.replace(marker, (scripts/filename).read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT/"generated/shape.html")
    generate(p.parse_args().output)
