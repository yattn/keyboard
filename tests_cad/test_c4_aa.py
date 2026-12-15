import unittest
from math import hypot, sqrt
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import yaml
from build123d import Cylinder, Plane, Pos, Rot

from scripts.aa_contact_trial import dummy as aa_dummy
from scripts.aa_hatch import models
from scripts.c4_aa import install, placed
from scripts.c4_hardseat_trial import XY_SAMPLE, poses
from scripts.c4_latch import block, removal_poses
from scripts.candidate import (default_shape, electronics_placement, manual_outlines,
                               shape_dimensions, validate_shape)
from scripts.case_outline import case_plan
from scripts.layout import ROOT, read_yaml
from scripts.plate import empty, volume_intersection


class IntegratedAATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        cls.parts, cls.report = models(design)
        cls.e = read_yaml(design/"electronics.yaml")["c4_placement"]
        cls.c = read_yaml(design/"aa-contact-test.yaml")
        cls.floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
        cls.h = default_shape(design)["dimensions"]["height"]
        cls.pcb_top = cls.h-cls.e["pcb_top_below_plate_mm"]
        cls.pcb_bottom = cls.pcb_top-cls.e["pcb_thickness_mm"]

    def test_lid_clearance_and_open_rear_channels(self):
        frame, lid = self.parts["frame"], self.parts["lid"]
        r = self.report
        self.assertFalse(r["terminal_fit_verified"] or r["insulation_verified"])
        self.assertEqual(r["opening_mm"], self.e["battery_opening_mm"])
        self.assertGreater(r["pcb_notch_mm"][0], self.c["inside_mm"]+2*self.c["panel_mm"])
        a, slot = self.c["inside_mm"]/2, self.c["guide_mm"]/2
        b = a+self.c["panel_mm"]
        end = self.e["battery_hatch_mm"][0]/2
        terminals = self.parts["terminals"]
        empty(terminals, lid, "terminal space meets lid")
        empty(terminals, frame, "terminal space meets panel")
        x = lid.bounding_box().min.X-read_yaml(ROOT/"design"/"aa-hatch.yaml")["seat_gap_mm"]
        nail = block(x-2*self.floor, x, -3*self.floor, 3*self.floor, 0, 2*self.floor)
        self.assertAlmostEqual(volume_intersection(nail, self.parts["service"]), nail.volume)
        bridge = r["terminal_bridge_z_mm"]
        for sign, kind in ((-1, "spring"), (1, "button")):
            top = r["terminal_seat_z_mm"][kind]
            low = top-self.c[kind+"_depth_mm"]
            self.assertGreaterEqual(low-lid.bounding_box().max.Z+1e-6,
                                    self.e["battery_insulation_space_mm"])
            wall = block(*sorted((sign*a, sign*b)), -slot, slot, bridge, top)
            rear = block(*sorted((sign*b, sign*end)), -slot, slot, low, self.h)
            self.assertAlmostEqual(volume_intersection(frame, wall), wall.volume)
            self.assertAlmostEqual(volume_intersection(frame, rear), 0)
            fold = top+self.c[kind+"_sheet_mm"]
            self.assertAlmostEqual(r["terminal_fold_top_z_mm"][kind], fold)
            for lo, hi, z0, z1 in ((a, end, top, fold), (b, end, low, top)):
                space = block(*sorted((sign*lo, sign*hi)), -slot, slot, z0, z1)
                self.assertAlmostEqual(volume_intersection(terminals, space), space.volume)
        # Only two short, anchored bridges beyond 45 degrees, one per end.
        roofs = [f for f in frame.faces() if f.normal_at().Z < -1/sqrt(2)-1e-6
                 and f.bounding_box().min.Z > 1e-6]
        self.assertEqual(len(roofs), 2)
        for roof in roofs:
            self.assertAlmostEqual(roof.area, 2*slot*self.c["panel_mm"])
            self.assertAlmostEqual(roof.bounding_box().min.Z, bridge)

    def test_dummy_seats_between_integrated_walls(self):
        cell = aa_dummy(ROOT/"design")
        length, diameter = self.e["battery_cell_mm"]
        self.assertAlmostEqual(cell.bounding_box().min.Z, 0)
        self.assertEqual(tuple(round(v, 5) for v in cell.bounding_box().size),
                         (diameter, diameter, length))
        axis = self.floor+self.e["battery_insulation_space_mm"]+diameter/2
        seated = Pos(-length/2, 0, axis)*Rot(Y=90)*cell
        frame = self.parts["frame"]
        # Bare end walls, not spring compression or electrical contact.
        gap = (self.c["inside_mm"]-length)/2
        for sign in (-1, 1):
            self.assertAlmostEqual(volume_intersection(Pos(X=sign*gap)*seated, frame), 0)
            self.assertGreater(volume_intersection(Pos(X=sign*(gap+.1))*seated, frame), 0)

    def test_short_hook_withdrawal_at_board_notch(self):
        # Test only the trial motion against the nominal AA and board. Passing this check
        # does not enable the unqualified hooks on the standard shell.
        design = ROOT/"design"
        data = default_shape(design)
        case = read_yaml(design/"case.yaml")
        e = {**self.e, **electronics_placement(data)}
        axis = case["mirror_axis_mm"]
        dims = shape_dimensions(data["dimensions"], design)
        plan = case_plan(validate_shape(data, design)[0], axis, dims, e, case, manual_outlines(data))
        p = e["battery"]
        self.assertEqual(p["angle"], 90)
        length, width = self.report["pcb_notch_mm"]
        # Sweep the full height of *both* end walls and terminal envelopes
        # through the notch, including extrema between the sampled Z drops.
        # The rim, lid and anti-roll ribs never reach the PCB underside.
        gap = case["mechanical_trial"]["pcb_edge_clearance_mm"]
        tall = self.parts["frame"] & block(-length, length, -width, width,
                                           self.pcb_bottom-gap, self.h)
        for side, sign in (("right", 1), ("left", -1)):
            motion = dict(pivot=sign*(plan["outer"].bounds[0]-p["x"]), sign=sign, z=self.floor)
            walls = placed([tall, self.parts["terminals"]], side, Rot(Z=-sign*p["angle"]))
            for pose, _ in poses(motion):
                bb = (pose*walls).bounding_box()
                # Include the coupon registration offset, then stress the
                # remaining play by a combined 0.30 mm FDM + PCB edge error.
                # Enclose the offset box in the rounded opening, including
                # the near corner at the end of the inclined withdrawal.
                r = case["mechanical_trial"]["pcb_cut_radius_mm"]
                dx = width/2 - max(bb.max.X, -bb.min.X) - XY_SAMPLE - .30
                dy = length/2 - max(bb.max.Y, -bb.min.Y) - XY_SAMPLE - .30
                self.assertLess(hypot(max(0, r-dx), max(0, r-dy)), r, side)

    def test_excluded_terminal_fits(self):
        # Keystone 289+228 layout Fig. 3 and drawing 289 Rev. A.
        self.assertAlmostEqual(self.report["terminal_inside_upper_mm"], 56.4)
        with TemporaryDirectory() as tmp:
            design = Path(tmp)/"design"
            copytree(ROOT/"design", design)
            for change, error in (
                    ({"max_width_mm": 9.52 - .13}, "clearance across the rear guide"),
                    ({"inside_mm": 56.9}, "too little space behind contacts"),
                    ({"inside_mm": self.report["opening_mm"][0]}, "invalid integrated AA seat"),
                    ({"panel_mm": 1.5}, "invalid integrated AA seat"),
                    ({"panel_mm": 1.8}, "invalid integrated AA seat")):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, error):
                    (design/"aa-contact-test.yaml").write_text(yaml.safe_dump({**self.c, **change}))
                    models(design)

    def test_mirrored_bottom_and_board_release(self):
        # Local section in the battery coordinates used on the right and left.
        # The full generation also checks the actual outline, USB and supports.
        length, diameter = self.e["battery_cell_mm"]
        width, height = self.e["battery_opening_mm"]
        outside = block(-20, 20, -41, 41, 0, self.h)
        floor = block(-20, 20, -41, 41, 0, self.floor)
        axis = self.floor+self.e["battery_insulation_space_mm"]+diameter/2
        dummy = Pos(0,0,axis)*Rot(X=90)*Cylinder(diameter/2,length)
        sweep = block(-height/2, height/2, -width/2, width/2, -diameter, axis+diameter/2)
        pcb = block(-20, 20, -41, 41, self.pcb_bottom, self.pcb_top)
        nw, nh = self.report["pcb_notch_mm"]
        relieved = pcb-block(-nh/2, nh/2, -nw/2, nw/2, 0, self.h)
        # The separate sensor model shares base material with the floor;
        # its base isn't a collision unless it touches an actual AA feature.
        common_base = block(12, 15, 0, 5, 0, self.floor)
        obstruction = block(-1, 1, 27.1, 28.5, self.pcb_bottom, self.pcb_top)
        for side, sign in (("right", 1), ("left", -1)):
            pose = Rot(Z=-90*sign)
            with self.assertRaisesRegex(ValueError, "AA tray meets"):
                install(self.parts, self.report, side, pose, self.floor,
                        outside, floor, dummy, sweep, [obstruction])
            bottom, lid, _ = install(self.parts, self.report, side, pose, self.floor,
                                     outside, floor, dummy, sweep, [common_base, relieved])
            self.assertTrue(bottom.is_manifold and bottom.is_valid and len(bottom.solids()) == 1)
            self.assertAlmostEqual(volume_intersection(lid, dummy), 0)
            self.assertAlmostEqual(volume_intersection(lid, bottom), 0)
            clear = placed(self.parts["service"], side, pose)
            empty(clear, bottom, "installed hatch travel blocked")
            self.assertGreater(volume_intersection(pcb-sweep, bottom), 0)
            for move, _ in removal_poses({"pivot":-20*sign, "sign":sign, "z":self.floor}):
                empty(move*bottom, relieved, "end walls bind in the board notch")
            if side == "right":
                mirrored = bottom.mirror(Plane.YZ)
            else:
                self.assertAlmostEqual(mirrored.volume, bottom.volume)
                self.assertAlmostEqual(volume_intersection(mirrored, bottom), bottom.volume)
