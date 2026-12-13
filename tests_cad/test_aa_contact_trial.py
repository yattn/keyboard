import unittest
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import yaml
from build123d import Pos, Rot

from scripts.aa_contact_trial import models
from scripts.c4_latch import block
from scripts.layout import ROOT, read_yaml
from scripts.plate import volume_intersection


class ContactGaugeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = ROOT/"design"
        cls.d = read_yaml(cls.design/"aa-contact-test.yaml")
        cls.floor = read_yaml(cls.design/"orbit40-test.yaml")["sensor_case_floor_mm"]
        e = read_yaml(cls.design/"electronics.yaml")["c4_placement"]
        cls.length, cls.diameter = e["battery_cell_mm"]
        parts, cls.report = models(cls.design)
        cls.frame, cls.dummy = parts["frame"], parts["dummy"]

    def test_print_pose_and_desk_support(self):
        for part in (self.frame, self.dummy):
            down = [f for f in part.faces() if f.normal_at().Z < -1e-6]
            self.assertEqual(len(down), 1)
            self.assertAlmostEqual(down[0].bounding_box().max.Z, 0)
        box = self.dummy.bounding_box().size
        self.assertEqual(tuple(round(v, 5) for v in box), (self.diameter, self.diameter, self.length))
        desk = self.report["axis_z_mm"] + self.diameter/2
        feet = [f for f in self.frame.faces() if abs(f.bounding_box().min.Z-desk) < 1e-6]
        self.assertEqual(len(feet), 4)
        self.assertEqual({(f.center().X > 0, f.center().Y > 0) for f in feet},
                         {(x, y) for x in (False, True) for y in (False, True)})

    def test_walls_and_open_rear_channels(self):
        a, gap = self.d["inside_mm"]/2, self.d["guide_mm"]/2
        b = a+self.d["panel_mm"]
        end = self.frame.bounding_box().max.X
        for sign, kind in ((-1, "spring"), (1, "button")):
            top = self.report["axis_z_mm"]+self.d[kind+"_drop_mm"]
            def probe(lo, hi, z0, z1):
                return block(*sorted((sign*lo, sign*hi)), -gap, gap, z0, z1)
            wall = probe(a, b, self.floor, top)
            self.assertAlmostEqual(volume_intersection(wall, self.frame), wall.volume)
            for channel in (probe(0, a, self.floor, top), probe(b, end, self.floor, top),
                            probe(a, b, top, self.report["feet_z_mm"])):
                self.assertAlmostEqual(volume_intersection(channel, self.frame), 0)

    def test_vertical_exchange_bounds_without_metal(self):
        r = self.report
        self.assertFalse(r["with_contacts_verified"])
        self.assertFalse(r["insulation_verified"])
        self.assertFalse(r["print_verified"])
        cell = Rot(Y=90)*Pos(0, 0, -self.length/2)*self.dummy
        self.assertAlmostEqual(volume_intersection(Pos(0, 0, r["axis_z_mm"])*cell, self.frame), 0)
        # At the exchange rim, each fixed-X limit just clears. Another
        # 0.1 mm in either direction is blocked even without contacts.
        for sign, b in zip((1, -1), r["fixed_x_button_range_mm"]):
            x = (self.d["inside_mm"]-self.length)/2-b
            self.assertAlmostEqual(volume_intersection(Pos(x, 0, 0)*cell, self.frame), 0)
            self.assertGreater(volume_intersection(Pos(x+sign*.1, 0, 0)*cell, self.frame), 0)

    def test_excluded_fits(self):
        with TemporaryDirectory() as tmp:
            design = Path(tmp)
            for name in ("case.yaml", "electronics.yaml", "orbit40-test.yaml"):
                copyfile(self.design/name, design/name)
            for key, bad in (("inside_mm", self.report["opening_mm"][0]),
                             ("panel_mm", 1.5), ("panel_mm", 1.8),
                             ("guide_mm", self.d["max_width_mm"]), ("spring_drop_mm", 4)):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    (design/"aa-contact-test.yaml").write_text(yaml.safe_dump({**self.d, key: bad}))
                    models(design)
