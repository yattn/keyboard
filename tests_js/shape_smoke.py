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
 for(const [id,width] of [["L_PALM",27.525],["R_PALM",41.8125]]){
  const rect=drawing.querySelector('[data-id="'+id+'"] rect.outline');
  check(+rect.getAttribute("width")===width&&+rect.getAttribute("height")===18&&
        rect.parentNode.querySelector("text").textContent.includes(part(id).cap),"2D "+id);
 }
 check(!$("studio-palm")&&!$("studio-palm-pressed"),"no custom cap controls");
 if(gpu)for(const [i,half] of studio.viewer.assembly.children.entries()){
  const caps=[];half.traverse(mesh=>{if(mesh.material===studio.viewer.materials.palm)caps.push(mesh)});
  check(caps.length===1,"ordinary PALM keycap");
  const geom=caps[0].geometry;geom.computeBoundingBox();
  const {min,max}=geom.boundingBox;
  // The sculpted preview subtracts .45 mm from all keycaps; CAD uses the full envelope.
  const p=part(i===0?"L_PALM":"R_PALM");
  check(Math.abs(max.x-min.x-(p.width-.45))<.0001&&Math.abs(max.z-min.z-(p.height-.45))<.0001,"3D PALM footprint");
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
 const edge=structuredClone(saved);
 edge.electronics.battery.x=-57;importShape(edge);
 const justInside=preview().halves[1].width;
 edge.electronics.battery.x-=1;importShape(edge);
 const widthOver=preview().halves[1].width;
 check(justInside<boot.build_volume[0]&&Math.abs(widthOver-justInside-1)<1e-6,"computed width past print limit");
 check($("studio-warning").textContent.includes("幅 "+(widthOver-boot.build_volume[0]).toFixed(2)+" mm"),"explicit print overrun");
 importShape(saved);
 if(gpu){
  const bad=structuredClone(saved);
  bad.outlines={case:preview().caseProfile};
  bad.candidate.parts.find(p=>p.kind==="ball").y=120;
  importShape(bad);
  const toggle=$("studio-section");
  check(toggle.disabled&&$("studio-warning").textContent.includes("断面を表示できません"),"invalid section explained");
  toggle.click();
  check(!toggle.checked&&studio.viewer.camera.position.toArray().every(Number.isFinite),"no invalid clipping plane");
  $("undo").click();toggle.click();
  check(toggle.checked&&studio.viewer.camera.position.toArray().every(Number.isFinite),"section restored by undo");
  toggle.click();
 }
 const obsolete=structuredClone(saved);
 obsolete.candidate.revision="old";obsolete.candidate.parts=obsolete.candidate.parts.filter(p=>p.kind!=="dpad");
 const prior=JSON.stringify(snapshot());
 let refused=false;try{importShape(obsolete)}catch{refused=true}
 check(refused&&JSON.stringify(snapshot())===prior,"refuse obsolete JSON without altering editor");
 importShape(saved);check(JSON.stringify(snapshot())===JSON.stringify(saved),"shape round trip");
 const rightOnly=saved.candidate.parts.filter(p=>p.side==="right").map(p=>({...p,pair:null}));
 let rejected=false;try{importShape({...saved,candidate:{...saved.candidate,parts:rightOnly}})}catch{rejected=true}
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
