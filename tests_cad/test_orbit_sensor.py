import unittest

from scripts.layout import ROOT, read_yaml
from scripts.orbit_support import geometry
from scripts.orbit_sensor import integrated_holder
from scripts.plate import settings


class OrbitSensorTests(unittest.TestCase):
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
