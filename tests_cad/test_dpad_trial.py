import unittest

from build123d import Pos, Rot

from scripts.c4_integration import volume_intersection
from scripts.dpad_trial import models, print_pose, stand
from scripts.layout import ROOT, dpad_projection, read_yaml
from scripts.enclosure import cylinder
from scripts.plate import settings


class DpadTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_yaml(ROOT/"design/dpad-test.yaml")
        cls.settings = settings(ROOT/"design")
        cls.parts, cls.report = models(cls.data, cls.settings)

    def test_print_faces(self):
        self.assertEqual(set(self.parts), {"upper", "base", "cap", "face", "actuator"})
        for name, part in self.parts.items():
            with self.subTest(name=name):
                shape = print_pose(name, part)
                self.assertTrue(shape.is_valid and shape.is_manifold and len(shape.solids()) == 1)
                # One broad bed face; the cap has two small internal socket roofs.
                down = [f for f in shape.faces() if f.normal_at().Z < -1e-6]
                bed = [f for f in down if abs(f.bounding_box().max.Z) < 1e-6]
                self.assertEqual(len(bed), 1)
                self.assertGreater(bed[0].area, shape.bounding_box().size.X**2/3)
                roofs = [f for f in down if abs(f.bounding_box().max.Z) >= 1e-6]
                self.assertEqual(len(roofs), 2 if name == "cap" else 0)
                for roof in roofs:
                    self.assertAlmostEqual(roof.area, self.data["socket_width_mm"]**2)
                    self.assertAlmostEqual(roof.bounding_box().min.Z, self.data["face_socket_depth_mm"])
                    self.assertAlmostEqual(roof.bounding_box().max.Z, self.data["face_socket_depth_mm"])

    def test_assembly(self):
        d = self.data
        upper, base = self.parts["upper"], self.parts["base"]
        cap, arm = self.parts["cap"], self.parts["actuator"]
        face = self.parts["face"]
        self.assertAlmostEqual(cap.bounding_box().size.X, d["cap_diameter_mm"])
        self.assertAlmostEqual(face.bounding_box().size.X,
                               d["cap_diameter_mm"]-2*d["face_edge_margin_mm"])
        self.assertAlmostEqual(cap.bounding_box().max.Z-upper.bounding_box().max.Z,
                               d["cap_protrusion_mm"]+d["face_socket_depth_mm"])
        self.assertAlmostEqual(face.bounding_box().max.Z-upper.bounding_box().max.Z, dpad_projection(d))
        # No material is removed from the original 3.2 mm disk.
        top = upper.bounding_box().max.Z+d["cap_protrusion_mm"]
        original = cylinder(d["cap_diameter_mm"]/2, top-d["cap_thickness_mm"], top)
        self.assertAlmostEqual(volume_intersection(cap, original), original.volume, places=5)
        self.assertLess(volume_intersection(face, cap), 1e-6)
        self.assertLess(volume_intersection(face, upper), 1e-6)
        self.assertAlmostEqual(cap.bounding_box().min.Z-arm.bounding_box().min.Z,
                               d["foot_height_mm"]+d["peg_recess_mm"])
        # Cap from above, cross from below, then place on the stand.
        for n in range(1, 9):
            lift = Pos(0, 0, n*upper.bounding_box().size.Z/8)
            for moving, fixed in ((cap, upper), (upper, arm), (cap, arm), (upper, base), (face, cap)):
                self.assertLess(volume_intersection(lift*moving, fixed), 1e-6)
        for angle in (-15, 15):
            self.assertGreater(volume_intersection(Rot(Z=angle)*arm, upper), 1e-6)

    def test_rocking(self):
        r = self.report
        samples = r["rigid_sampled_poses"]
        self.assertEqual(len(samples), 64)
        self.assertEqual(r["offset_yaw_poses"], 128)
        for pose in samples:
            drops = pose["foot_center_drop_mm"]
            if pose["tilt_deg"]:
                self.assertEqual(sum(v > 0 for v in drops), 1 if pose["azimuth_deg"] % 90 == 0 else 2)
                self.assertFalse(drops[0] > 0 and drops[1] > 0 or drops[2] > 0 and drops[3] > 0)
        # Hold at least two 0.2 mm layers of nominal room at the low edge.
        self.assertGreaterEqual(r["min_disk_clearance_mm"], 0.4)
        self.assertGreater(r["min_selected_drop_mm"], 0)
        self.assertLess(r["max_idle_drop_mm"], 0)
        self.assertLess(r["max_foot_center_shift_mm"], self.data["foot_diameter_mm"]/2)
        self.assertFalse(r["membrane_verified"])
        self.assertFalse(r["electrical_verified"])
        self.assertFalse(r["print_verified"])

    def test_height_stands_reuse_registration(self):
        reference = self.parts["base"]
        for lift in (.4, .8, 1.2):
            with self.subTest(lift=lift):
                raised = stand(self.data, lift)
                bed = print_pose("base", raised)
                self.assertTrue(bed.is_valid and bed.is_manifold and len(bed.solids()) == 1)
                self.assertAlmostEqual(bed.bounding_box().min.Z, 0)
                self.assertAlmostEqual(raised.bounding_box().size.X, reference.bounding_box().size.X)
                self.assertAlmostEqual(volume_intersection(raised, self.parts["upper"]), 0)
                center = raised & cylinder(1, 0, lift+1)
                self.assertAlmostEqual(center.bounding_box().max.Z, lift)

    def test_bad_fits(self):
        d = self.data
        for key, value in (("opening_diameter_mm", d["neck_diameter_mm"]),
                           ("cap_diameter_mm", d["surface_envelope_mm"]),
                           ("socket_width_mm", d["peg_width_mm"]-0.1),
                           ("peg_recess_mm", d["arm_thickness_mm"]),
                           ("face_pin_length_mm", d["face_socket_depth_mm"])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                models({**d, key: value}, self.settings)
