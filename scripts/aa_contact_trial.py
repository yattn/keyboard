"""Inert AA blank and a matching pair of hatch test pieces."""
import argparse
from pathlib import Path

from build123d import Cylinder, Pos

from scripts.aa_hatch import models
from scripts.cad_output import fresh_output
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, save, settings


def dummy(design):
    e = read_yaml(design/"electronics.yaml")["c4_placement"]
    length, diameter = (number(v, "battery_cell_mm", True) for v in e["battery_cell_mm"])
    height, width = (number(v, "battery_button_mm", True) for v in e["battery_button_mm"])
    if height >= length or width >= diameter:
        raise ValueError("invalid AA dummy button")
    body = length-height
    barrel = Pos(Z=body/2)*Cylinder(diameter/2, body)
    button = Pos(Z=body+height/2)*Cylinder(width/2, height)
    return check_solid(barrel+button, None, settings(design))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/aa-contact-trial")
    args = p.parse_args()
    with fresh_output(args.output) as output:
        save(dummy(args.design), output/"aa-contact-dummy")
        parts, _ = models(args.design)
        for name in ("lid", "frame"):
            save(parts[name], output/f"aa-hatch-{name}")
