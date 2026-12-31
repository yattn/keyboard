import unittest
from math import cos, sin, radians, pi

from build123d import Axis, Box, Cylinder, Face, GeomType, Pos, Rot, fillet

from scripts.c4_integration import models, volume_intersection, check_usb_exit, empty, box_at, pcb_edges
from scripts.enclosure import cup_and_sensor
from scripts.orbit_sensor import holder_parts, holder_pose, integrated_holder
from scripts.orbit_support import geometry, seats
from scripts.plate import settings
from scripts.case_outline import support_profile, case_plan
from shapely.geometry import box, Point, Polygon, LineString
from scripts.candidate import default_shape, electronics_placement, validate_shape
from scripts.layout import ROOT, dpad_projection, read_yaml


class C4IntegrationTests(unittest.TestCase):
    def test_pcb_section_preserves_cutout_and_y_direction(self):
        edges = pcb_edges(Box(20, 12, 1.6)-Pos(2, -1, 0)*Cylinder(2, 4))
        self.assertEqual(sum(len(e) == 2 for e in edges), 4)
        arcs = [e for e in edges if len(e) == 3]
        self.assertEqual(len(arcs), 2)
        self.assertEqual({tuple(p) for arc in arcs for p in arc},
                         {(0, 1), (4, 1), (2, -1), (2, 3)})

    def test_intersection_volume(self):
        frame = Box(10, 10, 2) - Box(8, 8, 4)
        # The bounding boxes overlap, but the inner box is in the empty opening.
        self.assertEqual(volume_intersection(frame, Box(2, 2, 1)), 0.0)
        self.assertEqual(volume_intersection(Box(2, 2, 2), Pos(5, 0, 0)*Box(2, 2, 2)), 0.0)
        self.assertAlmostEqual(volume_intersection(Box(2, 2, 2), Pos(1, 0, 0)*Box(2, 2, 2)), 4.0)

    def test_clearance_models(self):
        shapes, report = models(include_references=True)
        parts = {f"c4-{side}-{kind}" for side in ("left","right")
                 for kind in ("upper","bottom","lid","power-slider","fit-board")}
        refs = {f"c4-{side}-ref-{kind}" for side in ("left", "right")
                for kind in ("pcb", "battery", "bmp", "sockets", "usb-access",
                             "hatch", "switches", "caps", "top-pins", "power-switch")}
        parts.update(f"c4-left-dpad-{kind}" for kind in ("cap", "face", "press", "dome"))
        parts.add("c4-right-cup")
        refs.update(("c4-left-ref-membrane", "c4-right-ref-ball", "c4-right-ref-fpc-entry"))
        self.assertEqual(set(shapes), parts | refs)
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
            self.assertAlmostEqual(report[side]["size_mm"][2], h, delta=1e-6)
            self.assertAlmostEqual(shapes[f"c4-{side}-bottom"].bounding_box().min.Z, 0)
            upper = shapes[f"c4-{side}-upper"]
            bottom = shapes[f"c4-{side}-bottom"]
            # Compare the complete floor silhouette to the CAD profile, including all five arcs.
            base = Face(bottom.faces().sort_by(Axis.Z)[0].outer_wire())
            self.assertAlmostEqual(base.area, report[side]["exact_cad_outer_area_mm2"], places=4)
            self.assertAlmostEqual(bottom.bounding_box().size.X, upper.bounding_box().size.X, places=4)
            self.assertAlmostEqual(bottom.bounding_box().size.Y, upper.bounding_box().size.Y, places=4)
            arcs = base.edges().filter_by(GeomType.CIRCLE)
            self.assertEqual(sorted(round(e.radius, 5) for e in arcs), [16]*4 + [42])
            self.assertAlmostEqual(upper.bounding_box().size.Z, 17.2, places=5)
            self.assertAlmostEqual(report[side]["size_mm"][0], 156.8858, places=4)
            self.assertAlmostEqual(report[side]["size_mm"][1], 125.02026, places=4)
            # The top rim offsets each of the five tangent arcs by 1.2 mm.
            rim = upper.faces().sort_by(Axis.Z)[-1].outer_wire()
            self.assertEqual(len(rim.edges().filter_by(GeomType.LINE)), 5)
            radii = sorted(round(e.radius, 5) for e in rim.edges().filter_by(GeomType.CIRCLE))
            self.assertEqual(radii, [14.8]*4 + [40.8])
            self.assertEqual(report["outer_corner_radius_mm"], 16)
            self.assertEqual(report["front_center_radius_mm"], 42)
            self.assertTrue(report[side]["placement"]["nominal_clearance_pass"])
            switch = shapes[f"c4-{side}-ref-power-switch"]
            self.assertAlmostEqual(volume_intersection(switch, shapes[f"c4-{side}-bottom"]), 0)
            x = report["mechanical_trial"]["power_switch_x_mm"]
            x = x if side == "right" else axis-x
            slide = shapes[f"c4-{side}-power-slider"]
            d = report["mechanical_trial"]["power_slider"]
            center = Pos(X=-d["lever_throw_mm"]/2)*slide
            self.assertAlmostEqual(center.bounding_box().center().X, x, places=5)
            self.assertAlmostEqual(slide.bounding_box().min.Z, floor_z, places=5)
            self.assertAlmostEqual(slide.bounding_box().max.Y - upper.bounding_box().max.Y,
                                   d["projection_mm"], places=5)
            # Each fork face must pick up the lever after the designed free play.
            play = (d["fork_slot_mm"] - d["lever_width_mm"])/2
            self.assertGreater(play, 0)
            self.assertLess(play + d["lever_throw_mm"]/2, d["max_offset_mm"])
            for sign in (-1,1):
                self.assertAlmostEqual(volume_intersection(Pos(X=sign*play)*slide, switch), 0)
                self.assertGreater(volume_intersection(Pos(X=sign*(play+.05))*slide, switch), 0)
            # Check both end stops, not just the displayed position. The lip
            # and inner guide retain the plate, the floor closes its entry.
            for dx in (-d["max_offset_mm"],0,d["max_offset_mm"]):
                moved = Pos(X=dx)*center
                for body in (upper, shapes[f"c4-{side}-bottom"], shapes[f"c4-{side}-ref-pcb"]):
                    self.assertAlmostEqual(volume_intersection(moved, body), 0)
                for sign in (-1,1):
                    self.assertGreater(volume_intersection(Pos(Y=sign*.4)*moved, upper),0)
            self.assertGreater(volume_intersection(Pos(Z=-.3)*center,shapes[f"c4-{side}-bottom"]),0)
            for dz in (0,1,2,4,6,8,11,14):
                # Withdraw the slide with the PCB still seated and the floor removed.
                for body in (upper, switch):
                    self.assertAlmostEqual(volume_intersection(Pos(Z=-dz)*slide,body),0)
            self.assertFalse(report[side]["placement"]["cell_removal_verified"])
            self.assertEqual(report[side]["placement"]["top_pin_conflicts"], 0)
            trial = report["mechanical_trial"]
            deck, shell, lid, board = (shapes[f"c4-{side}-{k}"] for k in ("upper", "bottom", "lid", "fit-board"))
            place = report[side]["placement"]
            self.assertAlmostEqual(place["battery_lid_gap_mm"], floor_z+e["battery_insulation_space_mm"]-trial["lid_thickness_mm"])
            self.assertEqual(place["battery_exchange_direction"], "-Z")
            aa = place["aa_hatch"]
            self.assertEqual(aa["pcb_notch_mm"], [63, 19.7])
            self.assertEqual(aa["catch_overlap_mm"], read_yaml(design/"aa-hatch.yaml")["catch_overlap_mm"])
            # The end seats limit axial play. The tabs and latch resist a direct pull.
            gap = trial["lid_side_clearance_mm"]
            for attempt in (Pos(Y=-2*gap), Pos(Z=-2*gap)):
                self.assertGreater(volume_intersection(attempt*lid, shell), 1e-6)
            self.assertGreater(aa["terminal_headroom_upper_mm"], .20)
            self.assertAlmostEqual(aa["terminal_inside_mm"], 56.4)
            self.assertTrue(place["dummy_exchange_sweep_clear"])
            for check in ("terminal_fit_verified", "insulation_verified", "release_force_verified", "print_verified"):
                self.assertFalse(aa[check])
            self.assertEqual(len(shell.solids()), 1)
            self.assertEqual(len(lid.solids()), 1)
            self.assertAlmostEqual(lid.bounding_box().min.Z, 0)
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
            fit = trial["press_fit"]
            self.assertEqual(fit["shaft_mm"], 3.2)
            self.assertEqual(len(fit["centers_xy_mm"]), 4)
            self.assertFalse(report["case_closure"]["retention_force_verified"])
            for i, (x,y) in enumerate(fit["centers_xy_mm"]):
                x = x if side=="right" else axis-x
                z = h-report["plate_mm"]-fit["usb_seat_below_deck_mm"] if i==0 else floor_z
                shaft = fit["shaft_mm"]
                length = fit["insertion_mm"]-fit["tip_chamfer_mm"]
                pin = box_at(x,y,shaft,shaft,floor_z,z+length)
                self.assertAlmostEqual(volume_intersection(shell,pin),pin.volume,places=5)
                top = z+fit["depth_mm"]
                bore = box_at(x,y,shaft,shaft,z,top)
                rim = box_at(x,y,shaft+2,shaft+2,z,top+1)
                wall = fillet(rim.edges().filter_by(Axis.Z),1)-bore
                if i != 1:
                    # Stress only the new board cutouts, not the position
                    # of the entire board: .15 registration + .30 geometry.
                    boss = deck & box_at(x,y,shaft+2,shaft+2,pcb_bottom,pcb_top)
                    self.assertGreater(boss.volume, 0)
                    for dx in (-.45,.45):
                        for dy in (-.45,.45):
                            self.assertAlmostEqual(volume_intersection(
                                Pos(dx,dy,0)*boss, shapes[f"c4-{side}-ref-pcb"]), 0)
                self.assertAlmostEqual(volume_intersection(deck,bore),0,places=5)
                self.assertAlmostEqual(volume_intersection(deck,wall),wall.volume,places=5)
                # A nominally aligned post moves in Z; its full-width
                # section must engage both sides of the socket in XY.
                for dx,dy in ((.15,0),(-.15,0),(0,.15),(0,-.15)):
                    self.assertGreater(volume_intersection(Pos(dx,dy,0)*pin,deck),.1)
            self.assertAlmostEqual(volume_intersection(deck,shell),0)
            self.assertAlmostEqual(deck.bounding_box().min.Z, floor_z, delta=1e-6)
            self.assertAlmostEqual(volume_intersection(Pos(0,0,-.6)*shell,deck),0)
            self.assertTrue(place["nominal_electronics_vertical_sweeps_clear"])
            self.assertTrue(place["nominal_vertical_floor_poses_clear"])
            access = shapes[f"c4-{side}-ref-hatch"]
            self.assertAlmostEqual(access.bounding_box().min.Z, 0)
            self.assertAlmostEqual(access.bounding_box().max.Z, floor_z)
            self.assertAlmostEqual(volume_intersection(access,shell),0)
            # The full cell opening projects onto a continuous top deck.
            top_patch = Pos(0,0,h-floor_z)*access
            self.assertAlmostEqual(volume_intersection(top_patch,deck),top_patch.volume, places=4)
            # Sample both long walls at a solid section, away from the three catches.
            at = access.center()
            t = trial["lid_thickness_mm"]
            for sign in (-1, 1):
                x = at.X+sign*(e["battery_opening_mm"][1]+t)/2
                wall = box_at(x, -at.Y+e["battery_cell_mm"][0]/4, t, t,
                              floor_z+trial["bottom_wall_gap_mm"], h-report["plate_mm"])
                self.assertAlmostEqual(volume_intersection(deck, wall), wall.volume, places=5)
                self.assertAlmostEqual(volume_intersection(shell, wall), 0)
            # A seated lid covers the opening and cannot simply fall straight out.
            self.assertAlmostEqual(volume_intersection(lid,access), access.volume, places=4)
            self.assertGreater(volume_intersection(Pos(0,0,-.6)*lid,shell), .01)
            self.assertEqual(report[side]["bottom_area_mm2"], report[side]["outer_area_mm2"])
            self.assertGreater(report[side]["outer_area_mm2"], plan["outer"].area)
            self.assertAlmostEqual(report[side]["outer_area_mm2"], report[side]["exact_cad_outer_area_mm2"], delta=.15)
            self.assertGreaterEqual(report["minimum_wall_mm"], dims["wall"]*cos(pi/20)-1e-4)
            x, y = zip(*report[side]["outer_xy_mm"])
            # Check both mirrored ports along the actual insertion axis.
            c = data["electronics"]["controller"]
            yaw = radians(c["angle"] if side == "right" else -c["angle"])
            cx = c["x"] if side == "right" else axis-c["x"]
            recess = Polygon(report[side]["outer_xy_mm"]).intersection(
                LineString([(cx, c["y"]), (cx+35*sin(yaw), c["y"]-35*cos(yaw))])).length
            self.assertGreater(recess, 0)
            self.assertLess(recess, e["usb_access_mm"][1])
            self.assertAlmostEqual(recess-e["usb_receptacle_overhang_mm"], 6.70, delta=.01)
            self.assertEqual(report["usb_corner_radius_mm"], 16)
            self.assertAlmostEqual(max(x)-min(x), report[side]["size_mm"][0], delta=1e-6)
            self.assertAlmostEqual(max(y)-min(y), report[side]["size_mm"][1], delta=1e-6)
            # Long straight runs, not the tessellation of rounded corners.
            outline = report[side]["outer_xy_mm"]
            self.assertTrue(Polygon(outline).is_valid)
            # Probe both ends of each straight run in the same PCB coordinate frame.
            border = Polygon([(x if side == "right" else axis-x, y) for x, y in outline])
            for x in (-20, 90):
                rear = border.intersection(LineString([(x, -10), (x, 0)]))
                self.assertAlmostEqual(rear.bounds[1], -7.69, places=4)
            for y in (10, 90):
                inner = border.intersection(LineString([(-50, y), (-40, y)]))
                self.assertAlmostEqual(inner.bounds[0], -47.80, places=4)
            self.assertEqual(len(shapes[f"c4-{side}-ref-top-pins"].solids()), 26)
            pcb = shapes[f"c4-{side}-ref-pcb"]
            # The limiting USB corner must leave room for both the wall and PCB clearance.
            edge = pcb.faces().sort_by(Axis.Z)[0].outer_wire()
            space = base.outer_wire().distance_to(Pos(Z=-pcb_bottom)*edge)
            self.assertGreaterEqual(space, dims["wall"]+trial["pcb_edge_clearance_mm"]-1e-6)
            # The board and its printed template share the same router arcs:
            # three at AA, five at the posts, plus two at the sensor window
            # and six at the three right cup-mount reliefs.
            r = trial["pcb_cut_radius_mm"]
            for part in (pcb, board):
                arcs = [edge for edge in part.edges() if edge.geom_type == GeomType.CIRCLE
                        and abs(edge.radius-r) < 1e-6 and abs(edge.center().Z-pcb_top) < 1e-6]
                self.assertEqual(len(arcs), 8 if side == "left" else 16)
            cell = shapes[f"c4-{side}-ref-battery"]
            self.assertAlmostEqual(volume_intersection(cell,pcb),0)
            self.assertAlmostEqual(volume_intersection(cell,shapes[f"c4-{side}-bottom"]),0)
            self.assertAlmostEqual(volume_intersection(cell,lid),0)
            usb = shapes[f"c4-{side}-ref-usb-access"]
            self.assertAlmostEqual(usb.center().Z, 8.9)
            self.assertAlmostEqual(usb.center().Y, -c["y"])
            self.assertAlmostEqual(usb.bounding_box().size.Y, 13)
            self.assertAlmostEqual(usb.bounding_box().size.Z, 8)
            self.assertGreater(place["usb_opening_volume_mm3"], 13*8*dims["wall"])
            # The old 15 x 10 mm flare must now hit material. Check both sides
            # through the full shell thickness, including the curved rear corner.
            spec = trial["upper_shell"]
            width, height, radius = spec["usb_opening_mm"]
            sign = -1 if side == "right" else 1
            bounds = upper.bounding_box()
            wall_x = bounds.min.X if side == "right" else bounds.max.X
            station = Pos(wall_x-sign*2, usb.center().Y, usb.center().Z)
            tail = station*Box(12,12.35,6.5)
            self.assertAlmostEqual(volume_intersection(tail, upper),0)
            self.assertGreaterEqual(tail.distance_to(upper),.20)
            self.assertGreater(volume_intersection(station*Box(.1,15,10), upper),0)
            throat = station*Box(.1,width,height)
            self.assertGreater(volume_intersection(throat, upper),0)
            rounded = fillet(throat.edges().filter_by(Axis.X),radius)
            self.assertAlmostEqual(volume_intersection(rounded, upper),0)
            for dw,dh in ((.1,0),(0,.1)):
                limit = station*Box(.1,width+dw,height+dh)
                self.assertGreater(volume_intersection(fillet(limit.edges().filter_by(Axis.X),radius), upper),0)
            # The board edge is flush with the mouth. Keep the PCB collision check
            # sensitive even to a small shift of the plug body into the case.
            inward = .2 if side == "right" else -.2
            self.assertGreater(volume_intersection(Pos(X=inward)*usb, pcb), 0)
            for kind in ("bottom", "upper", "lid", "ref-pcb", "ref-caps", "ref-power-switch"):
                self.assertAlmostEqual(volume_intersection(usb, shapes[f"c4-{side}-{kind}"]), 0)
        # The outer part of the circular lip has continuous top material. A
        # cylindrical probe samples the whole circumference, not just four rays.
        cup = report["trackball_cup"]
        ball = shapes["c4-right-ref-ball"].center()
        r = cup["circular_top_radius_mm"]
        shell = shapes["c4-right-upper"]
        bowl = shapes["c4-right-cup"]
        self.assertEqual(len(bowl.solids()), 1)
        self.assertAlmostEqual(volume_intersection(shell,bowl),0)
        self.assertAlmostEqual(volume_intersection(bowl,shapes["c4-right-fit-board"]),0)
        mount = cup["mount"]
        self.assertEqual(mount["type"], "blind square press fit")
        self.assertEqual(len(mount["centres_xy_mm"]),3)
        self.assertEqual(mount["angles_deg"],[85,210,330])
        fit = trial["press_fit"]
        for name in ("shaft_mm","insertion_mm","depth_mm"):
            self.assertEqual(mount[name],fit[name])
        shaft, length, depth = (fit[k] for k in ("shaft_mm","insertion_mm","depth_mm"))
        lead = fit["tip_chamfer_mm"]
        seat = mount["seat_z_mm"]
        for angle,(x,y) in zip(mount["angles_deg"],mount["centres_xy_mm"]):
            loc = Pos(x,y,0)*Rot(Z=angle)
            # Verify the actual straight shaft, full root, and free space
            # beyond the tip, not only the reported nominal dimensions.
            for lo,hi in ((seat-lead,seat),(seat,seat+length-lead)):
                probe = loc*Pos(Z=(lo+hi)/2)*Box(shaft,shaft,hi-lo)
                self.assertAlmostEqual(volume_intersection(bowl,probe),probe.volume,places=5)
            probe = loc*Pos(Z=seat+(length+depth)/2)*Box(shaft,shaft,depth-length)
            self.assertAlmostEqual(volume_intersection(shell,probe),0,places=6)
            self.assertAlmostEqual(volume_intersection(bowl,probe),0,places=6)
        self.assertGreater(mount["bridge_added_mm3"],0)
        self.assertGreater(mount["side_fill_added_mm3"],0)
        self.assertFalse(mount["retention_force_verified"])
        self.assertFalse(mount["rotation_retention_verified"])
        self.assertTrue(mount["nominal_vertical_exit_poses_clear"])
        self.assertGreaterEqual(mount["roof_remaining_mm"],case["prototype_plate"]["min_web_mm"])
        deck = (shell + bowl).clean()
        center = Pos(ball.X,ball.Y,h-.05)
        aperture = center*Cylinder(r,.1)
        ring = center*(Cylinder(r+.8,.1)-Cylinder(r,.2))
        self.assertAlmostEqual(volume_intersection(aperture,deck),0)
        self.assertAlmostEqual(volume_intersection(ring,deck),ring.volume,places=4)
        self.assertTrue(cup["upward_ball_path_clear"] and cup["lower_sensor_service_path_clear"])
        self.assertEqual(cup["support_seats"],3)
        # Preserve the optical field in the nominal assembled position;
        # actual cup retention is a separate physical check.
        orbit = read_yaml(design/"orbit40-test.yaml")
        g = geometry(orbit, dims)
        for sx, sy in seats(g):
            probe = Pos(ball.X+sx, ball.Y+sy, (h+g["contact_z"])/2)*Cylinder(g["bearing"],h-g["contact_z"])
            self.assertAlmostEqual(volume_intersection(probe, deck),0)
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
        # Keep the full sensor optical margin even with the cover off.
        for shift in (.65, optical.min.Y-blank.bounding_box().min.Y):
            self.assertAlmostEqual(volume_intersection(pose*Pos(0,-shift,0)*beam,deck),0)
        self.assertGreater(volume_intersection(pose*Pos(0,.1,0)*lens,deck),.001)
        self.assertGreaterEqual(cup["bowl_minimum_nominal_wall_mm"], case["prototype_plate"]["min_web_mm"]-1e-6)
        self.assertGreaterEqual(cup["bowl_minimum_floor_mm"], case["prototype_plate"]["min_web_mm"])
        self.assertLessEqual(cup["wall_run_per_rise"],1)
        fpc = shapes["c4-right-ref-fpc-entry"]
        self.assertAlmostEqual(fpc.bounding_box().max.Z, pcb_bottom, places=5)
        self.assertAlmostEqual(fpc.bounding_box().min.Z, pcb_bottom-trial["fpc_connector_service_mm"][3], places=5)
        for kind in ("bottom","upper","cup","ref-pcb","ref-switches","ref-top-pins","ref-ball"):
            self.assertAlmostEqual(volume_intersection(fpc, shapes[f"c4-right-{kind}"]), 0)
        dp = next(p for p in data["candidate"]["parts"] if p["kind"] == "dpad")
        dd = read_yaml(design/"dpad-test.yaml")
        cap, face = shapes["c4-left-dpad-cap"], shapes["c4-left-dpad-face"]
        self.assertAlmostEqual(cap.bounding_box().size.X, dd["cap_diameter_mm"], places=5)
        self.assertAlmostEqual(face.bounding_box().max.Z, h+dpad_projection(dd), places=5)
        self.assertAlmostEqual(volume_intersection(cap, shapes["c4-left-upper"]), 0)
        motion = report["dpad"]
        self.assertTrue(motion["geometric_capture"])
        dome, press = (shapes[f"c4-left-dpad-{kind}"] for kind in ("dome", "press"))
        self.assertAlmostEqual(volume_intersection(press, dome), 0)
        self.assertGreater(volume_intersection(Pos(Z=.5)*press, dome), 1e-6)
        self.assertAlmostEqual(motion["dome_seat_z_mm"], h)
        self.assertAlmostEqual(motion["sample_tilt_deg"], 7)
        self.assertAlmostEqual(motion["sample_offset_mm"], .15)
        self.assertGreater(motion["min_keycap_clearance_bound_mm"], 0)
        self.assertTrue(motion["nominal_membrane_body_downward_exit_clear"])
        self.assertAlmostEqual(motion["nominal_foot_height_above_pcb_mm"], 3.6)
        self.assertAlmostEqual(motion["nominal_rubber_preload_mm"], .4)
        self.assertAlmostEqual(motion["contact_plane_z_mm"], pcb_top)
        self.assertFalse(motion["physical_fit_verified"])
        self.assertFalse(motion["electrical_verified"])
        bore = Pos(dp["x"], -dp["y"], h/2)*Cylinder(1, h)
        self.assertAlmostEqual(volume_intersection(bore, shapes["c4-left-upper"]), 0)
        self.assertGreater(volume_intersection(bore, shapes["c4-left-fit-board"]), 0)
        self.assertGreater(volume_intersection(bore, shapes["c4-left-ref-pcb"]), 0)
        centers = report["dpad"]["contact_centers_xy_mm"]
        self.assertEqual(set(centers), {"up", "down", "left", "right"})
        for side, count in (("left", 4), ("right", 3)):
            supports = [Polygon(ring) for ring in report[side]["placement"]["pcb_supports_xy_mm"]]
            self.assertEqual(len(supports), count)
            self.assertTrue(all(s.is_valid and s.area > 0 for s in supports))
            if side == "left":
                # All four contact centres share the same cross-shaped support.
                self.assertTrue(any(all(s.contains(Point(x, y)) for x, y in centers.values()) for s in supports))
        for x, y in centers.values():
            land = Pos(x, -y, (pcb_top+pcb_bottom)/2)*Cylinder(dd["foot_diameter_mm"]/2, pcb_top-pcb_bottom)
            self.assertAlmostEqual(volume_intersection(land, shapes["c4-left-ref-pcb"]), land.volume)
        # HW-004: verify the separate PALM envelopes at the common key height.
        for side, width in (("left", 27.525), ("right", 41.8125)):
            p = next(p for p in data["candidate"]["parts"] if p["side"] == side and p["kind"] == "palm")
            caps = shapes[f"c4-{side}-ref-caps"].solids()
            cap = next(c for c in caps if abs(c.center().X-p["x"]) < 1e-6 and abs(c.center().Y+p["y"]) < 1e-6)
            self.assertAlmostEqual(cap.bounding_box().size.X, width)
            self.assertAlmostEqual(cap.bounding_box().size.Y, 18)
            self.assertAlmostEqual(cap.bounding_box().max.Z, h+dims["key"])
        self.assertLessEqual(shapes["c4-right-bottom"].bounding_box().max.Z, h-.5+1e-6)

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
        next(p for p in data["candidate"]["parts"] if p["kind"] == "ball")["y"] -= 1
        with self.assertRaisesRegex(ValueError, "upper shell meets fpc-entry"):
            models(shape=data)

    def test_sensor_window_rejects_straight_fpc_path(self):
        data = default_shape(ROOT/"design")
        next(p for p in data["candidate"]["parts"] if p["kind"] == "ball")["y"] += 5
        with self.assertRaisesRegex(ValueError, "FPC straight entry"):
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
        # Do not round away required support if the radius is too large.
        case["mechanical_trial"]["outer_corner_radius_mm"] = 20
        fallback = case_plan(parts, axis, dims, e, case)
        self.assertEqual(fallback["inner_radius_mm"], 0)
        self.assertTrue(fallback["outer"].equals(sharp["outer"]))

    def test_battery_notch_requires_printable_fit_board_web(self):
        data = default_shape(ROOT/"design")
        data["electronics"]["battery"]["y"] = 51.52
        # The 15.6 mm MX envelope clears, but the 16 mm template hole
        # leaves just 0.991 mm next to the notch.
        with self.assertRaisesRegex(ValueError, "insufficient fit-board web at battery notch"):
            models(shape=data)

    def test_battery_expands_case(self):
        design = ROOT/"design"
        data = default_shape(design)
        case = read_yaml(design/"case.yaml")
        spec = read_yaml(design/"electronics.yaml")["c4_placement"]
        baseline = case_plan(validate_shape(data, design)[0], case["mirror_axis_mm"],
                             data["dimensions"], {**spec, **electronics_placement(data)}, case)["outer"]
        data["electronics"]["battery"]["x"] -= 2
        parts, _ = validate_shape(data, design)
        expanded = case_plan(parts, case["mirror_axis_mm"], data["dimensions"],
                             {**spec, **electronics_placement(data)}, case)["outer"]
        self.assertGreater(expanded.area, baseline.area)
        self.assertLess(expanded.bounds[0], baseline.bounds[0])
        # Both the fixed tabs and the tray meet the side wall. The lid is checked first.
        with self.assertRaisesRegex(ValueError, "AA lid meets component"):
            models(shape=data)
        data["electronics"]["controller"]["x"] -= 100
        with self.assertRaisesRegex(ValueError, "printer build volume"):
            case_plan(parts, case["mirror_axis_mm"], data["dimensions"],
                      {**spec, **electronics_placement(data)}, case)

    def test_edited_shape(self):
        data = default_shape(ROOT/"design")
        key = next(p for p in data["candidate"]["parts"] if p["id"] == "L_C2_R2")
        for p in data["candidate"]["parts"]:
            if p["pair"] == key["pair"]:
                p["y"] += .2
        data["electronics"]["battery"]["x"] += .2
        data["electronics"]["controller"]["y"] += .2
        data["electronics"]["controller"]["angle"] += .1
        data["electronics"]["controller"]["header_gap"] += .2
        # Test height and placement edits together in the same assembly.
        data["dimensions"]["height"] += 1
        shapes, taller = models(shape=data, include_references=True)
        axis = read_yaml(ROOT/"design/case.yaml")["mirror_axis_mm"]
        x = data["electronics"]["battery"]["x"]
        for side, x in (("right", x), ("left", axis-x)):
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-usb-access"].center().Z, 8.9+1-.2)
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-battery"].center().X, x, places=5)
            self.assertAlmostEqual(shapes[f"c4-{side}-ref-hatch"].center().X, x, places=5)
            pins = shapes[f"c4-{side}-ref-top-pins"].solids()
            self.assertAlmostEqual(sum(p.center().Y for p in pins)/26,
                                   -(data["electronics"]["controller"]["y"]+16.52*cos(radians(data["electronics"]["controller"]["angle"]))), delta=.001)
        switches = shapes["c4-left-ref-switches"].solids()
        centers = [(s.center().X, -s.center().Y) for s in switches]
        self.assertTrue(any(abs(x-key["x"]) < 1e-6 and abs(y-key["y"]) < 1e-6 for x, y in centers))
        self.assertNotIn("front_center_radius_mm", taller)
        self.assertAlmostEqual(taller["case_height_mm"], data["dimensions"]["height"])
        self.assertAlmostEqual(volume_intersection(shapes["c4-right-cup"],
                                                  shapes["c4-right-bottom"]), 0)
        self.assertGreater(taller["trackball_cup"]["mount"]["bridge_added_mm3"], 0)
        self.assertGreater(taller["trackball_cup"]["mount"]["side_fill_added_mm3"], 0)
        data["dimensions"]["height"] = 15
        with self.assertRaises(ValueError):
            models(shape=data)
