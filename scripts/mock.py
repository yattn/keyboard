"""Print-ready open-bottom tactile mock. Not production CAD. All dimensions mm."""
import argparse
import json
import math
from itertools import combinations
from pathlib import Path

import numpy as np
import trimesh
from shapely import constrained_delaunay_triangles
from shapely.affinity import rotate, scale, translate
from shapely.geometry import box, MultiPoint, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from scripts.candidate import default_shape, validate_candidate
from scripts.layout import ROOT, read_yaml

WALL = 1.2
SHELL_WALL = {"standard": WALL, "fast": 0.9, "open": WALL}
OPEN_RIM = 3.0
OPEN_CLEARANCE = 1.0
OPEN_RADIUS = 4.0
N = 128
TILT = {"A": 0, "B": 5, "C": 10, "D": 15}
BOUNDS = {"height": (12, 50), "side": (1, 20), "front": (1, 25),
          "back": (1, 25), "key": (6, 20), "palm": (0, 15),
          "exposure": (4, 55), "gap": (5, 200)}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def rect(p, w, h):
    return translate(rotate(box(-w/2, -h/2, w/2, h/2), -p["angle"],
                            origin=(0, 0)), p["x"], -p["y"])


def circle(p, r, n=N):
    return Polygon([(p["x"] + r*math.cos(2*math.pi*i/n),
                     -p["y"] + r*math.sin(2*math.pi*i/n)) for i in range(n)])


def footprint(p):
    return circle(p, p["width"]/2, 64) if p["kind"] == "ball" else rect(p, p["width"], p["height"])


# Each planar face is triangulated with its hole boundaries intact.
# Print z=0 is the exterior deck; z=H is the open bottom rim.
class Builder:
    def __init__(self):
        self.vertices, self.faces, self.index = [], [], {}

    def v(self, x, y, z):
        k = tuple(round(float(v), 8) for v in (x, y, z))
        if k not in self.index:
            self.index[k] = len(self.vertices)
            self.vertices.append(k)
        return self.index[k]

    def face(self, coords):
        self.faces.append([self.v(*p) for p in coords])

    def plane(self, g, z, up):
        for tri in constrained_delaunay_triangles(g).geoms:
            q = list(orient(tri, 1 if up else -1).exterior.coords)[:-1]
            self.face([(x, y, z) for x, y in q])

    @staticmethod
    def ring(g):
        return list(orient(g, 1).exterior.coords)[:-1]

    def wall(self, lo, hi, z0, z1, inside=False):
        require(len(lo) == len(hi), "ring count mismatch")
        for i in range(len(lo)):
            j = (i+1) % len(lo)
            a, b, c, d = (*lo[i], z0), (*lo[j], z0), (*hi[j], z1), (*hi[i], z1)
            if inside:
                self.face([a, c, b])
                self.face([a, d, c])
            else:
                self.face([a, b, c])
                self.face([a, c, d])

    def mesh(self):
        return trimesh.Trimesh(self.vertices, self.faces, process=True)


def check(mesh, limits):
    require(mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0,
            "invalid closed mesh")
    require(len(mesh.split(only_watertight=False)) == 1, "expected one connected solid")
    require(np.all(mesh.extents <= np.asarray(limits) + .001), "part exceeds printer volume")


def origin(mesh):
    mesh.apply_translation(-mesh.bounds[0])
    return mesh


class Mock:
    def __init__(self, data, design=ROOT / "design", profile="standard"):
        require(profile in SHELL_WALL, "unknown print profile")
        self.profile = profile
        self.wall = SHELL_WALL[profile]
        require(data.get("version") == 1 and isinstance(data.get("candidate"), dict),
                "use common keyboard-shape.json (shape v1)")
        validate_candidate(data["candidate"], design)
        self.parts = data["candidate"]["parts"]
        self.d = d = data["dimensions"]
        for k, (lo, hi) in BOUNDS.items():
            n = d.get(k)
            require(type(n) in (int, float) and math.isfinite(n) and lo <= n <= hi,
                    f"invalid dimension: {k}")
        caps = data.get("palm_caps", {"left": "A", "right": "A"})
        require(isinstance(caps, dict) and set(caps) == {"left", "right"} and
                caps["left"] == caps["right"] and caps["left"] in TILT, "invalid PALM preset")
        self.tilt = TILT[caps["left"]]
        case = read_yaml(design / "case.yaml")
        self.limits = case["printer_build_volume_mm"]
        self.t = case["prototype_plate"]["thickness_mm"]
        self.cut = case["prototype_plate"]["switch_cutout_mm"]
        self.web = case["prototype_plate"]["min_web_mm"]
        self.axis = 5 * read_yaml(design / "layout.yaml")["pitch_mm"][0]
        self.h = d["height"]
        self.ball = next((p for p in self.parts if p["kind"] == "ball"), None)
        # The support is a static ring developed for the Orbit 40 mm ball.
        require(self.ball is not None and self.ball["diameter"] == 40, "mock requires a 40 mm right ball")
        r = self.ball["diameter"]/2
        self.open, self.seat = r+.75, r*.9
        self.ball_z = self.h + d["exposure"] - r
        self.seat_z = self.ball_z - math.sqrt(r*r-self.seat*self.seat)
        self.seat_depth = self.h - self.seat_z
        require(self.ball_z-r >= 0 and self.t < self.seat_depth < self.h, "ball seat does not fit case height/exposure")
        require(self.ball["width"]/2-self.open >= WALL, "ball collar too thin")
        slope = (self.open-self.seat)/self.seat_depth
        # Sphere cross-section radius is concave. Its tangent at the support lip
        # bounds all radii above the lip; the cone must be outside that tangent.
        require(slope >= (self.ball_z-self.seat_z)/self.seat and slope <= 1,
                "ball cone would intersect sphere or exceed 45 degree print slope")
        rad = min(4, d["side"], (d["front"]+d["back"])/2)
        centers = [(d["side"]-rad, d["back"]-rad), (-d["side"]+rad, d["back"]-rad),
                   (-d["side"]+rad, -d["front"]+rad), (d["side"]-rad, -d["front"]+rad)]
        offsets = [(x+rad*math.cos((q+i/5)*math.pi/2), y+rad*math.sin((q+i/5)*math.pi/2))
                   for q, (x, y) in enumerate(centers) for i in range(6)]
        base = unary_union([footprint(p) if p["side"] == "left" else self.mirror(footprint(p))
                            for p in self.parts]).convex_hull
        outer = MultiPoint([(x+u, y+v) for x, y in list(base.exterior.coords)[:-1]
                            for u, v in offsets]).convex_hull
        self.outlines = {"left": orient(outer, 1), "right": orient(self.mirror(outer), 1)}

    def mirror(self, g):
        return translate(scale(g, xfact=-1, yfact=1, origin=(0, 0)), self.axis, 0)

    def openings(self, side):
        """Only large unused deck regions; retain full key/PALM footprints and a rim."""
        if self.profile != "open":
            return []
        protected = unary_union([footprint(p).buffer(OPEN_CLEARANCE, quad_segs=4)
                                 for p in self.parts if p["side"] == side])
        free = self.outlines[side].buffer(-OPEN_RIM).difference(protected)
        # Morphological opening removes narrow channels; round corners for printing.
        eroded = free.buffer(-OPEN_RADIUS, quad_segs=4)
        if eroded.is_empty:
            return []
        regions = eroded.buffer(OPEN_RADIUS, quad_segs=4).intersection(free).buffer(-.10, quad_segs=4)
        polys = [regions] if regions.geom_type == "Polygon" else list(regions.geoms)
        cuts = [orient(g, 1) for g in polys if g.geom_type == "Polygon" and
                not g.interiors and g.area >= 50 and g.is_valid]
        for cut in cuts:
            require(cut.distance(protected) >= .001, "opening enters protected footprint")
            require(cut.distance(self.outlines[side].boundary) >= OPEN_RIM, "opening enters rim")
            for part in self.parts:
                if part["side"] == side:
                    require(cut.distance(footprint(part)) >= OPEN_CLEARANCE, "opening enters mount clearance")
        for a, b in combinations(cuts, 2):
            require(a.distance(b) >= self.web, "opening spacing too small")
        return cuts

    def shell(self, side):
        o = self.outlines[side]
        inner = orient(o.buffer(-self.wall, join_style=1), 1)
        require(not inner.is_empty and inner.geom_type == "Polygon", "invalid inner outline")
        keys = [p for p in self.parts if p["side"] == side and p["kind"] != "ball"]
        holes = [orient(rect(p, self.cut, self.cut), 1) for p in keys]
        for p, hole in zip(keys, holes):
            require(min(p["width"], p["height"]) >= self.cut, f"small part: {p['id']}")
            require(inner.contains(hole) and inner.contains(rect(p, 15.6, 15.6)),
                    f"wall clearance: {p['id']}")
        for a, b in combinations(holes, 2):
            require(a.distance(b) >= self.web, "insufficient switch hole spacing")
        openings = self.openings(side)
        holes += openings
        top, under = holes.copy(), holes.copy()
        if side == "right":
            mouth = circle(self.ball, self.open)
            collar = circle(self.ball, self.ball["width"]/2)
            lip = circle(self.ball, self.seat)
            require(inner.contains(collar), "ball collar outside inner case")
            for p, hole in zip(keys, holes):
                require(collar.distance(hole) >= self.web and collar.distance(rect(p, 15.6, 15.6)) > 0,
                        f"ball collar clearance: {p['id']}")
            top.append(mouth)
            under.append(collar)
        b = Builder()
        b.plane(o.difference(unary_union(top)), 0, False)
        b.plane(inner.difference(unary_union(under)), self.t, True)
        b.plane(o.difference(inner), self.h, True)
        b.wall(b.ring(o), b.ring(o), 0, self.h)
        b.wall(b.ring(inner), b.ring(inner), self.t, self.h, True)
        for hole in holes:
            b.wall(b.ring(hole), b.ring(hole), 0, self.t, True)
        if side == "right":
            b.wall(b.ring(collar), b.ring(collar), self.t, self.seat_depth)
            b.wall(b.ring(mouth), b.ring(lip), 0, self.seat_depth, True)
            b.plane(collar.difference(lip), self.seat_depth, True)
        mesh = b.mesh()
        # Flip over X after printing to restore the true assembly orientation.
        mesh.apply_transform(np.diag([1, -1, 1, 1]))
        return origin(mesh)

    def palm(self, part):
        w, h = part["width"], part["height"]
        height = self.d["palm"]
        slope = math.tan(math.radians(self.tilt))
        roof = 1.2
        require(min(w, h)-2*WALL >= self.cut and height-slope*h/2 > roof,
                f"PALM fixed cap cannot span its hole: {part['id']}")

        def ring(w, h, fn):
            return [[x, y, fn(y)] for x, y in [(-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)]]

        vertices = ring(w, h, lambda y: 0) + ring(w, h, lambda y: height+slope*y)
        vertices += ring(w-2*WALL, h-2*WALL, lambda y: 0)
        vertices += ring(w-2*WALL, h-2*WALL, lambda y: height+slope*y-roof)
        faces = []
        for a, b in [(0, 4), (12, 8), (8, 0)]:
            for i in range(4):
                j = (i+1) % 4
                faces.extend([[a+i, a+j, b+j], [a+i, b+j, b+i]])
        faces.extend([[4, 5, 6], [4, 6, 7], [12, 14, 13], [12, 15, 14]])
        mesh = trimesh.Trimesh(vertices, faces, process=True)
        # Face winding is explicit; no optional scipy-based repair is needed.
        mesh.apply_transform(trimesh.transformations.rotation_matrix(
            math.pi-math.radians(self.tilt), [1, 0, 0]))
        return origin(mesh)


def generate(data, out, profile="standard"):
    model = Mock(data, profile=profile)
    meshes = {f"shell-{side}": model.shell(side) for side in ("left", "right")}
    for part in model.parts:
        if part["kind"] == "palm":
            meshes[f"palm-{part['id']}"] = model.palm(part)
    for mesh in meshes.values():
        check(mesh, model.limits)
    # Validate everything before writing. Refuse a nonempty directory to avoid stale STLs.
    require(not out.exists() or not any(out.iterdir()), "output directory must be empty")
    out.mkdir(parents=True, exist_ok=True)
    stats = {}
    for name, mesh in meshes.items():
        path = out / (name + ".stl")
        mesh.export(path)
        loaded = trimesh.load_mesh(path)
        check(loaded, model.limits)
        require(np.allclose(mesh.extents, loaded.extents, atol=.001), "STL extent mismatch")
        stats[name] = {"size_mm": mesh.extents.round(3).tolist(),
                       "volume_mm3": round(float(mesh.volume), 3),
                       "estimated_g_at_1_30": round(float(mesh.volume)*.0013, 2)}
    (out/"keyboard-shape.json").write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
    (out/"report.json").write_text(json.dumps({
        "parts": stats, "ball_mouth_mm": 2*model.open, "ball_lip_mm": 2*model.seat,
        "ball_bottom_mm": model.ball_z-20, "ball_top_mm": model.ball_z+20,
        "ball_seat_depth_mm": model.seat_depth, "palm_tilt_deg": model.tilt,
        "mx_cutout_mm": model.cut, "deck_mm": model.t, "wall_mm": model.wall,
        "profile": model.profile, "palm_wall_mm": WALL,
        "deck_openings": {side: {"count": len(model.openings(side)),
                                  "area_mm2": round(sum(g.area for g in model.openings(side)), 3)}
                          for side in ("left", "right")},
        "total_volume_mm3": round(sum(mesh.volume for mesh in meshes.values()), 3),
        "total_estimated_g_at_1_30": round(sum(mesh.volume for mesh in meshes.values())*.0013, 2),
    }, indent=2)+"\n", encoding="utf-8")
    (out/"README.txt").write_text((ROOT/"docs/print-mock.md").read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps(stats, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--profile", choices=SHELL_WALL, default="standard")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8")) if args.input else default_shape(ROOT/"design")
    out = args.output or ROOT / "generated" / ("print-mock" if args.profile == "standard" else "print-mock-" + args.profile)
    generate(data, out, args.profile)


if __name__ == "__main__":
    main()
