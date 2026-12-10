import unittest

from scripts.layout import ROOT, read_yaml
from scripts.orbit_support import geometry
from scripts.candidate import default_shape
from scripts.orbit_sensor import integrated_holder
from scripts.plate import settings


class OrbitSensorTests(unittest.TestCase):
    def test_integrated_holder(self):
        data = read_yaml(ROOT/"design/orbit40-test.yaml")
        dims = default_shape(ROOT/"design")["dimensions"]
        shape = integrated_holder(data, geometry(data, dims), settings(ROOT/"design"))
        bb = shape.bounding_box()
        self.assertAlmostEqual(bb.min.Z, 0)
        self.assertAlmostEqual(bb.max.Z, 19.3300567, places=5)
        self.assertAlmostEqual(bb.max.X, 29.0959591, places=5)
        self.assertTrue(shape.is_valid and shape.is_manifold)
        self.assertEqual(len(shape.solids()), 1)
        data["sensor_tilt_deg"] = 45
        with self.assertRaises(ValueError):
            integrated_holder(data, geometry(data, dims), settings(ROOT/"design"))
