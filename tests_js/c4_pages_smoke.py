"""Check the CAD imported by the deployed 2D and 3D editors."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

pages = Path("generated/pages")
integration = Path("generated/c4-integration")
for source in integration.glob("*.stl"):
    assert (pages/"cad-models"/source.name).read_bytes() == source.read_bytes(), source.name
for name in ("c4-clearance-assembly.step", "keyboard-shape.json", "integration-report.json"):
    assert (pages/"cad-models"/name).read_bytes() == (integration/name).read_bytes(), name

scripts = {
    "index.html": """
check(document.querySelectorAll("#drawing [data-case-side]").length === 2, "case outlines");
window.print = () => {};
$("print").click();
check(document.querySelectorAll("#printArea [data-case-side]").length === 2, "print outlines");
const original = snapshot();
change(() => {data.parts[0].y += .2});
check(!document.querySelector("#drawing [data-case-side]"), "stale outline shown");
importShape(original);
check(document.querySelectorAll("#drawing [data-case-side]").length === 2, "round trip");
const before = JSON.stringify(snapshot());
document.querySelector('[data-studio-view="3d"]').click();
check(!$("studio-stage").hidden && $("stage").hidden && !$("studio-canvas").hidden, "3D in same document");
check(JSON.stringify(snapshot()) === before, "switch preserves state");
const field = document.querySelector('[data-studio-dimension="height"]');
field.value = 21;
field.dispatchEvent(new Event("change"));
check(snapshot().dimensions.height === 21, "shared dimension edit");
document.querySelector('[data-studio-view="cad"]').click();
check($("studio-canvas").hidden && $("studio-status").textContent.includes("再生成"), "stale CAD blocked");
$("undo").click();
check(snapshot().dimensions.height === 20, "same undo history");
document.querySelector('[data-studio-view="2d"]').click();
check(!$("stage").hidden && $("studio-stage").hidden, "return to 2D");
check(JSON.stringify(snapshot()) === before, "same document state restored");
document.querySelector('[data-studio-view="cad"]').click();
await new Promise((resolve,reject)=>{
 let tries=0;const timer=setInterval(()=>{
  if(!$("studio-canvas").hidden){clearInterval(timer);resolve();}
  else if(++tries>100){clearInterval(timer);reject(Error("studio CAD load"));}
 },50);
});
check(!$("studio-layers").hidden && $("studio-downloads").querySelectorAll("a").length > 20, "CAD layers and downloads");
document.querySelector('[data-layer="ref-bmp"]').click();
check(document.querySelector('[data-layer="ref-bmp"]').checked, "CAD layer toggle");
check(JSON.stringify(snapshot()) === before, "view layers are not design edits");
document.querySelector('[data-studio-view="2d"]').click();
check(document.querySelector('[data-layer="ref-bmp"]').checked &&
 document.querySelectorAll('[data-electronics-view="controller"]').length===2,"CAD layer preserved in 2D");
check(document.querySelector('[data-layer="ref-pcb"]').disabled,"CAD-only layers unavailable in 2D");
document.querySelector('[data-layer="ref-caps"]').click();
check(!document.querySelector('#drawing [data-id]:not([data-id="R_BALL"])'),"2D cap layer hidden");
document.querySelector('[data-layer="ref-caps"]').click();
check(document.querySelector('#drawing [data-id]:not([data-id="R_BALL"])'),"2D cap layer restored");
$("electronics-visible").click();
check(document.querySelectorAll("[data-electronic]").length===4,"both halves electronic overlay");
const number=document.querySelector('[data-electronics-field="x"]');
number.value=-27;number.dispatchEvent(new Event("change"));
check(snapshot().electronics.controller.x===-27,"electronics number edit");
$("undo").click();
check(snapshot().electronics.controller.x===-28,"electronics undo");
const target=document.querySelector('[data-electronic="battery"][data-side="left"]');
check(getComputedStyle(target.querySelector("rect")).pointerEvents!=="none","editable electronic receives pointer events");
const point=svg.createSVGPoint();point.x=axis-75;point.y=68;
const screen=point.matrixTransform(svg.getScreenCTM());
const event={target,button:0,pointerType:"touch",pointerId:123,clientX:screen.x,clientY:screen.y,preventDefault(){}};
beginPointer(event);
point.x+=2;point.y+=1;
const next=point.matrixTransform(svg.getScreenCTM());
movePointer({...event,clientX:next.x,clientY:next.y});
finish(event);
check(snapshot().electronics.battery.x<75&&snapshot().electronics.battery.y>68,"left drag mirrors right");
$("undo").click();
check(JSON.stringify(snapshot())===before,"electronics drag undo");
document.querySelector('[data-studio-view="3d"]').click();
check($("studio-status").textContent.includes("電子部品"),"3D electronics preview");
check(document.querySelector('[data-layer="ref-battery"]').checked,"battery visibility preserved in 3D");
document.querySelector('[data-layer="ref-battery"]').click();
document.querySelector('[data-studio-view="2d"]').click();
check(!document.querySelector('[data-electronic="battery"]'),"3D layer change reflected in 2D");
document.querySelector('[data-layer="ref-battery"]').click();
document.querySelector('[data-studio-view="3d"]').click();
const angle=document.querySelector('[data-electronics-field="angle"]');
angle.value=12;angle.dispatchEvent(new Event("change"));
check(snapshot().electronics.battery.angle===12,"3D angle edit");
document.querySelector('[data-studio-view="cad"]').click();
check($("studio-canvas").hidden,"changed electronics blocks stale CAD");
$("electronics-reset").click();
check(JSON.stringify(snapshot())===before,"reset electronics only");
""",
    "shape.html": """
check(gpu && cadLoading, "CAD loader");
await cadLoading;
check(!cadFailed && viewer.cad, "CAD load");
const parts = () => viewer.assembly.children.flatMap(group => group.children.map(mesh => mesh.userData.cad));
check(parts().includes("plate") && parts().includes("bottom") && parts().includes("ref-ball"), "assembled CAD");
check(model.halves.every(half => half.outline === boot.cad_outlines[half.side]), "CAD measurements");
$("cad-internals").click();
check(parts().includes("ref-bmp") && parts().includes("ref-battery") && parts().includes("ref-usb-access")
  && !parts().includes("plate"), "internal parts");
dims = {...dims, height: dims.height+1};
applyModel();
check(!parts().some(Boolean) && $("cad-internals").hidden, "stale CAD shown");
$("reset").click();
check(parts().includes("plate") && !$("cad-internals").hidden, "CAD restore");
$("section").click();
check(parts().includes("bottom") && viewer.renderer.clippingPlanes.length === 1, "CAD section");
""",
}

chrome = shutil.which("google-chrome") or shutil.which("chromium")
with tempfile.TemporaryDirectory() as tmp:
    preview = Path(tmp)/"keyboard"
    shutil.copytree(pages, preview)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=tmp))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for name, code in scripts.items():
            file = preview/name
            script = (
                '<script>(async()=>{try {function check(ok,label){if(!ok)throw Error(label)}\n'
                + code + '\n document.body.dataset.smoke="PASS";'
                '}catch(error){document.body.dataset.smoke="FAIL "+error.message}})();</script>'
            )
            file.write_text(file.read_text(encoding="utf-8").replace("</body>", script+"</body>"), encoding="utf-8")
            run = subprocess.run([
                chrome, "--headless", "--no-sandbox", "--disable-dev-shm-usage", "--use-gl=angle",
                "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--virtual-time-budget=8000",
                "--user-data-dir="+str(Path(tmp)/file.stem), "--dump-dom",
                f"http://127.0.0.1:{server.server_port}/keyboard/{name}",
            ], capture_output=True, text=True, timeout=60)
            if run.returncode or 'data-smoke="PASS"' not in run.stdout:
                print(run.stderr[-2000:])
                print(next((line for line in run.stdout.splitlines() if "<body" in line), "no body"))
                raise SystemExit(f"C4 Pages smoke failed: {name}")
            print(f"C4 Pages smoke: {name} PASS")
    finally:
        server.shutdown()
        server.server_close()
