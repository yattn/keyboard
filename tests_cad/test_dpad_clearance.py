import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build123d import Box, Pos, Rot

from scripts import dpad_clearance
from scripts.enclosure import cylinder
from scripts.layout import ROOT, read_yaml
from scripts.plate import save, volume_intersection
from tests_cad.check_c4_stls import check


class DpadClearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = read_yaml(ROOT/"design"/"dpad-test.yaml")
        cls.parts = dpad_clearance.models(ROOT/"design")

    def test_print_pair(self):
        self.assertEqual(set(self.parts), {"gauge", "pin"})
        with TemporaryDirectory() as tmp:
            for name, p in self.parts.items():
                self.assertAlmostEqual(p.bounding_box().min.Z, 0)
                self.assertAlmostEqual(p.bounding_box().max.Z, 4.4 if name == "gauge" else self.d["peg_width_mm"])
                save(p, Path(tmp)/name)
                check(Path(tmp)/(name+".stl"))

    def test_desk_datum(self):
        gauge = Pos(0, 2.2, 0)*Rot(X=90)*self.parts["gauge"]
        self.assertAlmostEqual(gauge.bounding_box().min.Z, 0)
        # Nominal disk plus four contact references, not a measured rubber.
        r = self.d["gauge_diameter_mm"]/2
        h = self.d["trial_membrane_height_mm"]
        self.assertAlmostEqual(volume_intersection(gauge, cylinder(r, 0, 1.2)), 0)
        strip = Pos(0, 0, 1.25)*Box(11.1, 4.4, .1)
        self.assertAlmostEqual(volume_intersection(gauge, strip), strip.volume, places=5)
        self.assertAlmostEqual(volume_intersection(gauge, cylinder(r, 0, 1.3)), strip.volume, places=5)
        for az in range(0, 360, 90):
            probe = Rot(Z=az)*Pos(self.d["contact_radius_mm"], 0)*cylinder(2.5, 0, h)
            self.assertAlmostEqual(volume_intersection(gauge, probe), 0)

    def test_plate_key(self):
        gauge = self.parts["gauge"]
        # The socket has the same cross section from entrance to full seating.
        d = self.d
        hole = dpad_clearance.keyway(d, 0, 0, 4.4)
        width = d["socket_width_mm"]
        self.assertEqual(width, 3.2)
        box = hole.bounding_box()
        self.assertAlmostEqual(box.size.X, width)
        self.assertAlmostEqual(box.size.Y, width)
        self.assertAlmostEqual(hole.volume, width**2*box.size.Z)
        pin = Pos(-21, 4.8, 8.8)*Rot(X=90)*self.parts["pin"]
        peg = d["peg_width_mm"]
        depth = d["face_pin_length_mm"]
        stem = Pos(-21, 3.8-(peg-dpad_clearance.HEAD_THICKNESS)/2, 4.4-depth/2)*Box(peg, peg, depth)
        self.assertAlmostEqual(volume_intersection(stem, pin), stem.volume)
        for lift in (0, .2, .6, 1, 1.6, 2, 2.2):
            self.assertAlmostEqual(volume_intersection(gauge, Pos(0, 0, lift)*pin), 0)
        for x, y, z in ((0, 0, -.1), (.05, 0, 0), (0, .05, 0)):
            self.assertGreater(volume_intersection(gauge, Pos(x, y, z)*pin), 0)
