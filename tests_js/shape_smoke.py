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
 const palm=id=>{$("studio-palm").value=id;$("studio-palm").dispatchEvent(new Event("change"))};
 const trial=id=>{$("studio-trial").value=id;$("studio-trial").dispatchEvent(new Event("change"))};
 view("3d");
 const gpu=Boolean(studio.viewer);
 check(gpu===__EXPECT_WEBGL__,"renderer");
 check(data.name==="Prototype C4 - PALM mechanical fit"&&data.parts.length===44&&studio.model.ball.diameter===40,"trial C4");
 check(dimensions.height===20&&studio.model.ballBottom===5&&palmPreset==="C","default dimensions");
 const original=JSON.stringify(data.parts);
 const symmetry=()=>{const [l,r]=studio.model.halves;check(Math.abs(l.width-r.width)<1e-8&&Math.abs(l.depth-r.depth)<1e-8,"symmetric dimensions")};
 symmetry();
 for(const [id,angle] of [["A",0],["B",5],["C",10],["D",15]]){
  palm(id);check(palmPreset===id,"PALM preset");
  if(gpu)for(const half of studio.viewer.assembly.children){
   const cap=half.children.find(mesh=>mesh.material===studio.viewer.materials.palm);
   check(cap.rotation.x===0&&cap.rotation.z===0,"vertical PALM mount");
   const v=cap.geometry.getAttribute("position"),slope=Math.tan(angle*Math.PI/180);
   for(let i=2*v.count/3;i<v.count;i++)check(Math.abs(v.getY(i)-(dimensions.palm-v.getZ(i)*slope))<1e-5,"PALM tilt");
  }
 }
 field("palm",7);
 check(studio.model.palms.get("L_PALM").fit.stemClearance<0&&$("studio-warning").textContent.includes("静止時のステム"),"low PALM warning");
 const beforePress=JSON.stringify(snapshot());
 $("studio-palm-pressed").click();
 check(studio.model.palmTravel===4&&JSON.stringify(snapshot())===beforePress,"bottom out only view");
 $("studio-palm-pressed").click();
 field("palm",0);check($("studio-warning").textContent.includes("PALMの接触面"),"contact plane warning");
 palm("A");check(!$("studio-warning").textContent.includes("PALMの接触面"),"flat cap");
 const width=studio.model.halves[0].width;field("side",7);
 check(Math.abs(studio.model.halves[0].width-width-6)<1e-8,"width adjustment");symmetry();
 field("height",12);check($("studio-warning").textContent.includes("下に出ます"),"height warning");
 field("height",18);check(studio.model.ballBottom===3,"ball bottom");
 check(JSON.stringify(data.parts)===original,"layout unchanged");
 if(gpu){
  const viewer=studio.viewer;
  document.querySelector('[data-studio-camera="top"]').click();viewer.draw();
  check(viewer.renderer.info.render.triangles>1000,"WebGL triangles");
  document.querySelector('[data-studio-side="left"]').click();check(viewer.halves.length===1&&viewer.halves[0].side==="left","left view");
  $("studio-section").click();check(viewer.halves[0].side==="right"&&viewer.renderer.clippingPlanes.length===1,"section");
  $("studio-section").click();check(viewer.halves[0].side==="left"&&viewer.renderer.clippingPlanes.length===0,"return from section");
 }else{check($("studio-canvas").hidden&&$("studio-status").textContent.includes("WebGL"),"fallback");view("2d");check(!$("stage").hidden,"2D fallback usable")}
 palm("D");trial("A");check(studio.model.ball.diameter===34&&palmPreset==="D","trial A retains PALM");symmetry();
 trial("B");check(data.name===boot.trials.B.name,"trial B");symmetry();
 trial("C");check(dimensions.height===20&&palmPreset==="C","restore C4");
 field("height",26);palm("B");$("studio-reset-dimensions").click();check(dimensions.height===20&&palmPreset==="C","dimensions reset");
 palm("D");
 const saved=snapshot(),{palm_caps,...legacy}=saved;
 importShape(legacy);check(palmPreset==="A","legacy flat PALM");
 try{importShape({...saved,palm_caps:{left:"D",right:"C"}});throw Error("invalid accepted")}catch(e){check(e.message!=="invalid accepted","reject invalid")}
 importShape(saved);check(palmPreset==="D","shape round trip");
 const rightOnly=saved.candidate.parts.filter(p=>p.side==="right").map(p=>({...p,pair:null}));
 importShape({...saved.candidate,parts:rightOnly});
 check(studio.model.palms.size===1&&studio.model.halves[0].side==="right","right-only shape");
 check(persist(),"persist");
 document.body.dataset.smoke="PASS";
}catch(e){document.body.dataset.smoke="FAIL "+e.message}
})();
</script>
"""
restart = r"""
<script>
document.body.dataset.smoke = palmPreset==="D"&&studio.model.palms.size===1&&dimensions.height===20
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
