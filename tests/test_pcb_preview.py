import unittest

from scripts.pcb_preview import drill_hits, match_geometry, profile


class ExportTests(unittest.TestCase):
    def test_edge_cuts_lines_and_arcs(self):
        plot = """%FSLAX46Y46*%
%MOMM*%
G01*
X-2000000Y-2000000D02*
X1000000Y-2000000D01*
G75*
G02*
X2000000Y-3000000I0J-1000000D01*
M02*"""
        edges = [(1, 2, 2, 3, 1, 3), (-2, 2, 1, 2)]
        match_geometry("Edge.Cuts", edges, profile(plot))
        for edit in (plot.replace("X-2", "X4"), plot.replace("G02", "G03"),
                     plot.replace("J-1", "J-2"), plot.replace("%MOMM", "%MOIN"),
                     plot.replace("M02*", "Y1000D01*\nM02*")):
            with self.assertRaises(ValueError):
                match_geometry("Edge.Cuts", edges, profile(edit))

    def test_diameter_is_checked_at_each_hole(self):
        drill = """M48
METRIC
T1C0.400
T2C0.900
%
G90
T1
X-17.75Y-34.75
T2
X-19.5Y-80.0
X-19.5Y-20.0
M30"""
        holes = [(-19.5, 20, .9), (-17.7504, 34.75, .4), (-19.5, 80, .9)]
        match_geometry("PTH", holes, drill_hits(drill))
        for edit in (drill.replace("0.900", "0.400"), drill.replace("T2\n", "T1\n"),
                     drill.replace("T2\n", "T3\n"), drill.replace("Y-20", "Y-80"),
                     drill.replace("G90", "G90\nG91"), drill.replace("M30", "Y4.0\nM30"),
                     drill.replace("T2C0.900", "T2C0.4\nT2C0.900")):
            with self.assertRaises(ValueError):
                match_geometry("PTH", holes, drill_hits(edit))
