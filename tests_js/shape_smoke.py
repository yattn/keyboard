"""Exercise the generated WebGL editor and its non-WebGL fallback."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

source = Path("generated/shape.html").read_text(encoding="utf-8")
chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
if not chrome:
    raise SystemExit("Set CHROME_BIN to a Chromium browser executable.")

test = r"""
<script>
try {
  function check(ok, label) { if (!ok) throw Error(label); }
  function input(id, value) {
    $(id).value = value;
    $(id).dispatchEvent(new Event("input"));
    applyModel();
  }
  const expectedWebGL = __EXPECT_WEBGL__;
  check(gpu === expectedWebGL, "renderer");
  check(source === "C" && candidate.name === "Prototype C - Orbit 40 balanced" && candidate.parts.length === 44 && model.ball.diameter === 40, "trial C");
  check(dims.height === 20 && dims.exposure === 25 && model.ballBottom === 5, "default C dimensions");
  check(canvas.hidden !== gpu && plan.hidden === gpu, "visible canvas");

  function checkSymmetry() {
    const [l, r] = model.halves;
    check(Math.abs(l.width-r.width)<1e-8 && Math.abs(l.depth-r.depth)<1e-8, "symmetric dimensions");
    check(JSON.stringify(r.outline) === JSON.stringify(l.outline.slice().reverse().map(([x,y]) => [boot.mirror_axis-x,y])), "mirrored outline");
    check(!l.members.some(p => p.kind === "ball") && r.members.filter(p => p.kind === "ball").length===1, "right ball only");
  }
  checkSymmetry();
  const before = JSON.stringify(candidate.parts);
  const width = model.halves[0].width;
  input("value-width", 14);
  check(Math.abs(model.halves[0].width - width - 6) < 1e-8, "numeric input and width");
  checkSymmetry();
  input("dim-height", 12);
  check($("warning").textContent.includes("下に出ます"), "height warning");
  input("dim-height", 18);
  check($("ball-clearance").textContent === "+3.0 mm", "ball clearance");
  check(JSON.stringify(candidate.parts) === before, "layout unchanged");

  if (gpu) {
    $("top").click();
    viewer.draw();
    check($("top").getAttribute("aria-pressed") === "true", "top preset");
    check(viewer.renderer.info.render.triangles > 1000, "WebGL triangles");
    const half = model.halves[1];
    const ball = model.ball;
    const position = new Shape3D.Vector3(ball.x + half.dx, dims.height + model.exposure, ball.y);
    position.project(viewer.camera);
    const gl = viewer.renderer.getContext();
    const pixel = new Uint8Array(4);
    gl.readPixels(Math.round((position.x + 1) * gl.drawingBufferWidth / 2),
      Math.round((position.y + 1) * gl.drawingBufferHeight / 2), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    check(pixel[2] > pixel[0] + 30 && pixel[3] > 0, "rendered trackball");

    document.querySelector('[data-half="left"]').click();
    check(viewer.halves.length === 1 && viewer.halves[0].side === "left", "left view");
    $("section").click();
    check(section && viewer.halves[0].side === "right" && viewer.renderer.clippingPlanes.length === 1, "section");
    $("section").click();
    check(!section && viewer.halves[0].side === "left", "return from section");
  } else {
    check(!plan.hidden && !($("fallback").hidden) && $("section").disabled, "2D fallback");
  }

  $("source").value = "A";
  $("source").dispatchEvent(new Event("change"));
  check(model.ball.diameter === 34, "switch A");
  checkSymmetry();
  $("source").value = "B";
  $("source").dispatchEvent(new Event("change"));
  check(candidate.name === boot.trials.B.name, "switch B");
  checkSymmetry();
  $("source").value = "C";
  $("source").dispatchEvent(new Event("change"));
  check(candidate.name === boot.trials.C.name && dims.height === 20 && dims.exposure === 25, "switch C restores preset");
  input("dim-height", 26);
  $("reset").click();
  check(dims.height === 20 && dims.exposure === 25, "reset");
  const saved = readShape(JSON.parse(localStorage.getItem(storageKey)));
  check(saved.dimensions.height === 20 && saved.dimensions.exposure === 25 && saved.candidate.parts.length === 44, "compatible persistence");
  document.body.dataset.smoke = "PASS";
} catch (error) {
  document.body.dataset.smoke = "FAIL " + error.message;
}
</script>
"""
with tempfile.TemporaryDirectory() as tmp:
    for webgl in (True, False):
        mode = "webgl" if webgl else "fallback"
        path = Path(tmp) / (mode + ".html")
        html = test.replace("__EXPECT_WEBGL__", str(webgl).lower())
        path.write_text(source.replace("</body>", html + "</body>"), encoding="utf-8")
        flags = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if webgl else ["--disable-webgl"]
        result = subprocess.run(
            [chrome, "--headless", "--no-sandbox", "--disable-dev-shm-usage", *flags,
             "--user-data-dir=" + str(Path(tmp) / mode), "--dump-dom", path.as_uri()],
            capture_output=True, text=True, timeout=45,
        )
        if result.returncode or 'data-smoke="PASS"' not in result.stdout:
            print(result.stderr[-2000:])
            print(next((line for line in result.stdout.splitlines() if "<body" in line), "no body"))
            raise SystemExit("3D browser smoke failed: " + mode)
        print("3D browser smoke: " + mode + " PASS")
