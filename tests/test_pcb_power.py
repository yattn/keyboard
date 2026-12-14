import unittest

from scripts.pcb_power import connections


class PowerCircuitTests(unittest.TestCase):
    def test_cell_return_and_boot_are_exclusive_throws(self):
        # Torabo LP M/L: same common, reversed end assignments on the underside.
        for side, switch, run, boot in (("left", "SW101", "1", "3"), ("right", "SW201", "3", "1")):
            with self.subTest(side=side):
                pins = connections(side)
                self.assertEqual(pins["BT1", "1"], "BAT+")
                self.assertEqual(pins["BT1", "2"], "BAT_NEG")
                self.assertEqual(pins[switch, "2"], "GND")
                self.assertEqual(pins[switch, run], pins["BT1", "2"])
                self.assertEqual(pins[switch, boot], "BOOT")
                self.assertEqual(len(pins), 5)
