import unittest
from math import cos, radians, hypot, pi

from build123d import Box, Cylinder, Plane, Pos, Rot

from scripts.c4_integration import models, volume_intersection, check_usb_exit, empty, box_at
from scripts.enclosure import detent, cup_and_sensor
from scripts.c4_latch import block, coupon, tools as latch_tools
from scripts.orbit_sensor import holder_parts, holder_pose, integrated_holder
from scripts.orbit_support import geometry
from scripts.plate import settings
from scripts.case_outline import support_profile, case_plan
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
                 for kind in ("upper","bottom","lid","fit-board")}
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
        pcb_top = h-e["pcb_top_below_plate_mm"]
        pcb_bottom = pcb_top-e["pcb_thickness_mm"]
        self.assertAlmostEqual(report["ball_center_z_mm"], h+dims["exposure"]-20)
        for name in parts:
            self.assertTrue(shapes[name].is_valid and shapes[name].is_manifold)
        for name in refs:
            self.assertGreater(shapes[name].volume, 0)
        self.assertFalse(report["final_fit_verified"])
        for side in ("left", "right"):
            self.assertAlmostEqual(shapes[f"c4-{side}-upper"].bounding_box().max.Z, h, delta=1e-6)
            self.assertAlmostEqual(shapes[f"c4-{side}-bottom"].bounding_box().min.Z, 0)
            x0, y0, x1, y1 = plan["outer"].bounds
            self.assertAlmostEqual(report[side]["size_mm"][0], x1-x0, places=3)
            self.assertAlmostEqual(report[side]["size_mm"][1], y1-y0, places=3)
            self.assertTrue(report[side]["placement"]["nominal_clearance_pass"])
            switch = shapes[f"c4-{side}-ref-power-switch"]
            self.assertAlmostEqual(volume_intersection(switch, shapes[f"c4-{side}-bottom"]), 0)
            x = report["mechanical_trial"]["power_switch_x_mm"]
            x = x if side == "right" else axis-x
            opening = box_at(x, -1, 6, 2, floor_z, pcb_bottom-.1)
            self.assertAlmostEqual(volume_intersection(opening, shapes[f"c4-{side}-upper"]), 0)
            self.assertFalse(report[side]["placement"]["cell_removal_verified"])
            self.assertEqual(report[side]["placement"]["top_pin_conflicts"], 0)
            trial = report["mechanical_trial"]
            deck, shell, lid, board = (shapes[f"c4-{side}-{k}"] for k in ("upper", "bottom", "lid", "fit-board"))
            place = report[side]["placement"]
            self.assertAlmostEqual(place["battery_lid_gap_mm"], floor_z+e["battery_insulation_space_mm"]-trial["lid_thickness_mm"])
            self.assertEqual(place["battery_exchange_direction"], "-Z")
            self.assertTrue(place["clip_guide_clear_when_compressed"])
            self.assertAlmostEqual(lid.bounding_box().min.Z,0)
            self.assertAlmostEqual(lid.bounding_box().max.Z,trial["lid_thickness_mm"]+trial["clip_length_mm"])
            self.assertAlmostEqual(volume_intersection(lid,deck),0)
            self.assertAlmostEqual(volume_intersection(lid,shell),0)
            self.assertAlmostEqual(board.bounding_box().size.Z,e["pcb_thickness_mm"])
            self.assertAlmostEqual(volume_intersection(board,shell),0)
            self.assertAlmostEqual(volume_intersection(board,shapes[f"c4-{side}-ref-top-pins"]),0)
            self.assertEqual(len(deck.solids()),1)
            # K3-1280S-F1 pattern: each locating pin has a full web around
            # its 0.90 hole; all three lands fit the finished positioning jig.
            pin_y = trial["power_switch_body_y_mm"]+trial["power_switch_body_mm"][1]/2
            thickness = pcb_top-pcb_bottom
            for delta in (-3.4,3.4):
                loc = Pos(x+delta,-pin_y,(pcb_top+pcb_bottom)/2)
                bore = loc*Cylinder(.45,thickness)
                ring = loc*Cylinder(.45+case["prototype_plate"]["min_web_mm"],thickness)-bore
                self.assertAlmostEqual(volume_intersection(board,bore),0)
                self.assertAlmostEqual(volume_intersection(board,ring),ring.volume,places=5)
                self.assertGreater(volume_intersection(switch,bore),0)
            for delta in (-2.5,0,2.5):
                pad = box_at(x+delta,pin_y+3.075,1.2,2.45,pcb_bottom,pcb_top)
                self.assertAlmostEqual(volume_intersection(board,pad),pad.volume,places=5)
            self.assertAlmostEqual(volume_intersection(switch,board),0)
            # Rounded corners must leave a full outer skin over the blind pockets.
            bounds = deck.bounding_box()
            wall, web = dims["wall"], case["prototype_plate"]["min_web_mm"]
            _, _, _, _, pockets = latch_tools(bounds.min.X, bounds.max.X, floor_z, wall, trial)
            for i, pocket in enumerate(pockets):
                b = pocket.bounding_box()
                lo,hi = (b.min.X-web,b.min.X) if i==0 else (b.max.X,b.max.X+web)
                skin = block(lo,hi,b.min.Y,b.max.Y,b.min.Z,b.max.Z)
                if side=="left":
                    skin = skin.mirror(Plane(origin=((bounds.min.X+bounds.max.X)/2,0,0),
                                             x_dir=(0,1,0),z_dir=(1,0,0)))
                self.assertAlmostEqual(volume_intersection(deck,skin),skin.volume,places=5)
            self.assertEqual(volume_intersection(deck,shell),0)
            # Upper sidewall reaches the seam; floor is arrested if pulled
            # straight down without flexing or disengaging the hook.
            self.assertAlmostEqual(deck.bounding_box().min.Z, floor_z, delta=1e-6)
            self.assertGreater(volume_intersection(Pos(0,0,-.6)*shell,deck),.05)
            self.assertTrue(place["nominal_electronics_vertical_sweeps_clear"])
            self.assertTrue(place["nominal_release_poses_clear"])
            access = shapes[f"c4-{side}-ref-hatch"]
            self.assertAlmostEqual(access.bounding_box().min.Z, 0)
            self.assertAlmostEqual(access.bounding_box().max.Z, floor_z)
            self.assertAlmostEqual(volume_intersection(access,shell),0)
            # The full cell opening projects onto a continuous top deck.
            top_patch = Pos(0,0,h-floor_z)*access
            self.assertAlmostEqual(volume_intersection(top_patch,deck),top_patch.volume, places=4)
            self.assertAlmostEqual(volume_intersection(lid,access), access.volume, places=4)
            cell_pose = data["electronics"]["battery"]
            angle = cell_pose["angle"] if side=="right" else -cell_pose["angle"]
            yaw = Pos(access.center().X,access.center().Y,0)*Rot(Z=-angle)
            rw,rl = (v+2*trial["lid_recess_margin_mm"]-2*trial["lid_side_clearance_mm"] for v in e["battery_hatch_mm"])
            flange_path = yaw*box_at(0,0,rw,rl,-e["battery_cell_mm"][1],trial["lid_thickness_mm"])
            self.assertAlmostEqual(volume_intersection(flange_path,shell),0)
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
            self.assertAlmostEqual(max(x)-min(x), report[side]["size_mm"][0], delta=1e-6)
            self.assertAlmostEqual(max(y)-min(y), report[side]["size_mm"][1], delta=1e-6)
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
            for kind in ("bottom", "upper", "lid", "ref-pcb", "ref-caps", "ref-power-switch"):
                self.assertAlmostEqual(volume_intersection(usb, shapes[f"c4-{side}-{kind}"]), 0)
        # The outer part of the circular lip has continuous top material. A
        # cylindrical probe samples the whole circumference, not just four rays.
        cup = report["trackball_cup"]
        ball = shapes["c4-right-ref-ball"].center()
        r = cup["circular_top_radius_mm"]
        deck = shapes["c4-right-upper"]
        center = Pos(ball.X,ball.Y,h-.05)
        aperture = center*Cylinder(r,.1)
        ring = center*(Cylinder(r+.8,.1)-Cylinder(r,.2))
        self.assertAlmostEqual(volume_intersection(aperture,deck),0)
        self.assertAlmostEqual(volume_intersection(ring,deck),ring.volume,places=4)
        self.assertTrue(cup["upward_ball_path_clear"] and cup["lower_sensor_service_path_clear"])
        self.assertEqual(cup["support_seats"],3)
        # The bowl cannot shift independently of the upper shell. Probe the
        # module, its lens and the full optical field at both slide limits.
        orbit = read_yaml(design/"orbit40-test.yaml")
        g = geometry(orbit, dims)
        pose = Pos(ball.X,ball.Y,0)*holder_pose(orbit,g)
        blank, channels = holder_parts(orbit)
        optical = channels[2].bounding_box()
        beam = Pos(0,0,optical.min.Z+5)*Box(optical.size.X, optical.size.Y, 10)
        body, lens = (blank & tool for tool in channels[:2])
        gap = trial["bottom_wall_gap_mm"]
        tilt = radians(orbit["sensor_tilt_deg"])
        for dx in (-gap,0,gap):
            floor = Pos(dx,0,0)*shapes["c4-right-bottom"]
            travel = gap-dx*cos(tilt)
            for shift in (0,travel):
                place = pose*Pos(0,-shift,0)
                for item in (body,lens,beam):
                    self.assertAlmostEqual(volume_intersection(place*item,deck),0)
                self.assertAlmostEqual(volume_intersection(place*body,floor),0)
            self.assertGreater(volume_intersection(pose*Pos(0,-travel-.1,0)*body,floor),.001)
        # A slightly tilted floor can still be latched with the module
        # farther down the guide than predicted by lateral play alone.
        tilted = Pos(-.2,0,-.01)*Rot(X=.25)*shapes["c4-right-bottom"]
        slide = pose*Pos(0,-.65,0)
        self.assertAlmostEqual(volume_intersection(tilted,deck),0)
        for item in (body,lens):
            self.assertAlmostEqual(volume_intersection(slide*item,tilted),0)
        for shift in (.65, optical.min.Y-blank.bounding_box().min.Y):
            self.assertAlmostEqual(volume_intersection(pose*Pos(0,-shift,0)*beam,deck),0)
        self.assertGreater(volume_intersection(pose*Pos(0,.1,0)*lens,deck),.001)
        self.assertGreaterEqual(cup["bowl_minimum_nominal_wall_mm"], case["prototype_plate"]["min_web_mm"]-1e-6)
        self.assertGreaterEqual(cup["bowl_minimum_floor_mm"], case["prototype_plate"]["min_web_mm"])
        self.assertLessEqual(cup["wall_run_per_rise"],1)
        fpc = shapes["c4-right-ref-fpc-entry"]
        for kind in ("bottom","upper","ref-pcb","ref-switches","ref-top-pins","ref-ball"):
            self.assertAlmostEqual(volume_intersection(fpc, shapes[f"c4-right-{kind}"]), 0)
        dp = next(p for p in data["candidate"]["parts"] if p["kind"] == "dpad")
        dd = read_yaml(design/"dpad-test.yaml")
        cap = next(c for c in shapes["c4-left-ref-caps"].solids()
                   if abs(c.center().X-dp["x"]) < 1e-6 and abs(c.center().Y+dp["y"]) < 1e-6)
        top = h-dd["housing_roof_z_mm"]-dd["housing_roof_thickness_mm"]
        self.assertAlmostEqual(cap.bounding_box().min.Z, top+dd["actuator_bottom_z_mm"], places=5)
        self.assertAlmostEqual(cap.bounding_box().max.Z, top+dd["cap_top_z_mm"], places=5)
        self.assertFalse(report["dpad"]["membrane_verified"])
        center = Pos(dp["x"],-dp["y"],top+dd["flange_bottom_z_mm"])
        for az in range(0,360,45):
            pose = center*Rot(Z=az)*Rot(Y=dd["trial_tilt_deg"])*Rot(Z=-az)*center.inverse()
            for part in ("upper","bottom","fit-board","ref-bmp","ref-top-pins"):
                self.assertAlmostEqual(volume_intersection(pose*cap, shapes["c4-left-"+part]), 0)
        for step in (0, 1, 2, 4, 6, 8, 12, 16, h+dd["cap_top_z_mm"]):
            for part in ("upper","fit-board","ref-bmp","ref-top-pins"):
                self.assertAlmostEqual(volume_intersection(Pos(0,0,-step)*cap, shapes["c4-left-"+part]), 0)
        # Both PALM references use the normal keycap envelope at common key height.
        for side in ("left", "right"):
            p = next(p for p in default_shape(ROOT/"design")["candidate"]["parts"] if p["side"] == side and p["kind"] == "palm")
            caps = shapes[f"c4-{side}-ref-caps"].solids()
            cap = next(c for c in caps if abs(c.center().X-p["x"]) < 1e-6 and abs(c.center().Y+p["y"]) < 1e-6)
            self.assertAlmostEqual(cap.bounding_box().size.X, 27.525)
            self.assertAlmostEqual(cap.bounding_box().size.Y, 18)
            self.assertAlmostEqual(cap.bounding_box().max.Z, h+dims["key"])
        self.assertLessEqual(shapes["c4-right-bottom"].bounding_box().max.Z, h-.5+1e-6)

    def test_latch_coupon_geometry(self):
        upper, bottom = coupon()
        for part in (upper, bottom):
            self.assertTrue(part.is_valid and part.is_manifold)
            self.assertEqual(len(part.solids()), 1)
            self.assertAlmostEqual(part.bounding_box().min.Z, 0, places=6)
        upper = Rot(X=180)*Pos(0,-36,-18.4)*upper
        # Even at either guide limit, the closed pair must fit and both
        # catches must independently prevent withdrawal without release.
        for x in (-.22,0,.22):
            for y in (-.22,0,.22):
                self.assertAlmostEqual(volume_intersection(Pos(x,y,0)*bottom, upper), 0)
                hits = (Pos(x,y,-.4)*bottom & upper).solids()
                self.assertEqual(len(hits), 2)
                self.assertTrue(all(hit.volume > .25 for hit in hits))
                self.assertEqual(sorted(hit.center().Y > 18 for hit in hits), [False, True])

    def test_clip_needs_and_allows_elastic_travel(self):
        t = read_yaml(ROOT/"design/case.yaml")["mechanical_trial"]
        pin, socket, _, _, travel = detent(t, 1)
        self.assertEqual(len(pin.solids()), 2)
        self.assertAlmostEqual(volume_intersection(pin,socket),0)
        # Engaged, it cannot simply fall straight out as a rigid body.
        self.assertGreater(volume_intersection(Pos(0,0,-2)*pin,socket),.01)
        self.assertLess(2*travel,t["clip_slot_mm"])
        for prong in pin.solids():
            d = -travel if prong.center().X>0 else travel
            self.assertAlmostEqual(volume_intersection(Pos(d,0,-2)*prong,socket),0)
        with self.assertRaisesRegex(ValueError,"printed clip"):
            detent({**t, "clip_slot_mm": .1},1)

    def test_hidden_sensor_window_needs_cover_not_only_ball_clearance(self):
        design = ROOT/"design"
        o = read_yaml(design/"orbit40-test.yaml")
        d = default_shape(design)["dimensions"]
        g, s = geometry(o,d), settings(design)
        holder = integrated_holder(o,g,s)
        # The previous 0.5-mm ball margin cannot retain the required roof
        # over the *full* optical field at this exposure and sensor tilt.
        with self.assertRaisesRegex(ValueError,"optical roof"):
            cup_and_sensor({**o,"ball_opening_radial_clearance_mm":.5},g,holder,
                           d["height"]-s.thickness,d["height"],s.web,.25,empty)

    def test_integral_bowl_obstructs_shifted_fpc_entry(self):
        data = default_shape(ROOT/"design")
        next(p for p in data["candidate"]["parts"] if p["kind"] == "ball")["x"] = 29.5
        with self.assertRaisesRegex(ValueError, "upper shell meets fpc-entry"):
            models(shape=data)

    def test_sensor_window_rejects_straight_fpc_path(self):
        data = default_shape(ROOT/"design")
        next(p for p in data["candidate"]["parts"] if p["kind"] == "ball")["y"] += 5
        with self.assertRaisesRegex(ValueError, "FPC straight entry"):
            models(shape=data)

    def test_dpad_cannot_move_into_standard_bmp(self):
        data = default_shape(ROOT/"design")
        pad = next(p for p in data["candidate"]["parts"] if p["kind"] == "dpad")
        pad.update(x=46.5, y=85.5)
        with self.assertRaisesRegex(ValueError, "header pad outside PCB|D-pad"):
            models(shape=data)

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

    def test_support_profile(self):
        required = box(0, -100, 100, -10).union(box(-20, -65, 10, -15))
        profile = support_profile(required)
        self.assertTrue(profile.is_valid)
        self.assertLessEqual(len(profile.exterior.coords)-1, 7)
        self.assertLess(required.difference(profile).area, 1e-6)
        self.assertTrue(profile.equals(profile.convex_hull))

    def test_corner_rounding_preserves_straight_support_and_clearance(self):
        design = ROOT/"design"
        data = default_shape(design)
        parts,_ = validate_shape(data,design)
        case = read_yaml(design/"case.yaml")
        electrical = read_yaml(design/"electronics.yaml")["c4_placement"]
        dims = data["dimensions"]
        axis = case["mirror_axis_mm"]
        e = {**electrical,**electronics_placement(data)}
        rounded = case_plan(parts,axis,dims,e,case)
        original = {**case,"mechanical_trial":{**case["mechanical_trial"],
                    "outer_corner_radius_mm":dims["wall"]}}
        sharp = case_plan(parts,axis,dims,e,original)
        self.assertAlmostEqual(rounded["inner_radius_mm"]+dims["wall"],7)
        self.assertGreaterEqual(rounded["inner"].boundary.distance(rounded["pcb"]),
                                case["mechanical_trial"]["pcb_edge_clearance_mm"]*cos(pi/20)-1e-6)
        self.assertEqual(sharp["inner_radius_mm"],0)
        self.assertLess(rounded["outer"].difference(sharp["outer"]).area,1e-6)
        self.assertLess(rounded["pcb"].difference(sharp["pcb"]).area,1e-6)
        # A small edit moves the rear tangent into the fixed hook's outer web.
        for p in data["candidate"]["parts"]:
            if p["pair"] == "_C3_R1":
                p["angle"] = 5.25 if p["side"] == "left" else -5.25
        edited, _ = validate_shape(data, design)
        fallback = case_plan(edited, axis, dims, e, case)
        self.assertEqual(fallback["inner_radius_mm"], 0)
        self.assertTrue(fallback["outer"].equals(case_plan(edited, axis, dims, e, original)["outer"]))

    def test_battery_notch_requires_printable_fit_board_web(self):
        data = default_shape(ROOT/"design")
        data["electronics"]["battery"]["y"] = 57.7
        # The 15.6 mm MX envelope clears, but the 16 mm template hole
        # leaves just 0.056 mm next to the notch.
        with self.assertRaisesRegex(ValueError, "insufficient fit-board web at battery notch"):
            models(shape=data)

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
