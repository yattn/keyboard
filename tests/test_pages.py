from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.pages import pcb_view


class PCBViewBundleTests(unittest.TestCase):
    def test_requires_one_cad_and_pcb_generation(self):
        with TemporaryDirectory() as tmp:
            pcb = Path(tmp)
            view = b'{"routed":false}'
            (pcb/"pcb-view.json").write_bytes(view)
            report = {"cad_report_sha256": "cad-generation",
                      "pcb_view_sha256": sha256(view).hexdigest(), "sides": {}}
            for side in ("left", "right"):
                board = side.encode()
                (pcb/f"matrix-{side}.kicad_pcb").write_bytes(board)
                report["sides"][side] = {"board_sha256": sha256(board).hexdigest()}
            (pcb/"report.json").write_text(json.dumps(report))
            self.assertEqual(pcb_view(pcb, "cad-generation"), {"routed": False})
            with self.assertRaisesRegex(ValueError, "same generation"):
                pcb_view(pcb, "another-generation")
            (pcb/"matrix-left.kicad_pcb").write_bytes(b"other board")
            with self.assertRaisesRegex(ValueError, "left board differ"):
                pcb_view(pcb, "cad-generation")
            (pcb/"pcb-view.json").write_bytes(b"other view")
            with self.assertRaisesRegex(ValueError, "same generation"):
                pcb_view(pcb, "cad-generation")
        self.assertIsNone(pcb_view(None, "cad-generation"))
