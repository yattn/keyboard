"""Phase 0: provisional top-view geometry, not manufacturing CAD."""
import argparse
from dataclasses import dataclass, replace
from html import escape
from itertools import combinations
from math import cos, isfinite, radians, sin
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(f"duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def read_yaml(path):
    with path.open(encoding="utf-8") as stream:
        data = yaml.load(stream, Loader=UniqueLoader)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected mapping")
    return data


def number(value, name, positive=False):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{name}: expected finite number")
    if positive and value <= 0:
        raise ValueError(f"{name}: expected positive number")
    return float(value)


@dataclass(frozen=True)
class Part:
    id: str
    side: str
    kind: str
    x: float
    y: float
    width: float
    height: float
    angle: float = 0.0

    def check(self):
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("part ID must be nonempty text")
        for field in ("x", "y", "width", "height", "angle"):
            number(getattr(self, field), f"{self.id}.{field}", field in ("width", "height"))


def load_parts(design):
    layout = read_yaml(design / "layout.yaml")
    ball = read_yaml(design / "trackball.yaml")
    palm = read_yaml(design / "palm.yaml")
    rows, cols = layout["rows"], layout["columns"]
    if type(rows) is not int or type(cols) is not int or (rows, cols) != (4, 6):
        raise ValueError("expected 4 rows and 6 columns per side")
    px, py = [number(v, "pitch", True) for v in layout["pitch_mm"]]
    w, h = [number(v, "keycap", True) for v in layout["keycap_mm"]]
    offsets = [number(v, "column offset") for v in layout["column_offsets_mm"]]
    if len(offsets) != cols:
        raise ValueError("expected six column offsets")
    parts = []
    for side, prefix in (("left", "L"), ("right", "R")):
        for col in range(cols):
            for row in range(rows):
                x = (col if side == "left" else cols - 1 - col) * px
                parts.append(Part(f"{prefix}_C{col}_R{row}", side, "key",
                                  x, row * py + offsets[col], w, h))
        for item in layout[side]["thumb"]:
            parts.append(Part(item["id"], side, "thumb", item["x"], item["y"],
                              item.get("width", w), item.get("height", h),
                              item.get("angle", 0)))
        item = palm[side]
        parts.append(Part(item["id"], side, "palm", item["x"], item["y"],
                          item["width"], item["height"], item.get("angle", 0)))
    overrides = layout.get("overrides", {})
    key_ids = {p.id for p in parts if p.kind in ("key", "thumb")}
    if not isinstance(overrides, dict) or set(overrides) - key_ids:
        raise ValueError("unknown key override")
    for i, p in enumerate(parts):
        values = overrides.get(p.id, {})
        if not isinstance(values, dict) or set(values) - {"x", "y", "width", "height", "angle"}:
            raise ValueError(f"invalid override: {p.id}")
        parts[i] = replace(p, **values)
    diameter = number(ball["diameter_mm"], "ball diameter", True)
    holder = number(ball["holder_diameter_mm"], "holder diameter", True)
    if ball["side"] != "right" or diameter != 19 or holder < diameter:
        raise ValueError("expected right 19mm ball and holder at least 19mm")
    parts.append(Part(ball["id"], ball["side"], "ball", ball["x"], ball["y"],
                      holder, holder))
    validate(parts)
    return parts, diameter


def corners(p):
    a = radians(p.angle)
    c, s = cos(a), sin(a)
    return [(p.x + x*c - y*s, p.y + x*s + y*c)
            for x, y in ((-p.width/2, -p.height/2), (p.width/2, -p.height/2),
                         (p.width/2, p.height/2), (-p.width/2, p.height/2))]


def overlaps(a, b):
    """Top-view envelope overlap; touching edges are allowed."""
    if a.kind == "ball" or b.kind == "ball":
        if b.kind == "ball":
            a, b = b, a
        angle = radians(-b.angle)
        dx, dy = a.x-b.x, a.y-b.y
        x = dx*cos(angle) - dy*sin(angle)
        y = dx*sin(angle) + dy*cos(angle)
        ex = max(abs(x)-b.width/2, 0)
        ey = max(abs(y)-b.height/2, 0)
        return ex*ex + ey*ey < (a.width/2)**2 - 1e-8
    ac, bc = corners(a), corners(b)
    for p in (a, b):
        angle = radians(p.angle)
        for ux, uy in ((cos(angle), sin(angle)), (-sin(angle), cos(angle))):
            ap = [x*ux+y*uy for x, y in ac]
            bp = [x*ux+y*uy for x, y in bc]
            if min(max(ap), max(bp)) - max(min(ap), min(bp)) <= 1e-8:
                return False
    return True


def validate(parts):
    for p in parts:
        p.check()
    if len({p.id for p in parts}) != len(parts):
        raise ValueError("duplicate part ID")
    for side, thumbs in (("left", 3), ("right", 2)):
        counts = {kind: sum(p.side == side and p.kind == kind for p in parts)
                  for kind in ("key", "thumb", "palm", "ball")}
        if counts != {"key": 24, "thumb": thumbs, "palm": 1,
                      "ball": int(side == "right")}:
            raise ValueError(f"unexpected {side} part counts: {counts}")
    right = sorted((p for p in parts if p.side == "right" and p.kind in ("thumb", "ball")),
                   key=lambda p: p.x)
    if [p.kind for p in right] != ["thumb", "thumb", "ball"]:
        raise ValueError("right thumb order must be key, key, ball in top view")
    for a, b in combinations(parts, 2):
        if a.side == b.side and overlaps(a, b):
            raise ValueError(f"overlap: {a.id} / {b.id}")


def render_svg(parts, diameter):
    colors = {"key": "#777", "thumb": "#B050FF", "palm": "#00F050", "ball": "#FF9A00"}
    groups = []
    cursor = 10
    max_height = 0
    for side in ("left", "right"):
        members = [p for p in parts if p.side == side]
        vertices = [v for p in members for v in corners(p)]
        xmin, ymin = min(x for x, y in vertices), min(y for x, y in vertices)
        xmax, ymax = max(x for x, y in vertices), max(y for x, y in vertices)
        width, height = xmax-xmin, ymax-ymin
        max_height = max(max_height, height)
        lines = [f'<g transform="translate({cursor-xmin:.4f} {25-ymin:.4f})">',
                 f'<text x="{(xmin+xmax)/2:.4f}" y="{ymin-5:.4f}" fill="#ddd" text-anchor="middle" font-size="4">{side.upper()}</text>']
        for p in members:
            color = colors[p.kind]
            ident = escape(p.id, quote=True)
            lines.append(f'<g id="{ident}" data-kind="{p.kind}" data-side="{p.side}" transform="translate({p.x:.4f} {p.y:.4f}) rotate({p.angle:.4f})"><title>{ident}</title>')
            if p.kind == "ball":
                lines.append(f'<circle r="{p.width/2:.4f}" fill="none" stroke="{color}" stroke-dasharray="1 1"/>')
                lines.append(f'<circle r="{diameter/2:.4f}" fill="{color}"/>')
            else:
                lines.append(f'<rect x="{-p.width/2:.4f}" y="{-p.height/2:.4f}" width="{p.width:.4f}" height="{p.height:.4f}" rx="1.5" fill="#202020" stroke="{color}" stroke-width=".5"/>')
                lines.append(f'<text y="1" text-anchor="middle" fill="#ddd" font-size="2.6">{ident}</text>')
            lines.append("</g>")
        lines.append("</g>")
        groups.extend(lines)
        cursor += width + 20
    height = max_height + 35
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cursor:.4f} {height:.4f}" role="img" aria-label="Keyboard top view">'
            f'<rect width="100%" height="100%" fill="#080808"/>'
            + "".join(groups) + "</svg>\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("validate", "preview"))
    parser.add_argument("--design", type=Path, default=ROOT / "design")
    parser.add_argument("--output", type=Path, default=ROOT / "generated")
    args = parser.parse_args()
    try:
        parts, diameter = load_parts(args.design)
        if args.command == "preview":
            svg = render_svg(parts, diameter)
            args.output.mkdir(parents=True, exist_ok=True)
            (args.output / "layout.svg").write_text(svg, encoding="utf-8")
            html = ('<!doctype html><html lang="ja"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>Keyboard layout</title><style>body{background:#080808;color:#ddd;'
                    'font-family:sans-serif;max-width:1100px;margin:2rem auto;padding:1rem}'
                    'svg{width:100%;height:auto}</style><h1>Keyboard layout</h1>'
                    '<p>上面視・暫定寸法。製造用図面ではありません。紫：親指キー、'
                    '橙：ボール（破線はホルダー仮外形）、緑：パームスイッチ。</p>'
                    + svg + '</html>\n')
            (args.output / "layout.html").write_text(html, encoding="utf-8")
        print("OK: 48 main + 5 thumb + 2 palm + 1 ball")
    except (ValueError, KeyError, TypeError, OSError, yaml.YAMLError) as exc:
        print(f"invalid design: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
