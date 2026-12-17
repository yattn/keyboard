from itertools import combinations
import unittest

from scripts.pcb_power import connections, verify_isolation


class PowerCircuitTests(unittest.TestCase):
    def test_cell_return_and_boot_are_exclusive_throws(self):
        # Torabo LP M/L: same common, reversed end assignments on the underside.
        for side, switch, run, boot in (("left", "SW101", "1", "3"), ("right", "SW201", "3", "1")):
            with self.subTest(side=side):
                pins = connections(side)
                jack = "J101" if side == "left" else "J202"
                self.assertEqual(pins[jack, "1"], "BAT+")
                self.assertEqual(pins[jack, "2"], "BAT_NEG")
                self.assertEqual(pins[jack, "MP"], "GND")
                self.assertEqual(pins[switch, "2"], "GND")
                self.assertEqual(pins[switch, run], pins[jack, "2"])
                self.assertEqual(pins[switch, boot], "BOOT")
                self.assertEqual(len(pins), 6)

    def test_complete_carrier_nets(self):
        # Independent of the generator's SWITCH, PAW and sensor tables.
        for side, sw, run, boot in (("left", "SW101", "1", "3"), ("right", "SW201", "3", "1")):
            pins = {("U1", p): "ground" for p in ("3", "4", "23", "26")}
            jack = "J101" if side == "left" else "J202"
            pins.update({(sw, "2"): "ground", (sw, run): "negative", (sw, boot): "boot",
                         (jack, "1"): "positive", (jack, "2"): "negative", (jack, "MP"): "ground",
                         ("U1", "25"): "positive", ("U1", "22"): "boot",
                         ("U1", "21"): "vcc", ("U1", "24"): "5v"})
            if side == "right":
                pins.update({("J201", "1"): "ground", ("J201", "MP"): "ground"})
                for pin, header, name in zip("23456", "56781", ("SCLK", "SDIO", "MOTION", "CS", "power")):
                    pins["J201", pin] = pins["U1", header] = name
            verify_isolation(side, pins)

            # Merging *whole* nets preserves every intended pair's continuity.
            for a, b in combinations(sorted(set(pins.values())), 2):
                with self.subTest(side=side, short=(a, b)), self.assertRaises(ValueError):
                    verify_isolation(side, {p: b if n == a else n for p, n in pins.items()})

            for ref, numbers in [(sw, "123"), (jack, ("1", "2", "MP")), ("J201", "123456" if side == "right" else "")]:
                for a, b in combinations(numbers, 2):
                    with self.subTest(ref=ref, swap=(a, b)), self.assertRaises(ValueError):
                        verify_isolation(side, pins | {(ref, a): pins[ref, b], (ref, b): pins[ref, a]})
