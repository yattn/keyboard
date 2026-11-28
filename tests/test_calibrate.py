import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.calibrate import NAMES, apply, editor, snapshot
from scripts.layout import ROOT, load_parts


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.design = Path(self.tmp.name) / "design"
        self.design.mkdir()
        for name in NAMES:
            shutil.copyfile(ROOT / "design" / name, self.design / name)

    def payload(self, changes):
        return {"version": 1, "revision": snapshot(self.design)["revision"], "changes": changes}

    def test_editor(self):
        out = self.design.parent / "editor.html"
        editor(self.design, out)
        content = out.read_text()
        self.assertNotIn("__DESIGN_DATA__", content)
        data = content.split('<script id="design-data" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(len(json.loads(data)["parts"]), 56)

    def test_apply_and_comments(self):
        p = snapshot(self.design)["parts"]
        key = next(q for q in p if q["kind"] == "key")
        ball = next(q for q in p if q["kind"] == "ball")
        palm = next(q for q in p if q["kind"] == "palm")
        # Move outward into free space, not toward other parts.
        changes = {key["id"]: {"x": min(q["x"] for q in p)-30},
                   ball["id"]: {"y": ball["y"]+30},
                   palm["id"]: {"y": palm["y"]+30}}
        self.assertEqual(apply(self.design, self.payload(changes)), sorted(NAMES))
        result = {q.id:q for q in load_parts(self.design)[0]}
        for ident, values in changes.items():
            for k,v in values.items():
                self.assertEqual(getattr(result[ident], k), v)
        for name in NAMES:
            self.assertTrue((self.design/name).read_text().startswith("#"))

    def test_invalid_does_not_write(self):
        before = snapshot(self.design)
        a,b = before["parts"][:2]
        with self.assertRaisesRegex(ValueError,"overlap"):
            apply(self.design,self.payload({a["id"]:{"x":b["x"],"y":b["y"]}}))
        self.assertEqual(snapshot(self.design),before)

    def test_stale_and_unknown(self):
        payload=self.payload({})
        payload["revision"]="stale"
        with self.assertRaisesRegex(ValueError,"design changed"):
            apply(self.design,payload)
        with self.assertRaisesRegex(ValueError,"unknown"):
            apply(self.design,self.payload({"missing":{"x":1}}))

    def test_noop(self):
        self.assertEqual(apply(self.design,self.payload({})),[])
