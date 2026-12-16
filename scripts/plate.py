"""MX fit-test coupons and shared CAD helpers."""
import argparse
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from build123d import Box, Pos, export_step, export_stl

from scripts.layout import ROOT, number, read_yaml


@dataclass(frozen=True)
class Settings:
    thickness: float
    cutout: float
    coupons: tuple
    web: float
    build_volume: tuple


def settings(design):
    case = read_yaml(design / "case.yaml")
    p = case["prototype_plate"]
    get = lambda name: number(p[name], name, True)
    s = Settings(
        get("thickness_mm"), get("switch_cutout_mm"),
        tuple(number(v, "coupon cutout", True) for v in p["coupon_cutouts_mm"]),
        get("min_web_mm"),
        tuple(number(v, "build volume", True) for v in case["printer_build_volume_mm"]),
    )
    if len(s.build_volume) != 3 or not s.coupons or len(set(s.coupons)) != len(s.coupons):
        raise ValueError("invalid build volume or coupon list")
    if len({f"{v:.2f}" for v in s.coupons}) != len(s.coupons):
        raise ValueError("coupon filenames would collide")
    return s


def block(x0, x1, y0, y1, z0, z1):
    return Pos((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)*Box(x1-x0,y1-y0,z1-z0)


def volume_intersection(a, b):
    # A broad-phase bound only rejects disjoint shapes. The overlap volume
    # still uses the exact solid boolean; this bound does not size any part.
    aa, bb = a.bounding_box(optimal=False), b.bounding_box(optimal=False)
    if any(getattr(aa.max, k) <= getattr(bb.min, k) + 1e-7 or
           getattr(bb.max, k) <= getattr(aa.min, k) + 1e-7 for k in ('X', 'Y', 'Z')):
        return 0.0
    intersection = a & b
    if intersection is None:
        return 0.0
    return sum(v.volume for v in intersection) if isinstance(intersection,list) else intersection.volume


def empty(a, b, reason):
    if volume_intersection(a, b) > 1e-6:
        raise ValueError(reason)


def check_solid(shape, expected, s):
    if len(shape.solids()) != 1 or not shape.is_valid or not shape.is_manifold:
        raise ValueError("expected one valid manifold solid")
    if expected is not None and abs(shape.volume - expected) > max(1e-5, expected * 1e-7):
        raise ValueError(f"unexpected volume: {shape.volume} != {expected}")
    size = shape.bounding_box().size
    if any(v > limit + 1e-6 for v, limit in zip((size.X, size.Y, size.Z), s.build_volume)):
        raise ValueError("part exceeds printer build volume")
    return shape


def coupon(size, s):
    width = size + 2 * max(4, s.web)
    shape = Box(width, width, s.thickness) - Box(size, size, s.thickness + 2)
    return check_solid(shape, (width**2 - size**2) * s.thickness, s)


def save(shape, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    outputs = [(path.with_suffix(suffix), exporter) for suffix, exporter in
               ((".stl", export_stl), (".step", export_step))]
    if any(dest.exists() for dest, _ in outputs):
        raise ValueError(f"CAD output already exists: {path}; choose a fresh directory")
    with TemporaryDirectory(dir=path.parent) as tmp:
        for dest, exporter in outputs:
            staged = Path(tmp)/dest.name
            if exporter(shape, str(staged)) is False or not staged.is_file() or not staged.stat().st_size:
                raise RuntimeError(f"export failed: {dest}")
        for dest, _ in outputs:
            (Path(tmp)/dest.name).rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", type=Path, default=ROOT / "design")
    parser.add_argument("--output", type=Path, default=ROOT / "generated/cad")
    args = parser.parse_args()
    s = settings(args.design)
    for size in s.coupons:
        # Dots in a stem would be replaced by Path.with_suffix.
        label = f"{size:.2f}".replace(".", "p")
        save(coupon(size, s), args.output / f"mx-{label}mm")


if __name__ == "__main__":
    main()
