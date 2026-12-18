"""Inert AA blank for the integrated battery compartment. No contacts or power."""
import argparse
from pathlib import Path

from build123d import Cylinder, Pos

from scripts.cad_output import fresh_output
from scripts.layout import ROOT, number, read_yaml
from scripts.plate import check_solid, save, settings


def dummy(design):
    cell = read_yaml(design/"electronics.yaml")["c4_placement"]["battery_cell_mm"]
    length, diameter = (number(v, "battery_cell_mm", True) for v in cell)
    return check_solid(Pos(0, 0, length/2)*Cylinder(diameter/2, length), None, settings(design))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/aa-contact-trial")
    args = p.parse_args()
    with fresh_output(args.output) as output:
        save(dummy(args.design), output/"aa-contact-dummy")
