import unittest
from pathlib import Path

from scripts.layout import ROOT, read_yaml
from scripts.orbit_support import geometry
from scripts.orbit_sensor import dimensions, tray, edge_gauge, shim, stand, name, reference_holder, integrated_holder
from scripts.plate import settings


class OrbitSensorTests(unittest.TestCase):
    def test_fixture_parts(self):
        design = ROOT/"design"
        data = read_yaml(design/"orbit40-test.yaml")
        g, s = geometry(data), settings(design)
        widths, gaps, shims, lift = dimensions(data)
        self.assertIn(12.2, widths)
        for w in widths:
            shape = tray(w, s)
            self.assertAlmostEqual(shape.bounding_box().size.X, w+2.4)
            self.assertAlmostEqual(shape.bounding_box().size.Z, 3)
            self.assertAlmostEqual(shape.bounding_box().min.Z, 0)
        self.assertTrue(edge_gauge(gaps, s).is_valid)
        for h in shims:
            self.assertAlmostEqual(shim(h, s).bounding_box().size.Z, h)
        shape = stand(g, lift, s)
        self.assertTrue(shape.is_valid and shape.is_manifold)
        self.assertAlmostEqual(shape.bounding_box().size.Z, 2+lift+1)
        self.assertEqual(Path(name("sensor-tray", 12.2)).with_suffix(".stl").name,
                         "sensor-tray-12p20mm.stl")

    def test_bad_dimensions(self):
        data = read_yaml(ROOT/"design/orbit40-test.yaml")
        data["sensor_tray_widths_mm"] = [12.2, 12.2]
        with self.assertRaises(ValueError):
            dimensions(data)

    def test_reference_holder(self):
        shape = reference_holder(settings(ROOT/"design"))
        self.assertTrue(shape.is_valid and shape.is_manifold)
        self.assertAlmostEqual(shape.volume, 874.88, places=5)
        bb = shape.bounding_box()
        self.assertAlmostEqual(bb.size.X, 15.2)
        self.assertAlmostEqual(bb.size.Y, 7.7)
        self.assertAlmostEqual(bb.size.Z, 16)
        self.assertAlmostEqual(bb.min.Z, 0)

    def test_integrated_holder(self):
        data = read_yaml(ROOT/"design/orbit40-test.yaml")
        shape = integrated_holder(data, geometry(data), settings(ROOT/"design"))
        bb = shape.bounding_box()
        self.assertAlmostEqual(bb.min.Z, 0)
        self.assertAlmostEqual(bb.max.Z, 19.3300567, places=5)
        self.assertAlmostEqual(bb.max.X, 29.0959591, places=5)
        # Independent OCCT CAD calculation of the same geometry.
        self.assertAlmostEqual(shape.volume, 9318.302912, places=3)
        data["sensor_tilt_deg"] = 45
        with self.assertRaises(ValueError):
            integrated_holder(data, geometry(data), settings(ROOT/"design"))
