import unittest
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

from build123d import Pos, Rot

from scripts import dpad_common, dpad_retention
from scripts.enclosure import cylinder
from scripts.layout import ROOT, dpad_projection, read_yaml
from scripts.plate import save, settings, volume_intersection
from tests_cad.check_c4_stls import check


class CommonPlaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        design = ROOT/"design"
        cls.d = read_yaml(design/"dpad-test.yaml")
        cls.s = settings(design)
        cls.deck = read_yaml(design/"electronics.yaml")["c4_placement"]["pcb_top_below_plate_mm"]
        cls.parts, cls.report = dpad_common.models(design)

    def test_print_faces(self):
        self.assertEqual(set(self.parts), {"upper", "base", "cap", "face"})
        for name, part in self.parts.items():
            with self.subTest(name=name):
                shape = dpad_common.print_pose(name, part)
                self.assertTrue(shape.is_valid and shape.is_manifold and len(shape.solids()) == 1)
                # One broad bed face; the cap has two small internal socket roofs.
                down = [f for f in shape.faces() if f.normal_at().Z < -1e-6]
                bed = [f for f in down if abs(f.bounding_box().max.Z) < 1e-6]
                self.assertEqual(len(bed), 1)
                self.assertGreater(bed[0].area, shape.bounding_box().size.X**2/3)
                roofs = [f for f in down if abs(f.bounding_box().max.Z) >= 1e-6]
                self.assertEqual(len(roofs), 2 if name == "cap" else 0)
                for roof in roofs:
                    self.assertAlmostEqual(roof.area, self.d["socket_width_mm"]**2)
                    self.assertAlmostEqual(roof.bounding_box().min.Z, self.d["face_socket_depth_mm"])
                    self.assertAlmostEqual(roof.bounding_box().max.Z, self.d["face_socket_depth_mm"])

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
        self.assertLess(r["min_selected_edge_drop_mm"], r["min_selected_drop_mm"])
        self.assertGreater(r["min_selected_edge_drop_mm"], r["max_adjacent_edge_drop_mm"])
        self.assertGreater(r["max_adjacent_edge_drop_mm"], 0)
        self.assertLess(r["max_foot_center_shift_mm"], self.d["foot_diameter_mm"]/2)
        self.assertFalse(r["membrane_verified"])
        self.assertFalse(r["electrical_verified"])
        self.assertFalse(r["print_verified"])

    def test_common_datum_and_exchange(self):
        d = self.d
        for lift in (0, d["common_foot_extension_mm"]):
            with self.subTest(lift=lift):
                parts, feet, tip, pivot = dpad_common.geometry(d, self.s, self.deck, lift)
                cap, face, upper = parts["cap"], parts["face"], parts["upper"]
                self.assertEqual(set(parts), {"upper", "cap", "face", "base"})
                self.assertAlmostEqual(upper.bounding_box().min.Z, 0)
                self.assertAlmostEqual(upper.bounding_box().max.Z, self.deck)
                self.assertAlmostEqual(cap.bounding_box().size.X, d["cap_diameter_mm"])
                self.assertAlmostEqual(face.bounding_box().size.X, d["cap_diameter_mm"]-2*d["face_edge_margin_mm"])
                self.assertAlmostEqual(face.bounding_box().max.Z-self.deck, dpad_projection(d))
                top = self.deck+d["cap_protrusion_mm"]
                disk = cylinder(d["cap_diameter_mm"]/2, top-d["cap_thickness_mm"], top)
                self.assertAlmostEqual(volume_intersection(cap, disk), disk.volume, places=5)
                self.assertAlmostEqual(volume_intersection(face, upper), 0)
                self.assertAlmostEqual(tip, d["trial_membrane_height_mm"]-lift)
                self.assertAlmostEqual(cap.bounding_box().min.Z, tip)
                # A continuous, flat floor underneath every contact; no riser or bore.
                t = d["plate_thickness_mm"]
                land = cylinder(d["gauge_diameter_mm"]/2, -t, 0)
                self.assertAlmostEqual(volume_intersection(land, parts["base"]), land.volume)
                self.assertAlmostEqual(volume_intersection(Pos(0, 0, t)*land, parts["base"]), 0)
                for x, y in feet:
                    probe = Pos(x, y)*cylinder(d["common_tip_flat_mm"]/2, tip, pivot)
                    self.assertAlmostEqual(volume_intersection(probe, cap), probe.volume)
                for dz in (0, 0.5, 1, self.deck):
                    self.assertAlmostEqual(volume_intersection(Pos(0, 0, dz)*cap, upper), 0)
                    self.assertAlmostEqual(volume_intersection(Pos(0, 0, dz)*face, cap), 0)
                with TemporaryDirectory() as tmp:
                    cap_path = Path(tmp)/"cap"
                    save(dpad_common.print_pose("cap", cap), cap_path)
                    check(cap_path.with_suffix(".stl"))
                for yaw in (-15, 15):
                    self.assertGreater(volume_intersection(Rot(Z=yaw)*cap, upper), 0)

    def test_adopted_extension(self):
        d = self.d
        parts, report = self.parts, self.report
        base, _, tip, _ = dpad_common.geometry(d, self.s, self.deck, 0)
        self.assertAlmostEqual(d["common_foot_extension_mm"], 0.2)
        self.assertAlmostEqual(report["reference_lift_mm"], d["common_foot_extension_mm"])
        self.assertAlmostEqual(parts["cap"].bounding_box().min.Z, tip-0.2)
        self.assertAlmostEqual(parts["upper"].volume, base["upper"].volume)
        self.assertAlmostEqual(parts["base"].volume, base["base"].volume)
        self.assertAlmostEqual(parts["face"].volume, base["face"].volume)
        self.assertFalse(report["retention_verified"])

    def test_bridge_assembly_and_clearances(self):
        parts, report = dpad_retention.models(ROOT/"design")
        self.assertFalse(report["retention_verified"])
        self.assertGreater(report["min_capture_intersection_mm3"], 0)
        cap, beam, upper = (parts[k] for k in ("cap", "bridge", "upper"))
        d = self.d
        for name in ("base", "face"):
            self.assertAlmostEqual(volume_intersection(parts[name], self.parts[name]),
                                   self.parts[name].volume, places=5)
        with TemporaryDirectory() as tmp:
            for name in ("bridge", "cap", "upper"):
                pose = dpad_retention.print_pose(name, parts[name])
                if name == "bridge":
                    self.assertAlmostEqual(pose.bounding_box().size.Z, d["bridge_width_mm"])
                save(pose, Path(tmp)/name)
                check(Path(tmp)/(name+".stl"))

        def moved(x, y, z):
            return Rot(Z=315)*Pos(x, y, z)*Rot(Z=-315)*beam

        # Insert as a unit, while the base is absent. The same motion
        # removes it without extracting the two cosmetic pegs again.
        inserted = moved(-d["bridge_slide_mm"], 0, -d["bridge_release_drop_mm"])
        for lift in (0, .4, 1, 2, 3, 4, 5, 6):
            for part in (cap, inserted):
                self.assertAlmostEqual(volume_intersection(Pos(0, 0, lift)*part, upper), 0)
        # Do not accept a smaller channel just because a centred beam clears:
        # play in the slots can raise it and shift it sideways simultaneously.
        offset = d["trial_offset_mm"]
        rise = d["cap_protrusion_mm"]-d["cap_thickness_mm"]
        pivot = self.deck+rise
        lift = sqrt(rise**2+offset*(d["common_bearing_diameter_mm"]-offset))-rise
        for sign in (-1, 1):
            edge = moved(0, sign*d["bridge_slot_clearance_mm"], .15)
            for az in (45, 225):
                pose = (Pos(-offset, 0, pivot+lift)*Rot(Z=az)*Rot(Y=d["trial_tilt_deg"])
                        *Rot(Z=-az-d["trial_yaw_deg"])*Pos(0, 0, -pivot))
                for moving in (cap, parts["face"]):
                    self.assertAlmostEqual(volume_intersection(pose*moving, edge), 0)
                self.assertGreater(volume_intersection(Pos(0, 0, 1.1)*pose*cap, edge), 0)
        # A loose beam could hold the disk yet let all toes clear the plate,
        # drift 3.52 mm along the groove and settle on a hole's rim.
        high = moved(0, 0, .15)
        self.assertGreater(volume_intersection(Pos(0, 0, .01)*high, upper), 0)
        toes_clear = self.deck-cap.bounding_box().min.Z
        for dx in (0, -3.52, 3.52):
            displaced = Rot(Z=315)*Pos(dx, 0, toes_clear+.001)*Rot(Z=-315)*cap
            self.assertGreater(volume_intersection(displaced, high), 0)
        self.assertGreater(volume_intersection(Pos(0, 0, toes_clear-.2)*cap, high), 0)

    def test_unworkable_geometry(self):
        for change in ({"common_bearing_diameter_mm": 7.8}, {"common_tip_flat_mm": 0.2},
                       {"common_foot_opening_mm": 5}, {"common_foot_opening_mm": 12},
                       {"socket_width_mm": self.d["peg_width_mm"]-.1},
                       {"face_pin_length_mm": self.d["face_socket_depth_mm"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                dpad_common.geometry({**self.d, **change}, self.s, self.deck, 0)
