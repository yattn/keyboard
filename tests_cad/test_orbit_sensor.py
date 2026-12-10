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
        self.assertLessEqual(bb.max.Z, dims["height"]-.5+1e-6)
        self.assertLess(bb.size.Y, 45)
        self.assertTrue(shape.is_valid and shape.is_manifold)
        self.assertEqual(len(shape.solids()), 1)
        data["sensor_tilt_deg"] = 45
        with self.assertRaises(ValueError):
            integrated_holder(data, geometry(data, dims), settings(ROOT/"design"))
