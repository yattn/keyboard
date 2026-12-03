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
(async () => {
try {
  function check(ok, label) { if (!ok) throw Error(label); }
  function input(id, value) {
    $(id).value = value;
    $(id).dispatchEvent(new Event("input"));
    applyModel();
  }
  const expectedWebGL = __EXPECT_WEBGL__;
  function selectPalm(id) {
    $("palm-cap").value = id;
    $("palm-cap").dispatchEvent(new Event("change"));
  }
  async function importJSON(data) {
    const input = $("file");
    const transfer = new DataTransfer();
    const json = JSON.stringify(data);
    transfer.items.add(new File([json], "shape.json", { type: "application/json" }));
    input.files = transfer.files;
    // Keep the change handler asynchronous without waiting on browser file I/O.
    input.files[0].text = () => Promise.resolve(json);
    input.dispatchEvent(new Event("change"));
    await Promise.resolve();
    check(!input.files.length, "JSON import finished");
  }
  check(gpu === expectedWebGL, "renderer");
  check($("designer").getAttribute("href") === "calibration.html", "local file return URL");
  check(source === "C" && candidate.name === "Prototype C4 - PALM mechanical fit" && candidate.parts.length === 44 && model.ball.diameter === 40, "trial C");
  check(dims.height === 20 && dims.exposure === 25 && model.ballBottom === 5, "default C dimensions");
  check(canvas.hidden !== gpu && plan.hidden === gpu, "visible canvas");
  check($("palm-cap").value === "C" && $("palm-cap").options.length === 4 && dims.palm === 14.5, "default PALM preset");
  check(model.palms.get("L_PALM").fit.housingClearance > 1, "C4 reference clearance");

  function checkSymmetry() {
    const [l, r] = model.halves;
    check(Math.abs(l.width-r.width)<1e-8 && Math.abs(l.depth-r.depth)<1e-8, "symmetric dimensions");
    check(JSON.stringify(r.outline) === JSON.stringify(l.outline.slice().reverse().map(([x,y]) => [boot.mirror_axis-x,y])), "mirrored outline");
    check(!l.members.some(p => p.kind === "ball") && r.members.filter(p => p.kind === "ball").length===1, "right ball only");
  }
  checkSymmetry();
  const before = JSON.stringify(candidate.parts);
  const outlines = JSON.stringify(model.halves.map(half => half.outline));
  for (const [id, angle] of [["A", 0], ["B", 5], ["C", 10], ["D", 15]]) {
    selectPalm(id);
    check(palmPreset === id && JSON.stringify(model.halves.map(half => half.outline)) === outlines, "PALM selection");
    if (gpu) {
      for (const half of viewer.assembly.children) {
        const cap = half.children.find(mesh => mesh.material === viewer.materials.palm);
        check(cap.rotation.x === 0 && cap.rotation.z === 0, "vertical PALM mount");
        const vertices = cap.geometry.getAttribute("position");
        const slope = Math.tan(angle * Math.PI / 180);
        // The last of the three profile rings bounds the contact plane.
        for (let i = 2 * vertices.count / 3; i < vertices.count; i++) {
          check(Math.abs(vertices.getY(i) - (dims.palm - vertices.getZ(i) * slope)) < 1e-5, "PALM rendered tilt");
        }
      }
    }
  }
  input("value-palm", 7);
  check(dims.palm === 7 && model.palms.get("L_PALM").fit.stemClearance < 0, "low PALM target warning");
  check($("warning").textContent.includes("静止時のステム"), "MX warning");
  const geometryBefore = JSON.stringify(model.halves.map(h => h.outline));
  $("palm-pressed").click();
  check(model.palmTravel === 4 && $("palm-stroke").textContent === "4.0 / 4.0 mm", "bottom out");
  check(JSON.stringify(model.halves.map(h => h.outline)) === geometryBefore, "press leaves case unchanged");
  if (gpu) {
    const cap = viewer.assembly.children[0].children.find(mesh => mesh.material === viewer.materials.palm);
    const v = cap.geometry.getAttribute("position");
    for (let i = 2 * v.count / 3; i < v.count; i++) {
      check(Math.abs(v.getY(i) - (dims.palm - v.getZ(i) * Math.tan(15 * Math.PI / 180) - 4)) < 1e-5, "pressed roof height");
    }
  }
  $("palm-pressed").click();
  check(model.palmTravel === 0, "release");
  input("value-palm", 0);
  check($("warning").textContent.includes("PALMの接触面がプレートより下"), "PALM clearance warning");
  selectPalm("A");
  check(!$("warning").textContent.includes("PALMの接触面"), "flush flat cap");
  input("value-palm", 7);
  selectPalm("D");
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
  check(model.ball.diameter === 34 && palmPreset === "D", "switch A keeps PALM selection");
  checkSymmetry();
  $("source").value = "B";
  $("source").dispatchEvent(new Event("change"));
  check(candidate.name === boot.trials.B.name, "switch B");
  checkSymmetry();
  $("source").value = "C";
  $("source").dispatchEvent(new Event("change"));
  check(candidate.name === boot.trials.C.name && dims.height === 20 && dims.exposure === 25 && dims.palm === 14.5 && palmPreset === "C",
    "switch C4 restores preset");
  input("dim-height", 26);
  selectPalm("B");
  $("reset").click();
  check(dims.height === 20 && dims.exposure === 25 && dims.palm === 14.5 && $("palm-cap").value === "C", "reset");

  selectPalm("D");
  let savedJSON, filename;
  const OriginalBlob = window.Blob;
  const click = HTMLAnchorElement.prototype.click;
  try {
    window.Blob = class extends OriginalBlob {
      constructor(chunks, options) {
        super(chunks, options);
        savedJSON = chunks.join("");
      }
    };
    HTMLAnchorElement.prototype.click = function () { filename = this.download; };
    $("save").click();
  } finally {
    window.Blob = OriginalBlob;
    HTMLAnchorElement.prototype.click = click;
  }
  check(filename === "keyboard-shape.json", "download filename");
  const saved = JSON.parse(savedJSON);
  check(saved.palm_caps.left === "D" && saved.palm_caps.right === "D", "download PALM preset");
  const { palm_caps, ...legacy } = saved;
  await importJSON(legacy);
  check($("palm-cap").value === "A" && dims.height === 20 && JSON.stringify(candidate.parts) === before,
    "legacy shape uses flat");
  await importJSON({ ...saved, palm_caps: { ...palm_caps, right: "C" } });
  check(palmPreset === "A" && $("notice").textContent.includes("左右同じ"), "reject differing PALMs");
  await importJSON(saved);
  check($("palm-cap").value === "D" && JSON.stringify(candidate.parts) === before, "shape JSON round trip");

  const rightOnly = saved.candidate.parts.filter(p => p.side === "right").map(p => ({ ...p, pair: null }));
  await importJSON({ ...saved.candidate, parts: rightOnly });
  check(palmPreset === "D" && model.palms.size === 1 && model.halves[0].side === "right", "right-only layout import");
  selectPalm("D");
  const persisted = readShape(JSON.parse(localStorage.getItem(storageKey)).draft);
  check(persisted.palmPreset === "D" && persisted.dimensions.height === 20, "persist one-sided PALM selection");
  document.body.dataset.smoke = "PASS";
} catch (error) {
  document.body.dataset.smoke = "FAIL " + error.message;
}
})();
</script>
"""
restart = r"""
<script>
document.body.dataset.smoke = $("palm-cap").value === "D" && model.palms.size === 1 && dims.height === 20
  ? "PASS" : "FAIL PALM restore after restart";
</script>
"""
with tempfile.TemporaryDirectory() as tmp:
    for webgl in (True, False):
        mode = "webgl" if webgl else "fallback"
        path = Path(tmp) / (mode + ".html")
        flags = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if webgl else ["--disable-webgl"]
        for phase, script in (("edit", test.replace("__EXPECT_WEBGL__", str(webgl).lower())), ("restart", restart)):
            path.write_text(source.replace("</body>", script + "</body>"), encoding="utf-8")
            result = subprocess.run(
                [chrome, "--headless", "--no-sandbox", "--disable-dev-shm-usage", *flags,
                 "--user-data-dir=" + str(Path(tmp) / mode), "--dump-dom", path.as_uri()],
                capture_output=True, text=True, timeout=45,
            )
            if result.returncode or 'data-smoke="PASS"' not in result.stdout:
                print(result.stderr[-2000:])
                print(next((line for line in result.stdout.splitlines() if "<body" in line), "no body"))
                raise SystemExit(f"3D browser smoke failed: {mode} {phase}")
            print(f"3D browser smoke: {mode} {phase} PASS")
