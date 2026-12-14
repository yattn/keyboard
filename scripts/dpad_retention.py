"""Unpowered D-pad coupon with a removable, flat-printed crossbeam."""
import argparse
import json
from pathlib import Path

from build123d import Box, Face, Location, Pos, Rot, Wire, extrude

from scripts import dpad_common
from scripts.cad_output import fresh_output
from scripts.enclosure import cylinder
from scripts.layout import ROOT, read_yaml
from scripts.plate import check_solid, empty, save, settings, volume_intersection


# The two hooks point towards the slot nearest the centre. This diagonal
# keeps both shoes away from the provisional top-side tracks of the left PCB.
DIAGONAL = Rot(Z=315)


def box(x0, x1, y0, y1, z0, z1):
    return Pos((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)*Box(x1-x0, y1-y0, z1-z0)


def geometry(design):
    d = read_yaml(design/"dpad-test.yaml")
    deck = read_yaml(design/"electronics.yaml")["c4_placement"]["pcb_top_below_plate_mm"]
    s = settings(design)
    parts, feet, tip, pivot = dpad_common.geometry(d, s, deck, d["common_foot_extension_mm"])
    # Only the coupon's corner posts are narrowed to clear the outer slot.
    # Do not move the four rubber guides on the original flat base.
    upper = dpad_common.frame({**d, "post_width_mm": 3.6}, deck, s.thickness,
                              d["common_bearing_diameter_mm"]/2)
    for x, y in feet:
        upper -= Pos(x, y)*cylinder(d["common_foot_opening_mm"]/2, 0, deck+1)
    upper -= cylinder(d["gauge_diameter_mm"]/2+d["guide_clearance_mm"]/2,
                      0, d["trial_membrane_height_mm"])

    # Flat-stock profile in the XZ plane. Lower the exposed ends so the
    # stationary beam stays recessed when the moving outer rim tilts down.
    inside, leg = 22.6, 2.0
    outer, rim = inside+leg, d["cap_diameter_mm"]/2
    half, height = d["bridge_width_mm"]/2, d["bridge_height_mm"]
    low, ramp = pivot+2.15, 2.3
    edge = [(-outer, low-ramp), (-rim, low-ramp), (-7, low),
            (7, low), (rim, low-ramp), (outer, low-ramp)]
    # A low, broad centre land catches the disk before the four toes can
    # leave their guides on inversion. Its shallow flanks clear 7° rocking.
    seat = pivot+1.8
    contact = [(-inside, low-ramp), *edge[1:3], (-.8, seat), (.8, seat),
               *edge[3:5], (inside, low-ramp)]
    gap, slide = d["bridge_slot_clearance_mm"], d["bridge_slide_mm"]
    roof = deck-s.thickness

    def hook(x):
        # The toe bears on the roof. With the base in place it cannot
        # drop far enough to pass the stop on a reverse slide.
        end = x+leg
        return [(x, .15), (end+2.7, .15), (end+2.7, roof-.15),
                (end+1.6, roof-.15), (end+1.6, 2.35), (end, 2.35)]

    # Extrude one continuous outline on the bed; install by location only.
    profile = (contact + hook(inside) + [(x, z+height) for x, z in reversed(edge)]
               + hook(-outer))
    section = Face(Wire.make_polygon([(x, -z, 0) for x, z in profile], close=True))
    stock = extrude(section, amount=2*half, dir=(0, 0, 1))
    beam = Pos(0, -half, 0)*Rot(X=-90)*stock
    for x in (-outer, inside):
        upper -= DIAGONAL*box(x-slide-gap, x+leg+gap, -half-gap, half+gap, -1, deck+1)
        upper += DIAGONAL*box(x+leg+gap, x+leg+1.3, -half-.6, half+.6, roof-.6, roof+.05)

    # Only the central saddle crosses the open channel. Its 4.72 mm bridge
    # joins the two first-layer areas; no projection below the bearing.
    trough = box(-22, 22, -4, 4, pivot+s.web, deck+11)
    for sign in (-1, 1):
        trough += Pos(sign*12.6, 0, pivot+1.1)*Box(18.8, 8, 5)
    w = d["bridge_channel_width_mm"]/2
    widths = [(-22, -2.85), (-7, -w), (7, -w), (22, -2.85),
              (22, 2.85), (7, w), (-7, w), (-22, 2.85)]
    trough &= extrude(Face(Wire.make_polygon([(x, y, 0) for x, y in widths], close=True)),
                      amount=22, dir=(0, 0, 1))
    parts["cap"] -= DIAGONAL*trough
    parts.update(upper=upper, bridge=DIAGONAL*beam)
    for part in parts.values():
        check_solid(part, None, s)
    return parts, feet, tip, pivot


def models(design):
    d = read_yaml(design/"dpad-test.yaml")
    parts, feet, tip, pivot = geometry(design)
    beam, upper, base = (parts[k] for k in ("bridge", "upper", "base"))
    empty(beam, upper, "bridge fouls roof")
    empty(beam, base, "bridge preloads base")
    empty(beam, cylinder(d["gauge_diameter_mm"]/2, 0, d["trial_membrane_height_mm"]),
          "bridge enters nominal membrane")
    # The beam is fixed, not part of the rocker. Check upward capture on
    # the actual saddle, without counting the cosmetic face as a catch.
    report = dpad_common.check_motion(d, parts, feet, tip, pivot, (upper, beam, base),
                                      capture=(parts["cap"], beam, 1.05))
    slide, drop = d["bridge_slide_mm"], d["bridge_release_drop_mm"]
    for step in range(13):
        moved = DIAGONAL*Pos(-slide*step/12, 0, -drop)*DIAGONAL.inverse()*beam
        for name in ("cap", "face", "upper"):
            empty(moved, parts[name], f"bridge release hits {name}")
    for obstacle, probe in ((base, Pos(0, 0, -drop)), (upper, Pos(0, 0, .5)),
                            (upper, DIAGONAL*Pos(-1, 0, -.15)*DIAGONAL.inverse())):
        if volume_intersection(probe*beam, obstacle) <= 1e-6:
            raise ValueError("assembled bridge escapes the coupon")
    report.update(candidate_only=True, contact_plane_z_mm=0, retention_verified=False,
                  assembly_and_release_verified=False, upward_probe_mm=1.05)
    return parts, report


def print_pose(name, part):
    if name != "bridge":
        return dpad_common.print_pose(name, part)
    return part.located(Location())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", type=Path, default=ROOT/"design")
    p.add_argument("--output", type=Path, default=ROOT/"generated/cad/dpad-bridge")
    args = p.parse_args()
    parts, report = models(args.design)
    with fresh_output(args.output) as out:
        for name, part in parts.items():
            save(print_pose(name, part), out/f"dpad-{name}")
        (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
