import unittest
from dataclasses import replace

from build123d import Axis, Pos

from scripts.c4_dpad import MountedDpad
from scripts.candidate import default_shape, validate_shape
from scripts.enclosure import cylinder
from scripts.layout import ROOT, dpad_projection, read_yaml
from scripts.plate import settings, volume_intersection


class MountedDpadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        data = default_shape(design)
        cls.dp = next(p for p in validate_shape(data, design)[0] if p.kind == "dpad")
        cls.d, cls.s = read_yaml(design/"dpad-test.yaml"), settings(design)
        cls.h = data["dimensions"]["height"]
        cls.floor = read_yaml(design/"orbit40-test.yaml")["sensor_case_floor_mm"]
        e = read_yaml(design/"electronics.yaml")["c4_placement"]
        cls.top = cls.h-e["pcb_top_below_plate_mm"]
        cls.low = cls.top-e["pcb_thickness_mm"]

    def test_registered_dpad_and_linked_controller(self):
        design = ROOT/"design"
        data = default_shape(design)
        self.assertEqual((self.dp.x, self.dp.y, self.dp.angle), (46.5, 85.5, 0))
        self.assertEqual(data["electronics"]["controller"],
                         {"x": -41, "y": 7.5, "angle": -90, "header_gap": 2.5})
        self.assertNotIn("left_controller", data["electronics"])
        self.assertEqual((self.dp.width, self.d["cap_diameter_mm"], self.d["surface_envelope_mm"]),
                         (32.6, 38, 40))

    def test_common_plane_landing_and_edited_pose(self):
        dp = replace(self.dp, x=self.dp.x+1, angle=20)
        gap = read_yaml(ROOT/"design/case.yaml")["mechanical_trial"]["pcb_stop_gap_mm"]
        pad = MountedDpad(dp, self.d, self.h, self.floor, self.s, self.top, self.low, gap)
        offset = Pos(dp.x, -dp.y, 0)
        deck = offset*cylinder(25, self.h-self.s.thickness, self.h)
        base = offset*cylinder(25, 0, self.floor)
        board = offset*cylinder(25, self.low, self.top)
        upper, bottom = pad.mount(deck, base, board)
        self.assertAlmostEqual(pad.z, self.top)
        self.assertAlmostEqual(pad.membrane.bounding_box().min.Z, self.top)
        self.assertAlmostEqual(pad.rocker["press"].bounding_box().min.Z, self.top+3.6)
        self.assertAlmostEqual(pad.rocker["face"].bounding_box().max.Z, self.h+dpad_projection(self.d))
        self.assertAlmostEqual(volume_intersection(pad.landing, board), pad.landing.volume)
        self.assertAlmostEqual(pad.support.bounding_box().max.Z, self.low)
        self.assertAlmostEqual(upper.bounding_box().max.Z, self.h)
        dome = pad.rocker["dome"]
        self.assertAlmostEqual(dome.bounding_box().min.Z, self.h-.9)
        self.assertAlmostEqual(dome.distance_to(pad.membrane), .1)
        # A small extra push must bear on all four shoulders, not on the pins.
        overlap = (Pos(Z=-.01)*dome) & upper
        self.assertEqual(len(overlap.solids()), 4)
        for contact in overlap.solids():
            self.assertAlmostEqual(contact.volume, (5**2-3.2**2)*.01, places=5)
        for fixed in (upper, bottom, board):
            for part in (*pad.rocker.values(), pad.membrane):
                self.assertLess(volume_intersection(part, fixed), 1e-6)
        for name, part in (("upper", upper), ("bottom", bottom), ("board", board)):
            self.assertTrue(part.is_valid and part.is_manifold and len(part.solids()) == 1, name)
        obstruction = offset*cylinder(1, self.floor, self.low)
        self.assertAlmostEqual(volume_intersection(obstruction, pad.membrane), 0)
        clear_switch = Pos(30, 0, 0)*obstruction
        pad.check_membrane_exit(upper, clear_switch)
        with self.assertRaisesRegex(ValueError, "exit meets switch"):
            pad.check_membrane_exit(upper, obstruction)
        damage = offset*cylinder(1, self.low-1, self.top+1)
        with self.assertRaisesRegex(ValueError, "continuous PCB landing"):
            pad.mount(deck, base, board-damage)

    def test_flat_deck_piece_dimensions_and_printing_pose(self):
        from scripts.dpad_geometry import box, geometry, print_pose
        parts = geometry(self.d)
        self.assertEqual(set(parts), {"cap", "face", "press", "dome"})
        for name, volume, height in (
            ("cap", 3329.610, 4.45), ("press", 693.776, 9.7), ("dome", 516.239, 6.2),
        ):
            part = parts[name]
            self.assertAlmostEqual(part.volume, volume, places=3)
            pose = print_pose(name, part).bounding_box()
            self.assertAlmostEqual(pose.min.Z, 0, places=5)
            self.assertAlmostEqual(pose.size.Z, height)
            self.assertTrue(part.is_valid and part.is_manifold and len(part.solids()) == 1)
        dome = print_pose("dome", parts["dome"])
        pins = (dome & box(24, 24, 5.31, 7)).solids()
        self.assertEqual(len(pins), 4)
        for pin in pins:
            self.assertAlmostEqual(pin.bounding_box().size.X, 3.3)
            self.assertAlmostEqual(pin.bounding_box().size.Y, 3.3)
            self.assertAlmostEqual(pin.faces().filter_by(Axis.Z).sort_by(Axis.Z)[-1].area, 2.9**2)
