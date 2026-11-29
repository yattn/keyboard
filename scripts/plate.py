"""Non-electrical fit-test parts. Coordinates: top-view x right, y toward user."""
import argparse
import json
from dataclasses import dataclass, replace
from itertools import combinations
from math import pi
from pathlib import Path

from build123d import Box, Cylinder, Pos, Rot, export_step, export_stl

from scripts.layout import ROOT, corners, load_parts, number, overlaps, read_yaml


@dataclass(frozen=True)
class Settings:
    thickness: float
    cutout: float
    coupons: tuple
    margin: float
    web: float
    marker_width: float
    marker_depth: float
    build_volume: tuple


def settings(design):
    case = read_yaml(design / "case.yaml")
    p = case["prototype_plate"]
    get = lambda name: number(p[name], name, True)
    s = Settings(
        get("thickness_mm"), get("switch_cutout_mm"),
        tuple(number(v, "coupon cutout", True) for v in p["coupon_cutouts_mm"]),
        get("edge_margin_mm"), get("min_web_mm"), get("marker_width_mm"),
        get("marker_depth_mm"),
        tuple(number(v, "build volume", True) for v in case["printer_build_volume_mm"]),
    )
    if len(s.build_volume) != 3 or not s.coupons or len(set(s.coupons)) != len(s.coupons):
        raise ValueError("invalid build volume or coupon list")
    if s.marker_depth >= s.thickness or s.margin < s.web:
        raise ValueError("marker depth or edge margin invalid")
    if len({f"{v:.2f}" for v in s.coupons}) != len(s.coupons):
        raise ValueError("coupon filenames would collide")
    return s


def check_solid(shape, expected, s):
    if len(shape.solids()) != 1 or not shape.is_valid or not shape.is_manifold:
        raise ValueError("expected one valid manifold solid")
    if abs(shape.volume - expected) > max(1e-5, expected * 1e-7):
        raise ValueError(f"unexpected volume: {shape.volume} != {expected}")
    size = shape.bounding_box().size
    if any(v > limit + 1e-6 for v, limit in zip((size.X, size.Y, size.Z), s.build_volume)):
        raise ValueError("part exceeds printer build volume")
    return shape


def coupon(size, s):
    width = size + 2 * max(4, s.margin)
    shape = Box(width, width, s.thickness) - Box(size, size, s.thickness + 2)
    return check_solid(shape, (width**2 - size**2) * s.thickness, s)


def rounded_box(w, d, h, r):
    if r == 0:
        return Box(w, d, h)
    pieces = []
    if w > 2*r:
        pieces.append(Box(w-2*r, d, h))
    if d > 2*r:
        pieces.append(Box(w, d-2*r, h))
    for x, y in sorted({(i*(w/2-r), j*(d/2-r)) for i in (-1, 1) for j in (-1, 1)}):
        pieces.append(Pos(x, y) * Cylinder(r, h))
    result = pieces[0]
    for piece in pieces[1:]:
        result += piece
    return result


def plate(parts, diameter, side, s, palm_radii=None):
    members = [p for p in parts if p.side == side]
    keys = [p for p in members if p.kind in ("key", "thumb")]
    if not keys:
        raise ValueError("no keys")
    # Check a conservative minimum ligament between rotated switch holes.
    expanded = []
    for p in keys:
        if s.cutout > min(p.width, p.height):
            raise ValueError(f"switch cutout exceeds key envelope: {p.id}")
        expanded.append(replace(p, width=s.cutout + s.web, height=s.cutout + s.web))
    for a, b in combinations(expanded, 2):
        if overlaps(a, b):
            raise ValueError(f"insufficient material between holes: {a.id} / {b.id}")

    vertices = [v for p in members for v in corners(p)]
    xmin = min(x for x, y in vertices) - s.margin
    xmax = max(x for x, y in vertices) + s.margin
    ymin = min(y for x, y in vertices) - s.margin
    ymax = max(y for x, y in vertices) + s.margin
    width, height = xmax-xmin, ymax-ymin
    # CAD Y is up, unlike SVG Y. Reverse y and rotation to preserve top-view handedness.
    def location(p, z=0):
        return Pos(p.x-(xmin+xmax)/2, (ymin+ymax)/2-p.y, z) * Rot(Z=-p.angle)

    shape = Box(width, height, s.thickness)
    expected = width * height * s.thickness
    for p in keys:
        shape -= location(p) * Box(s.cutout, s.cutout, s.thickness + 2)
        expected -= s.cutout**2 * s.thickness

    # Shallow outlines only: the ball and palm mechanisms are separate future prototypes.
    z = s.thickness/2 - s.marker_depth/2 + 0.5
    h = s.marker_depth + 1
    for p in members:
        if p.kind == "palm":
            w, d = p.width, p.height
            iw, ih = w-2*s.marker_width, d-2*s.marker_width
            if min(iw, ih) <= 0:
                raise ValueError("palm marker too small")
            radius = (palm_radii or {}).get(p.id, 0)
            inner_radius = max(0, radius-s.marker_width)
            ring = rounded_box(w, d, h, radius) - rounded_box(iw, ih, h+2, inner_radius)
            area = w*d-iw*ih-(4-pi)*(radius**2-inner_radius**2)
        elif p.kind == "ball":
            r, ir = diameter/2, diameter/2-s.marker_width
            if ir <= 0:
                raise ValueError("ball marker too small")
            ring = Cylinder(r, h) - Cylinder(ir, h+2)
            area = pi*(r*r-ir*ir)
        else:
            continue
        shape -= location(p, z) * ring
        expected -= area*s.marker_depth
    return check_solid(shape, expected, s)


def save(shape, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix, exporter in ((".stl", export_stl), (".step", export_step)):
        dest = path.with_suffix(suffix)
        # Exporters may return bool or None depending on version.
        # Check actual output rather than relying on the return convention.
        if dest.exists():
            dest.unlink()
        if exporter(shape, str(dest)) is False or not dest.is_file() or dest.stat().st_size == 0:
            raise RuntimeError(f"export failed: {dest}")
        print(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("coupon", "plate"))
    parser.add_argument("--design", type=Path, default=ROOT / "design")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    s = settings(args.design)
    if args.candidate and args.command != "plate":
        parser.error("--candidate requires plate")
    args.output = args.output or ROOT / "generated" / ("trial-cad" if args.candidate else "cad")
    if args.command == "coupon":
        for size in s.coupons:
            # Dots in a stem would be replaced by Path.with_suffix.
            label = f"{size:.2f}".replace(".", "p")
            save(coupon(size, s), args.output / f"mx-{label}mm")
    else:
        radii = {}
        if args.candidate:
            from scripts.candidate import extract_candidate, validate_candidate
            data = extract_candidate(json.loads(args.candidate.read_text(encoding="utf-8")))
            parts, diameter = validate_candidate(data, args.design)
            radii = {p["id"]: p["radius"] for p in data["parts"] if p["kind"] == "palm"}
        else:
            parts, diameter = load_parts(args.design)
        models = [(side, plate(parts, diameter, side, s, radii)) for side in ("left", "right")]
        for side, shape in models:
            save(shape, args.output / f"prototype-{side}")


if __name__ == "__main__":
    main()
