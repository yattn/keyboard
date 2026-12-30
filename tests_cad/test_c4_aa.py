import unittest
from math import hypot
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import yaml
from build123d import Cylinder, Edge, Plane, Pos, Rot

from scripts.aa_contact_trial import dummy as aa_dummy
from scripts.aa_hatch import models
from scripts.c4_aa import install, placed, wired_pair
from scripts.candidate import default_shape
from scripts.layout import ROOT, read_yaml
from scripts.plate import block, empty, volume_intersection


class IntegratedAATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        cls.parts, cls.report = models(design)
        cls.e = read_yaml(design/"electronics.yaml")["c4_placement"]
        cls.c = read_yaml(design/"aa-contact-test.yaml")
        cls.trial = read_yaml(design/"case.yaml")["mechanical_trial"]
        cls.floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
        cls.h = default_shape(design)["dimensions"]["height"]
        cls.pcb_top = cls.h-cls.e["pcb_top_below_plate_mm"]
        cls.pcb_bottom = cls.pcb_top-cls.e["pcb_thickness_mm"]

    def test_backing_closes_well_and_overlaps_both_walls(self):
        frame, backing = self.parts["frame"], self.parts["backing"]
        width, span = self.e["battery_opening_mm"]
        gap = self.e["battery_insulation_space_mm"]
        top = frame.bounding_box().max.Z
        stock = self.trial["lid_thickness_mm"]
        play = self.trial["bottom_wall_gap_mm"]
        self.assertAlmostEqual(backing.distance_to(frame), play)
        cell = Pos(Z=self.floor+gap+self.e["battery_cell_mm"][1]/2)*Rot(Y=90)*Cylinder(
            self.e["battery_cell_mm"][1]/2, self.e["battery_cell_mm"][0])
        self.assertGreaterEqual(backing.distance_to(cell), gap-1e-6)
        # Each lip hides the joint but clears the floor throughout its downward exit.
        for sign in (-1, 1):
            y = sign*(span/2+stock+play)
            lip = block(-width/2, width/2, *sorted((y, y+sign*stock)), top-stock, top)
            self.assertAlmostEqual(volume_intersection(lip, backing), lip.volume)
        for dz in (0, .5, 1, 2, 3, 5, 8, self.h):
            empty(Pos(Z=-dz)*frame, backing, "AA frame binds in the backing")
        with self.assertRaisesRegex(ValueError, "clearance behind AA"):
            models(ROOT/"design", self.h-.1)

    def test_lid_clearance_and_open_contact_guides(self):
        frame, lid = self.parts["frame"], self.parts["lid"]
        r = self.report
        self.assertFalse(r["terminal_fit_verified"] or r["insulation_verified"])
        self.assertEqual(r["opening_mm"], self.e["battery_opening_mm"])
        self.assertGreater(r["pcb_notch_mm"][0], self.c["inside_mm"]+2*self.c["panel_mm"])
        terminals = self.parts["terminals"]
        empty(terminals, lid, "terminal space meets lid")
        empty(terminals, frame, "terminal space meets panel")
        self.assertAlmostEqual(r["terminal_slot_mm"], .9)
        self.assertAlmostEqual(r["terminal_nominal_spring_length_mm"], 4.4)
        # Only the central clip reaches terminal height. Check the actual solids.
        self.assertGreater(terminals.distance_to(lid), .25)
        guides = self.parts["guides"]
        for step in range(36):
            empty(Pos(Z=-step*.5)*terminals, guides, "wired terminals bind in upper slot")
            empty(Pos(Z=step*.5)*terminals, frame, "AA terminal insertion binds")
        self.assertGreater(volume_intersection(Pos(Z=.25)*terminals, guides), 0)
        self.assertGreater(volume_intersection(Pos(Z=-.25)*terminals, frame), 0)
        self.assertGreater(volume_intersection(Pos(X=.25)*terminals, guides), 0)
        self.assertGreater(volume_intersection(Pos(X=-.25)*terminals, guides), 0)
        self.assertAlmostEqual(volume_intersection(lid, self.parts["service"]), lid.volume)

    def test_taper_and_short_tab_guides_on_both_contacts(self):
        for bare, grip in ((False, .68), (True, .28)):
            parts, report = models(ROOT/"design", bare_contacts=bare)
            self.assertEqual(report["terminal_bare_fit"], bare)
            self.assertAlmostEqual(report["terminal_grip_mm"], grip)
            self.assertFalse(report["terminal_fit_verified"] or report["insulation_verified"])
            self.assertEqual(len(parts["guides"].solids()), 2)
            for guide in parts["guides"].solids():
                if guide.center().X < 0:
                    guide = guide.mirror(Plane.YZ)
                # Cross the flat edge at the entrance, mid-taper and both ends of the land.
                for z, width in ((4.1, .90), (10, (.90+grip)/2), (15.9, grip), (16.5, grip)):
                    cut = guide & Edge.make_line((26, -5.5, z), (30, -5.5, z))
                    _, left, right, _ = sorted(v.X for v in cut.vertices())
                    self.assertAlmostEqual((left+right)/2, 28.05)
                    self.assertAlmostEqual(right-left, width)
                # The free guide starts at plate center and joins the shoulder above the tab.
                tip = guide & block(26, 30, 4.9, 10, 6, 13)
                self.assertAlmostEqual(tip.bounding_box().min.Z, 10.1)
                self.assertAlmostEqual(tip.bounding_box().size.X, .8)
                self.assertAlmostEqual(tip.bounding_box().size.Y, 3.2)
                self.assertAlmostEqual(report["terminal_guide_free_length_mm"], 3.317142)
            for dz in (0, .5, 1, 2, 4, 8, 12):
                empty(Pos(Z=-dz)*parts["terminals"], parts["guides"], "AA terminal binds")

    def test_taller_deck_preserves_bare_plate_grip(self):
        parts, _ = models(ROOT/"design", self.h+2, bare_contacts=True)
        cut = parts["guides"] & Edge.make_line((26, -5.5, 16), (30, -5.5, 16))
        _, left, right, _ = sorted(v.X for v in cut.vertices())
        self.assertAlmostEqual(right-left, .28)

    def test_dummy_on_positive_contact_clears_lid(self):
        cell = aa_dummy(ROOT/"design")
        length, diameter = self.e["battery_cell_mm"]
        self.assertAlmostEqual(cell.bounding_box().min.Z, 0)
        self.assertEqual(tuple(round(v, 5) for v in cell.bounding_box().size),
                         (diameter, diameter, length))
        tip = max(cell.faces(), key=lambda f: f.center().Z)
        self.assertAlmostEqual(tip.bounding_box().size.X, self.e["battery_button_mm"][1])
        gap = self.e["battery_insulation_space_mm"]
        axis = self.floor+gap+diameter/2
        contact = self.c["inside_mm"]/2-self.c["button_projection_mm"]
        play = self.c["slot_play_mm"]
        fit = self.trial["lid_side_clearance_mm"]
        for dx in (-play, 0, play):
            seated = Pos(contact+dx-length, 0, axis)*Rot(Y=90)*cell
            for key in ("guides", "frame"):
                empty(seated, self.parts[key], "seated dummy meets AA support")
            for shift in (-fit, 0, fit):
                lid = Pos(X=shift)*self.parts["lid"]
                self.assertGreaterEqual(seated.distance_to(lid), gap-1e-6)

    def test_full_cylinder_clears_opening_and_stops_at_guides(self):
        length, diameter = self.e["battery_cell_mm"]
        axis = self.floor+self.e["battery_insulation_space_mm"]+diameter/2
        seated = Pos(Z=axis)*Rot(Y=90)*Cylinder(diameter/2, length)
        frame = self.parts["guides"]
        # Keep the full existing removal opening.
        gap = (self.e["battery_opening_mm"][0]-length)/2
        stop = self.report["terminal_guide_front_x_mm"]-length/2
        for sign in (-1, 1):
            self.assertAlmostEqual(volume_intersection(Pos(X=sign*gap)*seated, frame), 0)
            self.assertGreater(volume_intersection(Pos(X=sign*(stop+.2))*seated, frame), 0)

    def test_wire_pads_follow_the_cell_and_keep_polarity(self):
        pcb = block(-40, 40, -40, 40, self.pcb_bottom, self.pcb_top)
        x, y = self.c["wire_pad_x_mm"], self.c["wire_pad_y_mm"]
        for side, sign in (("right", 1), ("left", -1)):
            pose = Pos(1, -2, 0)*Rot(Z=-90*sign)
            leads, data = wired_pair(self.c, side, pose, pcb, self.pcb_bottom, self.pcb_top)
            self.assertEqual(data["pads_xy_mm"], [[1+sign*y, 2+x], [1+sign*y, 2-x]])
            for name in ("guides", "frame", "lid"):
                empty(leads, placed(self.parts[name], side, pose), f"lead meets {name}")
        with self.assertRaisesRegex(ValueError, "wire pad outside PCB"):
            wired_pair(self.c, "right", Pos(20, 0, 0), pcb, self.pcb_bottom, self.pcb_top)

    def test_excluded_terminal_fits(self):
        # Existing frame length and lid motion remain hard bounds.
        self.assertAlmostEqual(self.report["terminal_inside_upper_mm"], 56.4)
        with TemporaryDirectory() as tmp:
            design = Path(tmp)/"design"
            copytree(ROOT/"design", design)
            for change, error in (
                    ({"plate_width_mm": 14}, "clearance above moving lid"),
                    ({"inside_mm": 56.9}, "too little space behind contacts"),
                    ({"spring_free_mm": 3.0}, "AA spring"),
                    ({"spring_free_mm": 4.4}, "AA spring"),
                    ({"button_projection_mm": 5.9}, "AA spring"),
                    ({"button_projection_mm": 6.5}, "AA spring"),
                    ({"inside_mm": self.report["opening_mm"][0]}, "invalid integrated AA seat"),
                    ({"sheet_mm": 1.0}, "invalid integrated AA seat"),
                    ({"slot_press_mm": .30}, "invalid AA slot taper"),
                    ({"slot_taper_mm": 13}, "invalid AA slot taper"),
                    ({"guide_width_mm": 5}, "invalid AA contact guide envelope"),
                    ({"panel_mm": 1.8}, "too little space behind contacts")):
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
        common_base = block(12, 15, 6, 11, 0, self.floor)
        at_button = block(12, 15, 0, 5, 0, self.floor)
        obstruction = block(-1, 1, 28.6, 29.7, self.pcb_bottom, self.pcb_top)
        for side, sign in (("right", 1), ("left", -1)):
            pose = Rot(Z=-90*sign)
            with self.assertRaisesRegex(ValueError, "AA tray meets"):
                install(self.parts, self.report, side, pose, self.floor,
                        outside, floor, dummy, sweep, [obstruction])
            with self.assertRaisesRegex(ValueError, "AA lid meets component"):
                install(self.parts, self.report, side, pose, self.floor,
                        outside, floor, dummy, sweep, [placed(at_button, side, Pos())])
            bottom, lid, _ = install(self.parts, self.report, side, pose, self.floor,
                                     outside, floor, dummy, sweep, [placed(common_base, side, Pos()), relieved])
            self.assertTrue(bottom.is_manifold and bottom.is_valid and len(bottom.solids()) == 1)
            self.assertAlmostEqual(volume_intersection(lid, dummy), 0)
            self.assertAlmostEqual(volume_intersection(lid, bottom), 0)
            clear = placed(self.parts["service"], side, pose)
            empty(clear, bottom, "installed hatch travel blocked")
            guides = placed(self.parts["guides"], side, pose)
            empty(guides, bottom, "upper slot meets retainer")
            self.assertGreater(volume_intersection(pcb-sweep, guides), 0)
            # The highest terminal guides must pass vertically through the R0.4
            # board notch. Bound the complete section, not just a seated slice.
            end_walls = self.parts["guides"]
            r = self.trial["pcb_cut_radius_mm"]
            terminal_band = self.parts["terminals"] & block(-nw, nw, -2*nh, 2*nh, self.pcb_bottom-.5, self.h)
            for item in (end_walls, terminal_band):
                bounds = placed(item,side,pose).bounding_box()
                dx = nh/2-max(bounds.max.X,-bounds.min.X)
                dy = nw/2-max(bounds.max.Y,-bounds.min.Y)
                # .15 registration plus .30 edge allowance, not a measured tolerance.
                self.assertLess(hypot(max(0,r+.45-dx),max(0,r+.45-dy)),r)
            if side == "right":
                mirrored = bottom.mirror(Plane.YZ)
            else:
                self.assertAlmostEqual(mirrored.volume, bottom.volume)
                self.assertAlmostEqual(volume_intersection(mirrored, bottom), bottom.volume)
