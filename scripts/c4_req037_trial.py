"""Generate the standard right REQ-037 study independently of manufacturing CAD."""
import argparse
import json
from pathlib import Path

from build123d import Box, Compound, Pos, Rot, export_step, export_stl, extrude
from shapely.geometry.polygon import orient

from scripts.c4_integration import battery_bay, box_at, models, prism, volume_intersection
from scripts.c4_trial_latch import C_WIDTH, F, WALL, block, features
from scripts.cad_output import fresh_output
from scripts.candidate import default_shape, electronics_placement, manual_outlines, shape_dimensions, validate_shape
from scripts.case_outline import case_plan
from scripts.enclosure import cup_and_sensor, shell_blank
from scripts.layout import ROOT, read_yaml
from scripts.orbit_sensor import integrated_holder
from scripts.orbit_support import geometry
from scripts.plate import settings

MAX_OVERLAP = 1e-6
# Trial locations only, confined to the straight edges of the standard outline.
HOOK_Y, RELEASE_Y = -9.5, -50.0
RELEASE_PUSH, OPEN_ANGLE, UNHOOK_TRAVEL = .85, 2.0, 1.0


def assert_clear(label, a, b):
    overlap = volume_intersection(a, b)
    if overlap > MAX_OVERLAP:
        raise ValueError(f"{label}: {overlap:.6f} mm³ interference")


def assert_solid(label, solid):
    if len(solid.solids()) != 1 or not solid.is_valid or solid.volume <= 0:
        raise ValueError(f"{label}: expected a valid single solid")


def apply_latch(upper, floor, tools):
    return ((upper - tools["upper-cut-hook"] - tools["upper-cut-latch"]).clean(),
            (floor - tools["base-cut-U"] + tools["base-add-hook"] + tools["base-add-latch"]).clean())


def coupon():
    """A shortened specimen needs a larger rotation than the full-width floor."""
    w, h = C_WIDTH, 18.4
    y0, y1 = -8, 29
    floor = block(0, w, y0, y1, 0, F)
    upper = (block(0, w, y0, y1, h-1.5, h)
             + block(0, WALL, y0, y1, F, h) + block(w-WALL, w, y0, y1, F, h))
    upper, floor = apply_latch(upper, floor, features(0, w, 0, 0))
    assert_solid("coupon upper", upper)
    assert_solid("coupon floor", floor)
    assert_clear("closed coupon", upper, floor)
    return Pos(0, y1, h)*Rot(X=180)*upper, floor


def study():
    design = ROOT/"design"
    data = default_shape(design)
    parts, _ = validate_shape(data, design)
    dimensions = shape_dimensions(data["dimensions"], design)
    case = read_yaml(design/"case.yaml")
    trial = case["mechanical_trial"]
    orbit = read_yaml(design/"orbit40-test.yaml")
    s = settings(design)
    h = dimensions["height"]
    if (h, dimensions["wall"], orbit["sensor_case_floor_mm"], s.thickness) != (18.4, WALL, F, 1.5):
        raise ValueError("REQ-037 trial is restricted to the standard right enclosure")
    top = h - s.thickness
    e = {**read_yaml(design/"electronics.yaml")["c4_placement"], **electronics_placement(data, design)}
    plan = case_plan(parts, case["mirror_axis_mm"], dimensions, e, case, manual_outlines(data))
    core = list(plan["inner"].exterior.coords)[:-1]
    face, _ = shell_blank(core, WALL, top, s.thickness, trial["outer_top_edge_radius_mm"])
    outside = extrude(face, amount=top, dir=(0, 0, 1))
    rim = Pos(0, 0, F)*extrude(face, amount=top-F, dir=(0, 0, 1))-prism(core,F,top-F)
    bounds = outside.bounding_box()

    def slab(lo, hi):
        return Pos((bounds.min.X+bounds.max.X)/2, (bounds.min.Y+bounds.max.Y)/2, (lo+hi)/2)*Box(
            bounds.size.X+2, bounds.size.Y+2, hi-lo)

    old, _ = models(design, include_references=True, shape=data)

    def ref(name):
        return old[f"c4-right-ref-{name}"]

    pcb, usb, power = (ref(n) for n in ("pcb", "usb-access", "power-switch"))
    switch_x, switch_y = trial["power_switch_x_mm"], trial["power_switch_body_y_mm"]
    access_w, _ = trial["power_switch_access_mm"]
    throat = box_at(switch_x, switch_y-5, access_w, 10, F-.2, pcb.bounding_box().min.Z-.1)
    deck = old["c4-right-plate"] & slab(top, h+1)
    upper = (deck+rim)-throat-usb

    g = geometry(orbit, dimensions)
    unit, _, service, cup = cup_and_sensor(orbit,g,integrated_holder(orbit,g,s),top,h,s.web,assert_zero)
    ball = next(p for p in parts if p.kind=="ball")
    location = Pos(ball.x,-ball.y,0)
    optic = (location*unit) & slab(F,top+1)
    if cup["bowl_minimum_floor_mm"]-F < s.web:
        raise ValueError("detaching the cup leaves insufficient floor thickness")
    assert_clear("ball", optic, ref("ball"))
    for envelope in service:
        assert_clear("sensor slide out of detached cup", optic, location*envelope)

    b = e["battery"]
    battery_pose = Pos(b["x"],-b["y"],0)*Rot(Z=-b["angle"])
    floor = extrude(face, amount=F, dir=(0,0,1))
    floor, lid, battery_exit, _, _ = battery_bay(battery_pose,e,trial,s.web,F,outside,floor,
        ref("battery"),[pcb,ref("sockets"),ref("bmp"),power])
    inset = orient(plan["inner"].buffer(-.25,join_style=2))
    floor = (floor & slab(-1,F))+(floor & prism(list(inset.exterior.coords)[:-1],F,h-F))
    assert_clear("downward battery exit against unlatched floor", battery_exit,floor)

    x0, x1 = bounds.min.X, bounds.max.X
    fit = features(x0,x1,HOOK_Y,RELEASE_Y)
    for key in ("upper-cut-hook","upper-cut-latch"):
        if volume_intersection(fit[key],upper) < 1:
            raise ValueError(f"{key}: trial pocket misses the straight sidewall")
    upper, floor = apply_latch(upper,floor,fit)
    for label, part in (("upper",upper),("floor",floor),("battery lid",lid),("cup",optic)):
        assert_solid(label,part)
    assert_clear("closed shell",upper,floor)
    assert_clear("battery exit against finished floor",battery_exit,floor)
    assert_clear("battery exit against upper",battery_exit,upper)
    assert_clear("battery exit against cup",battery_exit,optic)

    stationary = {"cup":optic, **{name:ref(name) for name in
        ("pcb","bmp","power-switch","usb-access","fpc-entry","sockets")}}
    for label, part in {**stationary,"lid":lid,"battery":ref("battery")}.items():
        assert_clear(f"seated {label} against upper",upper,part)
        assert_clear(f"seated {label} against floor",floor,part)

    # The latch is a rigid head envelope driven by imposed displacement; no elastic model.
    for angle, dx, dz, stroke in ((0,0,0,.85),(.25,0,0,.85),(1,0,0,.85),
            (OPEN_ANGLE,0,0,RELEASE_PUSH),(OPEN_ANGLE,.5,0,RELEASE_PUSH),
            (OPEN_ANGLE,UNHOOK_TRAVEL,0,RELEASE_PUSH),(OPEN_ANGLE,UNHOOK_TRAVEL,0,0),
            (OPEN_ANGLE,UNHOOK_TRAVEL,2,0),(OPEN_ANGLE,UNHOOK_TRAVEL,5,0)):
        pose = Pos(dx,0,-dz)*Pos(x0,0,F)*Rot(Y=angle)*Pos(-x0,0,-F)
        moving = Compound(children=[pose*fit["base-add-hook"],pose*Pos(-stroke,0,0)*fit["base-add-latch"]])
        for label, part in {**stationary,"upper":upper}.items():
            assert_clear(f"latch pass {label} at {angle}°/{dx}/{dz}",moving,part)

    for label, part in {k: v for k,v in stationary.items() if k != "usb-access"}.items():
        for depth in (0,.5,1,2,4,6,8,12,16,19):
            moving = Pos(0,0,-depth)*part
            assert_clear(f"service exit {label} at {depth} vs case",moving,upper)
            assert_clear(f"service exit {label} at {depth} vs switch",moving,ref("switches"))

    return {"upper":upper,"floor":floor,"battery-lid":lid,"cup":optic,
            "assembly":Compound(children=[upper,floor,lid,*[v for k,v in stationary.items() if k!="usb-access"]])}


def assert_zero(a, b, reason):
    assert_clear(reason, a, b)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--coupon-only", action="store_true")
    args=parser.parse_args()
    with fresh_output(args.output) as output:
        upper,floor=coupon()
        for label,part in (("coupon-upper-roof-down",upper),("coupon-floor",floor)):
            export_step(part,output/f"{label}.step")
            export_stl(part,output/f"{label}.stl",tolerance=.01,angular_tolerance=.1)
        if not args.coupon_only:
            for label,part in study().items():
                export_step(part,output/f"right-trial-{label}.step")
        (output/"report.json").write_text(json.dumps(
            {"study_only":True,"coupon_only":args.coupon_only,
             "checks":"nominal geometry; material, tolerances and physical operation unverified"},
            ensure_ascii=False,indent=2)+"\n")


if __name__ == "__main__":
    main()
