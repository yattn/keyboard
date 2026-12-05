import unittest
from math import cos, radians

from scripts.layout import ROOT
from scripts.palm_cap import cap, dimensions
from scripts.plate import settings


class PalmCapTests(unittest.TestCase):
    def test_c4_dimensions(self):
        self.assertEqual(dimensions(), (28, 20, 14.5, 10))

    def test_cap(self):
        shape = cap(settings(ROOT/"design"))
        self.assertTrue(shape.is_valid and shape.is_manifold)
        bb = shape.bounding_box()
        self.assertAlmostEqual(bb.size.X, 28)
        self.assertAlmostEqual(bb.min.Z, 0)
        self.assertGreater(bb.size.Z, 7)
        self.assertLess(bb.size.Y, 21)
