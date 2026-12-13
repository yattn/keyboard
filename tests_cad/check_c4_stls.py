"""Validate the STL files for printing, not the non-printable reference envelopes."""
from collections import defaultdict
import json
from math import isfinite
from pathlib import Path
from struct import iter_unpack, unpack_from
import sys


def check(path):
    data = path.read_bytes()
    if len(data) < 84 or (len(data)-84) != 50 * unpack_from("<I", data, 80)[0]:
        raise ValueError(f"{path.name}: invalid binary STL")
    edges = defaultdict(list)
    # One edge must have precisely two opposite-directed uses.
    for count, facet in enumerate(iter_unpack("<12fH", data[84:]), 1):
        a, b, c = (facet[i:i+3] for i in (3, 6, 9))
        u, v = ([k-j for j, k in zip(a, p)] for p in (b, c))
        if (not all(map(isfinite, a+b+c)) or
                not any(u[i]*v[(i+1)%3] != u[(i+1)%3]*v[i] for i in range(3))):
            raise ValueError(f"{path.name}: degenerate or nonfinite facet {count}")
        for p, q in ((a,b), (b,c), (c,a)):
            edges[tuple(sorted((p,q)))].append(count if p<q else -count)
    adjacency = defaultdict(set)
    for uses in edges.values():
        if len(uses)!=2 or uses[0]*uses[1]>=0:
            raise ValueError(f"{path.name}: boundary, nonmanifold, or inconsistent winding")
        a,b = map(abs,uses)
        adjacency[a].add(b)
        adjacency[b].add(a)
    if not adjacency:
        raise ValueError(f"{path.name}: empty mesh")
    seen = {1}
    pending = [1]
    while pending:
        new = adjacency[pending.pop()]-seen
        seen.update(new)
        pending.extend(new)
    if len(seen) != len(adjacency):
        raise ValueError(f"{path.name}: multiple disconnected bodies")
    print(f"{path.name}: {len(seen)} facets, one closed mesh")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    for side in ("left", "right"):
        for part in ("upper", "bottom", "lid", "fit-board"):
            check(root/f"c4-{side}-{part}.stl")
    if "dpad" in json.loads((root/"integration-report.json").read_text()):
        for part in ("cap", "face", "actuator"):
            check(root/f"c4-left-dpad-{part}.stl")
    for part in ("c4-latch-coupon-b2-upper-roof-down", "c4-latch-coupon-b2-bottom"):
        check(root/f"{part}.stl")
