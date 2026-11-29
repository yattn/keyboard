"""Round trip both editors on one HTTP origin with a persistent browser profile."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

chrome = shutil.which("google-chrome") or shutil.which("chromium")
two = Path("generated/calibration.html").read_text()
three = Path("generated/shape.html").read_text()
scripts = [
    ("2d", two, """
const next=snapshot();next.candidate.name="C3 round trip";
next.candidate.parts[0].angle=2;next.dimensions.height=23;
next.palm_caps={left:"B",right:"B"};
const transfer=new DataTransfer();
transfer.items.add(new File([JSON.stringify(next)],"keyboard-shape.json",{type:"application/json"}));
$("file").files=transfer.files;
await $("file").onchange();
if($("file").files.length)throw Error("file input not cleared");
const before=snapshot();
try{importShape({...next,palm_caps:{left:"B",right:"D"}});throw Error("invalid file accepted")}catch(e){if(e.message==="invalid file accepted")throw e}
if(JSON.stringify(before)!==JSON.stringify(snapshot()))throw Error("invalid import modified state");
change(()=>{data.parts[0].x+=.5});
if(data.name!=="C3 round trip"||dimensions.height!==23||palmPreset!=="B")throw Error("2D import");
$("saveVariant").click();
"""),
    ("3d", three, """
if(candidate.name!=="C3 round trip"||dims.height!==23||palmPreset!=="B")throw Error("2D to 3D");
$("value-height").value=24;
$("value-height").dispatchEvent(new Event("input"));
$("palm-cap").value="D";$("palm-cap").dispatchEvent(new Event("change"));
if(!persist())throw Error("3D save");
"""),
    ("2d-return", two, """
if(data.name!=="C3 round trip"||dimensions.height!==24||palmPreset!=="D"||data.parts[0].angle!==2||Math.abs(data.parts[0].x-base.parts[0].x-.5)>1e-8)throw Error("3D to 2D");
let blob,filename;
const url=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
URL.createObjectURL=b=>{blob=b;return url(b)};
HTMLAnchorElement.prototype.click=function(){filename=this.download};
try{$("save").click()}finally{URL.createObjectURL=url;HTMLAnchorElement.prototype.click=click}
const saved=JSON.parse(await blob.text());
if(filename!=="keyboard-shape.json"||saved.dimensions.height!==24||saved.palm_caps.left!=="D"||saved.candidate.name!=="C3 round trip")throw Error("common output");
$("variants").value="v:C3 round trip";$("restoreVariant").click();
if(dimensions.height!==23||palmPreset!=="B")throw Error("variant restore");
$("undo").click();if(dimensions.height!==24||palmPreset!=="D")throw Error("undo full shape");
"""),
]
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=temp))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for name, html, code in scripts:
            script = '<script>(async()=>{try {' + code + '\n document.body.dataset.smoke="PASS";}catch(e){document.body.dataset.smoke="FAIL "+e.message;}})();</script>'
            page = root / (name + ".html")
            page.write_text(html.replace("</body>", script + "</body>"))
            run = subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-webgl",
                "--user-data-dir=" + str(root / "profile"), "--virtual-time-budget=3500", "--dump-dom",
                f"http://127.0.0.1:{server.server_port}/{page.name}"],
                capture_output=True, text=True, timeout=45)
            if run.returncode or 'data-smoke="PASS"' not in run.stdout:
                print(next((line for line in run.stdout.splitlines() if "<body" in line), "no body"))
                raise SystemExit("shared editor smoke failed: " + name)
            print("shared editor smoke: " + name + " PASS")
    finally:
        server.shutdown()
        server.server_close()
