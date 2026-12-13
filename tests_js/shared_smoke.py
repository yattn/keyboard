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
three = two


class TestPages(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Each test phase replaces the HTML served at the same URL.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


scripts = [
    ("2d", two, """
$("fitRight").click();
const target=drawing.querySelector('[data-id="R_BALL"]'),start=target.getScreenCTM();
const first={target,pointerType:"touch",button:0,pointerId:1,clientX:start.e,clientY:start.f,preventDefault(){}};
const savedDraft=localStorage.getItem(storageKey),originalX=part("R_BALL").x;
beginPointer(first);movePointer({...first,clientX:start.e+6});
if(part("R_BALL").x===originalX)throw Error("missing drag preview");
canvas.dispatchEvent(new WheelEvent("wheel",{clientX:start.e+6,clientY:start.f,deltaY:-60}));
movePointer({...first,clientX:start.e-240});finish(first);
if(part("R_BALL").x!==originalX||undo.length||localStorage.getItem(storageKey)!==savedDraft)throw Error("wheel saved rejected drag");
const next=snapshot();next.candidate.name="edited design";
const rows=[
[[1.1642,19.1554],[1.1642,38.4554],[1.1642,57.7554]],
[[22.12,15.0772],[21.4465,34.3654],[20.7729,53.6537]],
[[43.5334,14.1448],[42.0192,33.3853],[40.5049,52.6258]],
[[64.6349,13.1178],[62.4501,32.2937],[60.2653,51.4697]],
[[85.0586,18.2359],[82.2059,37.3239],[79.3531,56.4119]],
[[104.3603,27.0731],[101.0089,46.0799],[97.6575,65.0867]]];
for(const p of next.candidate.parts.filter(p=>p.kind==="key")){
 const [x,y]=rows[p.column][p.row-1],a=[0,2,4.5,6.5,8.5,10][p.column];
 Object.assign(p,{x:p.side==="left"?x:M.round(axis-x),y,angle:p.side==="left"?a:-a});
}
next.dimensions.height=23;
next.electronics.controller.x+=.2;
const transfer=new DataTransfer();
transfer.items.add(new File([JSON.stringify(next)],"keyboard-shape.json",{type:"application/json"}));
$("file").files=transfer.files;
await $("file").onchange();
if($("file").files.length)throw Error("file input not cleared");
const before=snapshot();
try{importShape({...next,electronics:null});throw Error("invalid file accepted")}catch(e){if(e.message==="invalid file accepted")throw e}
if(JSON.stringify(before)!==JSON.stringify(snapshot()))throw Error("invalid import modified state");
change(()=>{const p=data.parts[0];p.x+=.5;M.sync(data.parts,[p.id],axis,p.side)});
if(data.name!=="edited design"||dimensions.height!==23||electronics.controller.x!==boot.default_electronics.controller.x+.2)throw Error("2D import");
"""),
    ("3d", three, """
if(data.name!=="edited design"||dimensions.height!==23||electronics.controller.x!==boot.default_electronics.controller.x+.2)throw Error("2D to 3D");
document.querySelector('[data-studio-view="3d"]').click();
const height=document.querySelector('[data-studio-dimension="height"]');
height.value=24;height.dispatchEvent(new Event("change"));
const angle=document.querySelector('[data-electronics-field="angle"]');angle.value=5;angle.dispatchEvent(new Event("change"));
if(!persist())throw Error("3D save");
"""),
    ("2d-return", two, """
if(data.name!=="edited design"||dimensions.height!==24||electronics.controller.angle!==5||data.parts.find(p=>p.id==="L_C5_R2").angle!==10||Math.abs(data.parts[0].x-1.6642)>1e-8)throw Error("3D to 2D");
let blob,filename;
const url=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
URL.createObjectURL=b=>{blob=b;return url(b)};
HTMLAnchorElement.prototype.click=function(){filename=this.download};
try{$("save").click()}finally{URL.createObjectURL=url;HTMLAnchorElement.prototype.click=click}
const saved=JSON.parse(await blob.text());
if(filename!=="keyboard-shape.json"||saved.dimensions.height!==24||saved.electronics.controller.angle!==5||Object.hasOwn(saved,"palm_caps")||saved.candidate.name!=="edited design")throw Error("common output");
change(()=>{dimensions.height=23;electronics.controller.angle=0});
$("undo").click();if(dimensions.height!==24||electronics.controller.angle!==5)throw Error("undo full shape");
"""),
]
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    site = root / "keyboard"
    site.mkdir()
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(TestPages, directory=temp))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for name, html, code in scripts:
            script = '<script>(async()=>{try {' + code + '\n document.body.dataset.smoke="PASS";}catch(e){document.body.dataset.smoke="FAIL "+e.message;}})();</script>'
            page = site / "index.html"
            page.write_text(html.replace("</body>", script + "</body>"))
            run = subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-webgl",
                "--user-data-dir=" + str(root / "profile"), "--virtual-time-budget=3500", "--dump-dom",
                f"http://127.0.0.1:{server.server_port}/keyboard/"],
                capture_output=True, text=True, timeout=45)
            if run.returncode or 'data-smoke="PASS"' not in run.stdout:
                print(next((line for line in run.stdout.splitlines() if "<body" in line), "no body"))
                raise SystemExit("shared editor smoke failed: " + name)
            print("shared editor smoke: " + name + " PASS")
    finally:
        server.shutdown()
        server.server_close()
