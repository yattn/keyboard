"""Exercise the generated WebGL editor and its non-WebGL fallback."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

source = Path("generated/calibration.html").read_text(encoding="utf-8")
chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
if not chrome:
    raise SystemExit("Set CHROME_BIN to a Chromium browser executable.")

test = r"""
<script>
(async()=>{
try{
 const check=(ok,label)=>{if(!ok)throw Error(label)};
 const view=name=>document.querySelector('[data-studio-view="'+name+'"]').click();
 const field=(key,n)=>{const el=document.querySelector('[data-studio-dimension="'+key+'"]');el.value=n;el.dispatchEvent(new Event("change"))};
 view("3d");
 const gpu=Boolean(studio.viewer);
 check(gpu===__EXPECT_WEBGL__,"renderer");
 check(data.name==="キーボード設計"&&data.parts.length===45&&studio.model.ball.diameter===40,"trial C4");
 check(dimensions.height===boot.default_dimensions.height&&Math.abs(studio.model.ballBottom-(dimensions.height+dimensions.exposure-studio.model.ball.diameter))<1e-8,"default dimensions");
 const original=JSON.stringify(data.parts);
 const symmetry=()=>{const [l,r]=studio.model.halves;check(Math.abs(l.width-r.width)<1e-8&&Math.abs(l.depth-r.depth)<1e-8,"symmetric dimensions")};
 symmetry();
 const standardPalms=()=>data.parts.filter(p=>p.kind==="palm").every(p=>p.cap==="1.5U"&&p.width===27.525&&p.height===18);
 check(standardPalms(),"standard 1.5U PALM");
 check(!$("studio-palm")&&!$("studio-palm-pressed"),"no custom cap controls");
 if(gpu)for(const half of studio.viewer.assembly.children){
  let caps=0;half.traverse(mesh=>{if(mesh.material===studio.viewer.materials.palm)caps++});
  check(caps===1,"ordinary PALM keycap");
 }
 if(gpu){
  const groups=studio.viewer.assembly.children;
  const count=half=>{let n=0;half.traverse(mesh=>{if(mesh.material===studio.viewer.materials.dpad)n++});return n};
  check(count(groups[0])===2&&count(groups[1])===0,"D-pad in left 3D preview only");
 }
 const width=studio.model.halves[0].width;field("margin",7);
 // The AA bay determines the inner edge; a larger key margin moves the outer edge only.
 check(dimensions.margin===7&&studio.model.halves[0].width>width,"width adjustment");symmetry();
 field("wall",2.1);check(dimensions.wall===2.1&&studio.model.caseWall===2.1,"wall edit");
  $("undo").click();check(dimensions.wall===boot.default_dimensions.wall,"wall undo");
  field("height",12);check($("studio-warning").textContent.includes("下に出ます"),"height warning");
 field("height",18);check(studio.model.ballBottom===3,"ball bottom");
 check(JSON.stringify(data.parts)===original,"layout unchanged");
 if(gpu){
  const viewer=studio.viewer;
  const pcbLayer=document.querySelector('[data-layer="ref-pcb"]');
  check(!pcbLayer.disabled,"editable PCB layer available");
  pcbLayer.click();
  for(const half of viewer.assembly.children){
   const mesh=half.children.find(m=>m.userData.previewPCB);
   check(mesh&&Math.abs(mesh.position.y-(studio.model.pcbTop-studio.model.pcbThickness))<1e-8,"PCB preview at board height");
  }
  pcbLayer.click();
  document.querySelector('[data-studio-camera="top"]').click();viewer.draw();
  check(viewer.renderer.info.render.triangles>1000,"WebGL triangles");
  document.querySelector('[data-studio-side="left"]').click();check(viewer.halves.length===1&&viewer.halves[0].side==="left","left view");
  $("studio-section").click();check(viewer.halves[0].side==="right"&&viewer.renderer.clippingPlanes.length===1,"section");
  $("studio-section").click();check(viewer.halves[0].side==="left"&&viewer.renderer.clippingPlanes.length===0,"return from section");
 }else{check($("studio-canvas").hidden&&$("studio-status").textContent.includes("WebGL"),"fallback");view("2d");check(!$("stage").hidden,"2D fallback usable")}
 check(! $("studio-trial")&&!Object.hasOwn(boot,"trials"),"no obsolete built-in layouts");
 const confirmBefore=window.confirm;
 try{window.confirm=()=>true;$("reset").click()}finally{window.confirm=confirmBefore}
 check(dimensions.height===boot.default_dimensions.height&&JSON.stringify(data.parts)===original,"restore registered design");
 field("height",26);$("studio-reset-dimensions").click();check(dimensions.height===boot.default_dimensions.height,"dimensions reset");
 const saved=snapshot();
 const legacy=structuredClone(saved);
 legacy.candidate.revision="a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f";
 legacy.palm_caps={left:"C",right:"C"};legacy.dimensions.palm=14.5;
 for(const p of legacy.candidate.parts.filter(p=>p.kind==="palm"))Object.assign(p,{cap:null,width:28,height:20});
 importShape(legacy);check(standardPalms()&&!Object.hasOwn(snapshot(),"palm_caps"),"legacy PALM migrated");
 importShape(saved);check(JSON.stringify(snapshot())===JSON.stringify(saved),"shape round trip");
 const rightOnly=saved.candidate.parts.filter(p=>p.side==="right").map(p=>({...p,pair:null}));
 let rejected=false;try{importShape({...saved.candidate,parts:rightOnly})}catch{rejected=true}
 check(rejected&&JSON.stringify(snapshot())===JSON.stringify(saved),"right-only shape rejected");
 check(persist(),"persist");
 document.body.dataset.smoke="PASS";
}catch(e){document.body.dataset.smoke="FAIL "+e.message}
})();
</script>
"""
restart = r"""
<script>
document.body.dataset.smoke = data.parts.filter(p=>p.kind==="palm").length===2&&dimensions.height===boot.default_dimensions.height
 ? "PASS" : "FAIL shape restore after restart";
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
