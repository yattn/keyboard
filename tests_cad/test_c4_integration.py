import unittest
from math import cos, radians, hypot, pi

from build123d import Box, Pos, Rot

from scripts.c4_integration import models, volume_intersection, check_usb_exit
from scripts.case_outline import extend_region, support_profile, case_plan
from shapely.geometry import box, Polygon, LineString
from scripts.candidate import default_shape, electronics_placement, validate_shape
from scripts.layout import ROOT, read_yaml


class C4IntegrationTests(unittest.TestCase):
    def test_intersection_volume(self):
        frame = Box(10, 10, 2) - Box(8, 8, 4)
        # The bounding boxes overlap, but the inner box is in the empty opening.
        self.assertEqual(volume_intersection(frame, Box(2, 2, 1)), 0.0)
        self.assertEqual(volume_intersection(Box(2, 2, 2), Pos(5, 0, 0)*Box(2, 2, 2)), 0.0)
        self.assertAlmostEqual(volume_intersection(Box(2, 2, 2), Pos(1, 0, 0)*Box(2, 2, 2)), 4.0)

    def test_clearance_models(self):
        shapes, report = models(include_references=True)
        parts = {f"c4-{side}-{kind}" for side in ("left","right")
                 for kind in ("plate","bottom","lid","fit-board")}
        refs = {f"c4-{side}-ref-{kind}" for side in ("left", "right")
                for kind in ("pcb", "battery", "bmp", "sockets", "usb-access",
                             "hatch", "switches", "caps", "top-pins", "power-switch")}
        self.assertEqual(set(shapes), parts | refs | {"c4-right-ref-ball", "c4-right-ref-fpc-entry"})
        self.assertEqual(report["left"]["switch_count"], 22)
        self.assertEqual(report["right"]["switch_count"], 21)
        design = ROOT/"design"
        data = default_shape(design)
        dims = data["dimensions"]
        case = read_yaml(design/"case.yaml")
        e = {**read_yaml(design/"electronics.yaml")["c4_placement"], **electronics_placement(data)}
        plan = case_plan(validate_shape(data, design)[0], case["mirror_axis_mm"], dims, e, case)
        axis = case["mirror_axis_mm"]
        h = dims["height"]
        floor_z = report["floor_mm"]
        plate_t = report["plate_mm"]
        pcb_top = h-e["pcb_top_below_plate_mm"]
        pcb_bottom = pcb_top-e["pcb_thickness_mm"]
        self.assertAlmostEqual(report["ball_center_z_mm"], h+dims["exposure"]-20)
        for name in parts:
            self.assertTrue(shapes[name].is_valid and shapes[name].is_manifold)
        for name in refs:
            self.assertGreater(shapes[name].volume, 0)
        self.assertFalse(report["final_fit_verified"])
        for side in ("left", "right"):
            self.assertAlmostEqual(shapes[f"c4-{side}-plate"].bounding_box().max.Z, h)
            self.assertAlmostEqual(shapes[f"c4-{side}-bottom"].bounding_box().min.Z, 0)
            x0, y0, x1, y1 = plan["outer"].bounds
            self.assertAlmostEqual(report[side]["size_mm"][0], x1-x0, places=3)
            self.assertAlmostEqual(report[side]["size_mm"][1], y1-y0, places=3)
            self.assertTrue(report[side]["placement"]["nominal_clearance_pass"])
            switch = shapes[f"c4-{side}-ref-power-switch"]
            self.assertAlmostEqual(volume_intersection(switch, shapes[f"c4-{side}-bottom"]), 0)
            x = report["mechanical_trial"]["power_switch_x_mm"]
            x = x if side == "right" else axis-x
            opening = Pos(x, 0, pcb_bottom-.1-case["mechanical_trial"]["power_switch_access_mm"][1]/2)*Box(6, 2, 3)
            self.assertAlmostEqual(volume_intersection(opening, shapes[f"c4-{side}-bottom"]), 0)
            self.assertFalse(report[side]["placement"]["cell_removal_verified"])
            self.assertEqual(report[side]["placement"]["top_pin_conflicts"], 0)
            self.assertAlmostEqual(report[side]["placement"]["battery_lid_gap_mm"], h-case["mechanical_trial"]["lid_thickness_mm"]-floor_z-e["battery_cell_mm"][1]-e["battery_insulation_space_mm"])
            self.assertGreater(report[side]["placement"]["battery_cradle_added_mm3"],0)
            self.assertAlmostEqual(report[side]["placement"]["battery_opening_volume_mm3"], e["battery_hatch_mm"][0]*e["battery_hatch_mm"][1]*plate_t)
            lid = shapes[f"c4-{side}-lid"]
            board = shapes[f"c4-{side}-fit-board"]
            self.assertAlmostEqual(lid.bounding_box().max.Z,h)
            self.assertAlmostEqual(lid.bounding_box().size.Z,case["mechanical_trial"]["lid_thickness_mm"])
            self.assertAlmostEqual(volume_intersection(lid,shapes[f"c4-{side}-plate"]),0)
            self.assertAlmostEqual(board.bounding_box().size.Z,e["pcb_thickness_mm"])
            self.assertAlmostEqual(volume_intersection(board,shapes[f"c4-{side}-bottom"]),0)
            self.assertAlmostEqual(volume_intersection(board,shapes[f"c4-{side}-ref-top-pins"]),0)
            for x,y in report["mechanical_trial"]["fastener_xy_mm"]:
                x = x if side == "right" else axis-x
                through = Pos(x,-y,h-plate_t/2)*Box(1,1,plate_t)
                self.assertAlmostEqual(volume_intersection(through,shapes[f"c4-{side}-plate"]),0)
                pilot = Pos(x,-y,h-plate_t-2)*Box(1,1,3)
                self.assertAlmostEqual(volume_intersection(pilot,shapes[f"c4-{side}-bottom"]),0)
                trial = report["mechanical_trial"]
                boss_r = max(trial["screw_head_diameter_mm"], trial["screw_clearance_mm"]+2*case["prototype_plate"]["min_web_mm"])/2
                pilot_r = trial["screw_pilot_mm"]/2
                # Sample within the load-bearing annulus, including the pilot-hole height.
                sample_r = (boss_r+pilot_r)/2
                sample_w = (boss_r-pilot_r)/2
                post = Pos(x+sample_r,-y,(h-plate_t+floor_z)/2)*Box(sample_w,sample_w,h-plate_t-floor_z)
                self.assertAlmostEqual(volume_intersection(post,shapes[f"c4-{side}-bottom"]),post.volume)
            access = shapes[f"c4-{side}-ref-hatch"]
            self.assertAlmostEqual(access.bounding_box().min.Z, h-plate_t)
            self.assertAlmostEqual(access.bounding_box().max.Z, h)
            self.assertAlmostEqual(volume_intersection(access, shapes[f"c4-{side}-plate"]), 0)
            # Continuous floor under the holder supports battery insertion loads.
            center = access.center()
            floor = Pos(center.X, center.Y, .6)*Box(17,57,1.2)
            self.assertAlmostEqual(volume_intersection(floor, shapes[f"c4-{side}-bottom"]), floor.volume)
            self.assertAlmostEqual(report[side]["outer_area_mm2"], plan["outer"].area, places=3)
            self.assertGreaterEqual(report["minimum_wall_mm"], dims["wall"]*cos(pi/20)-1e-4)
            x, y = zip(*report[side]["outer_xy_mm"])
            # The registered connector faces forward; evaluate along its insertion axis.
            c = default_shape(ROOT/"design")["electronics"]["controller"]
            cx = c["x"] if side == "right" else axis-c["x"]
            recess = Polygon(report[side]["outer_xy_mm"]).intersection(
                LineString([(cx, c["y"]), (cx, c["y"]+35)])).length
            self.assertGreater(recess, 0)
            self.assertLess(recess, e["usb_access_mm"][1])
            self.assertAlmostEqual(max(x)-min(x), report[side]["size_mm"][0])
            self.assertAlmostEqual(max(y)-min(y), report[side]["size_mm"][1])
            # Long straight runs, not the tessellation of rounded corners.
            outline = report[side]["outer_xy_mm"]
            self.assertTrue(Polygon(outline).is_valid)
            self.assertTrue(any(abs(a[1]-b[1]) < 1e-6 and abs(a[0]-b[0]) > 100
                                for a, b in zip(outline, outline[1:]+outline[:1])))
            self.assertEqual(len(shapes[f"c4-{side}-ref-top-pins"].solids()), 26)
            pcb = shapes[f"c4-{side}-ref-pcb"]
            cell = shapes[f"c4-{side}-ref-battery"]
            self.assertAlmostEqual(volume_intersection(cell,pcb),0)
            self.assertAlmostEqual(volume_intersection(cell,shapes[f"c4-{side}-bottom"]),0)
            self.assertAlmostEqual(volume_intersection(cell,lid),0)
            usb = shapes[f"c4-{side}-ref-usb-access"]
            for kind in ("bottom", "plate", "lid", "ref-pcb", "ref-caps", "ref-power-switch"):
                self.assertAlmostEqual(volume_intersection(usb, shapes[f"c4-{side}-{kind}"]), 0)
        fpc = shapes["c4-right-ref-fpc-entry"]
        for kind in ("bottom","plate","ref-pcb","ref-switches","ref-top-pins","ref-ball"):
            self.assertAlmostEqual(volume_intersection(fpc, shapes[f"c4-right-{kind}"]), 0)
        # Both PALM references use the normal keycap envelope at common key height.
        for side in ("left", "right"):
            p = next(p for p in default_shape(ROOT/"design")["candidate"]["parts"] if p["side"] == side and p["kind"] == "palm")
            caps = shapes[f"c4-{side}-ref-caps"].solids()
            cap = next(c for c in caps if abs(c.center().X-p["x"]) < 1e-6 and abs(c.center().Y+p["y"]) < 1e-6)
            self.assertAlmostEqual(cap.bounding_box().size.X, 27.525)
            self.assertAlmostEqual(cap.bounding_box().size.Y, 18)
            self.assertAlmostEqual(cap.bounding_box().max.Z, h+dims["key"])
        self.assertLessEqual(shapes["c4-right-bottom"].bounding_box().max.Z, h-.5+1e-6)

    def test_usb_exit(self):
        outside = Box(40, 20, 20)
        for angle in (0, 90, 180, 270):
            case = Rot(Z=angle)*outside
            pose = Rot(Z=angle)
            check_usb_exit(case, pose, 10, 12, -4, 4)
            with self.assertRaisesRegex(ValueError, "unobstructed exterior"):
                check_usb_exit(case, pose, 10, 8, -4, 4)
        # A narrow passage that opens at the center but is still blocked at its edges.
        with self.assertRaisesRegex(ValueError, "unobstructed exterior"):
            check_usb_exit(outside+Pos(8, 20, 0)*Box(10, 25, 20),
                           Pos(0, 0, 0), 10, 12, -4, 4)

    def test_additive_region(self):
        base = box(0, -100, 10, 0)
        same = extend_region(base, box(2, -20, 5, -10))
        self.assertTrue(same.equals(base))
        grown = extend_region(base, box(8, -20, 12, -10))
        self.assertTrue(grown.equals(base.union(box(8, -20, 12, -10)).convex_hull))
        self.assertTrue(grown.covers(base))
        front = extend_region(base, box(8, -90, 12, -79))
        self.assertTrue(front.covers(base))
        with self.assertRaisesRegex(ValueError, "disconnected"):
            extend_region(base, box(20, -20, 22, -10))

    def test_support_profile(self):
        required = box(0, -100, 100, -10).union(box(-20, -65, 10, -15))
        profile = support_profile(required)
        self.assertTrue(profile.is_valid)
        self.assertLessEqual(len(profile.exterior.coords)-1, 7)
        self.assertLess(required.difference(profile).area, 1e-6)
        self.assertTrue(profile.equals(profile.convex_hull))

    def test_battery_expands_case(self):
        design = ROOT/"design"
        data = default_shape(design)
        case = read_yaml(design/"case.yaml")
        spec = read_yaml(design/"electronics.yaml")["c4_placement"]
        baseline = case_plan(validate_shape(data, design)[0], case["mirror_axis_mm"],
                             data["dimensions"], {**spec, **electronics_placement(data)}, case)["outer"]
        x0,y0,x1,y1 = baseline.bounds
        data["electronics"]["battery"]["x"] -= 2
        _, report = models(shape=data, include_references=True)
        for side in ("left", "right"):
            self.assertGreater(report[side]["outer_area_mm2"], baseline.area)
            self.assertGreater(report[side]["size_mm"][0], x1-x0)
            self.assertAlmostEqual(report[side]["size_mm"][1], y1-y0, places=2)
            self.assertTrue(report[side]["placement"]["nominal_clearance_pass"])
        data["electronics"]["controller"]["x"] -= 100
        with self.assertRaises(ValueError):
            models(shape=data)

    def test_edited_shape(self):
        data = default_shape(ROOT/"design")
        key = next(p for p in data["candidate"]["parts"] if p["id"] == "L_C2_R2")
        for p in data["candidate"]["parts"]:
            if p["pair"] == key["pair"]:
                p["y"] += .2
        data["electronics"]["battery"]["x"] += .2
        data["electronics"]["controller"]["y"] += .2
        data["electronics"]["controller"]["angle"] += .1
        shapes, _ = models(shape=data, include_references=True)
        axis = read_yaml(ROOT/"design/case.yaml")["mirror_axis_mm"]
        x = data["electronics"]["battery"]["x"]
        for side, x in (("right", x), ("left", axis-x)):
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-battery"].center().X, x, places=5)
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-hatch"].center().X, x, places=5)
            pins = shapes[f"c4-{side}-ref-top-pins"].solids()
            self.assertAlmostEqual(sum(p.center().Y for p in pins)/26,
                                   -(data["electronics"]["controller"]["y"]+16.52*cos(radians(data["electronics"]["controller"]["angle"]))), delta=.001)
        switches = shapes["c4-left-ref-switches"].solids()
        centers = [(s.center().X, -s.center().Y) for s in switches]
        self.assertTrue(any(abs(x-key["x"]) < 1e-6 and abs(y-key["y"]) < 1e-6 for x, y in centers))
        # Height changes must be checked by actual geometry, not an equality to the baseline.
        data["dimensions"]["height"] += 1
        _, taller = models(shape=data)
        self.assertAlmostEqual(taller["case_height_mm"], data["dimensions"]["height"])
        data["dimensions"]["height"] = 15
        with self.assertRaises(ValueError):
            models(shape=data)
