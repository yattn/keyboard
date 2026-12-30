"""Check the CAD imported by the deployed 2D and 3D editors."""
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import shutil
import sys
import subprocess
import tempfile
import threading

pages = Path(sys.argv[1]) if len(sys.argv)>1 else Path("generated/pages")
integration = Path(sys.argv[2]) if len(sys.argv)>2 else Path("generated/c4-dpad")
generation = sha256((integration/"integration-report.json").read_bytes()).hexdigest()
models = pages/"cad-models"/generation
for source in integration.glob("*.stl"):
    if source.name.startswith("print-dpad-"):
        assert not (models/source.name).exists(), source.name  # print files are not editor meshes
    else:
        assert (models/source.name).read_bytes() == source.read_bytes(), source.name
for name in ("c4-clearance-assembly.step", "keyboard-shape.json", "integration-report.json"):
    assert (models/name).read_bytes() == (integration/name).read_bytes(), name

for name, view in (("shape.html", "3d"), ("cad.html", "cad")):
    redirect = (pages/name).read_text(encoding="utf-8")
    assert "./?view="+view in redirect and "http-equiv=\"refresh\"" in redirect
    assert len(redirect) < 1000
assert not (pages/"cad-viewer.js").exists()

report = json.loads((integration/"integration-report.json").read_bytes())
assert report["case_closure"]["type"] == "blind square press fit"
shaft = report["mechanical_trial"]["press_fit"]["shaft_mm"]
aa = report["left"]["placement"]["aa_hatch"]
assert aa == report["right"]["placement"]["aa_hatch"]
scripts = {
    "index.html": """
check(document.querySelectorAll("#drawing [data-case-side]").length === 2, "case outlines");
{
 const root=document.querySelector('[data-studio-view="pcb"]');
 const drawCount=selector=>drawing.querySelectorAll(selector).length;
 const copper=face=>drawCount('[data-pcb-copper="'+face+'"]');
 root.click();
 check(!$("stage").hidden&&$("studio-stage").hidden&&$("editPanel").hidden,"integrated read-only PCB");
 if(boot.pcb){
  const drills=Object.values(boot.pcb.sides).reduce((n,half)=>n+half.holes.length,0);
  check(drawCount("[data-pcb-outline]")===2&&drills>260&&drawCount("[data-pcb-hole]")===drills,"KiCad boards and drills");
  check(copper("front")===2&&copper("back")===2&&drawCount('[data-pcb-part="U1"]')===2,"both faces and actual BMP placements");
  check(drawCount('[data-pcb-part="J201"][data-pcb-face="back"]')===1&&$("status").textContent.includes("通電不可"),"right FPC and non-production status");
  check(drawCount('[data-pcb-part="BT1"]')===2&&!$("pcb-checks").textContent.includes("BT1"),"AA wire pads on both halves");
  for(const i of [23,24,25,26]){
   check(drawCount('[data-pcb-part="D'+i+'"][data-pcb-face="back"]')===1,"D-pad diode on back");
   check(!drawCount('[data-pcb-part="SW'+i+'"]')&&$("pcb-checks").textContent.includes("SW"+i),"do not show trial contacts as wired");
  }
  check(Boolean(drawCount('[data-pcb-kind="traces"]'))===boot.pcb.routed,"only routed board has copper traces");
  check($("pcb-checks").textContent.includes(boot.pcb.routed?"DRC 0件":"DRC未実施"),"real routed versus placement-only verification");
  document.querySelector('[data-pcb-layer="back"]').click();
  check(copper("front")===0&&copper("back")===2,"back copper from the same side of the board");
  document.querySelector('[data-pcb-layer="front"]').click();
  check(copper("back")===0&&copper("front")===2,"front copper only");
  document.querySelector('[data-pcb-layer="both"]').click();
  $("pcb-case").click();
  check(!drawCount("[data-case-side]"),"case overlay off without hiding the boards");
  $("pcb-case").click();
  const before=JSON.stringify(snapshot());
  const pcbTransform=()=>drawing.querySelector('[data-pcb-side="right"]').getAttribute("transform");
  const flat=pcbTransform();
  change(()=>{dimensions.right_rotation+=7;dimensions.gap+=3});
  check(copper("front")===2&&pcbTransform()!==flat,"desk posture preserves and transforms the PCB");
  const [wx,wy]=ShapeModel.worldPoint(frames.right,42,53);
  const testPoint=svg.createSVGPoint();testPoint.x=42;testPoint.y=53;
  const rendered=testPoint.matrixTransform(drawing.querySelector('[data-pcb-side="right"]').transform.baseVal.consolidate().matrix);
  // SVGPoint's native float coordinates round a second time after the transform.
  const alignmentError=Math.hypot(wx-rendered.x,wy-rendered.y);
  check(alignmentError<.0001,"PCB transform uses the common enclosure coordinates: "+alignmentError);
  $("undo").click();
  check(JSON.stringify(snapshot())===before,"undo view posture");
  change(()=>{dimensions.height+=.1});
  check(!copper("front")&&!drawCount("[data-pcb-part]")&&!drawCount("[data-pcb-outline]")&&
    drawCount("[data-pcb-approximate]")===2&&$("pcb-checks").textContent==="","edited geometry cannot display stale board or DRC");
  $("undo").click();
  check(copper("front")===2&&JSON.stringify(snapshot())===before,"undo restores matching generated PCB");
 }else check(!drawCount("[data-pcb-outline]")&&$("status").textContent.includes("生成結果なし"),"no fabricated PCB when missing");
 document.querySelector('[data-studio-view="2d"]').click();
 check(!$("editPanel").hidden&&$("pcb-controls").hidden&&$("pcb-checks").hidden,"return to editor");
}
const hole=()=>document.querySelector("#drawing [data-id^='R_C'] rect:nth-of-type(2)");
const originalCut=boot.switch_cutout;boot.switch_cutout=originalCut+.2;draw();
check(Number(hole().getAttribute("width"))===originalCut+.2,"2D MX cutout follows changed CAD setting");
boot.switch_cutout=originalCut;draw();
const original = snapshot();
change(() => {const p=data.parts[0];p.y += .2;M.sync(data.parts,[p.id],axis,p.side)});
check(document.querySelectorAll("#drawing [data-case-side]").length===2, "edited outline present");
importShape(original);
check(document.querySelectorAll("#drawing [data-case-side]").length === 2, "round trip");
const before = JSON.stringify(snapshot());
const area=poly=>Math.abs(poly.reduce((s,p,i)=>{const q=poly[(i+1)%poly.length];return s+p[0]*q[1]-p[1]*q[0]},0)/2);
const actual=ShapeModel.previewModel(boot,data,dimensions,electronics);
const [floorArea,upperArea]=__AREAS__;
const matchesShell=h=>Math.abs(area(h.outline)-floorArea)<.001&&Math.abs(area(h.outline)-upperArea)<.001;
check(actual.halves.every(matchesShell),"shared CAD floor and upper outline");
if(boot.default_outlines?.case){
  const manual=ShapeModel.previewModel({...boot,cad_outlines:null},data,dimensions,electronics);
  check(manual.halves.every(matchesShell),"manual outline matches the regenerated shell");
}
const registered=JSON.parse(before), e=registered.electronics;
const broken=structuredClone(registered);broken.electronics.controller.header_gap=8;
importShape(broken);
check(!$("electronics-visible").checked && $("studio-warning").textContent.includes("USB"),"electronic warning visible outside edit mode");
const thin=structuredClone(registered);thin.dimensions.wall=boot.minimum_wall-.1;
importShape(thin);
check($("studio-warning").textContent.includes("上縁"),"thin wall warns without losing the editable design");
importShape(registered);
const calibration=$("cal"), localCalibration=calibration.valueAsNumber===5?6:5;
calibration.value=localCalibration;calibration.dispatchEvent(new Event("change"));
importShape(registered);check(data.view.px_per_mm===localCalibration,"import preserves screen calibration");
calibration.value=registered.candidate.view.px_per_mm;calibration.dispatchEvent(new Event("change"));
const ball=registered.candidate.parts.find(p=>p.kind==="ball");
const opening=document.querySelector("[data-ball-opening=right]");
check(Number(opening?.getAttribute("r"))===ball.diameter/2+boot.orbit.ball_opening_radial_clearance_mm,"full circular opening in 2D");
const hatch=ShapeModel.electronicsBoxes(e,boot.electronics_spec,boot.electronics_floor,registered.dimensions.height,axis,"right").find(b=>b.name==="hatch");
check(hatch.z0===0&&hatch.z1===boot.electronics_floor,"battery hatch in floor, not deck");
const capSelector='#drawing [data-id]:not([data-id="'+ball.id+'"])';
document.querySelector('[data-studio-view="3d"]').click();
check(!$("studio-stage").hidden && $("stage").hidden && !$("studio-canvas").hidden, "3D in same document");
check(JSON.stringify(snapshot()) === before, "switch preserves state");
const field = document.querySelector('[data-studio-dimension="height"]');
field.value = registered.dimensions.height+1;
field.dispatchEvent(new Event("change"));
check(snapshot().dimensions.height === registered.dimensions.height+1, "shared dimension edit");
document.querySelector('[data-studio-view="cad"]').click();
check($("studio-canvas").hidden && $("studio-status").textContent.includes("再生成"), "stale CAD blocked");
$("undo").click();
check(snapshot().dimensions.height === registered.dimensions.height, "same undo history");
document.querySelector('[data-studio-view="2d"]').click();
check(!$("stage").hidden && $("studio-stage").hidden, "return to 2D");
check(JSON.stringify(snapshot()) === before, "same document state restored");
const gap=document.querySelector('[data-studio-dimension="gap"]');
const newGap=registered.dimensions.gap===50?51:50;
gap.value=newGap;gap.dispatchEvent(new Event("change"));
const pathXs=side=>Array.from(drawing.querySelector('[data-case-side="'+side+'"]').points,p=>p.x);
check(Math.abs(Math.min(...pathXs("right"))-Math.max(...pathXs("left"))-newGap)<1e-6,"2D uses physical gap");
document.querySelector('[data-studio-view="3d"]').click();
const [left,right]=studio.model.halves;
const xs=h=>h.outline.map(([x,y])=>ShapeModel.worldPoint(h,x,y)[0]);
check(Math.abs(Math.min(...xs(right))-Math.max(...xs(left))-newGap)<1e-6,"3D uses same gap");
check(! $("studio-download-panel").hidden,"posture gap keeps registered CAD available");
$("undo").click();document.querySelector('[data-studio-view="2d"]').click();
check(JSON.stringify(snapshot())===before,"gap undo");
 const rotation=document.querySelector('[data-studio-dimension="right_rotation"]');
 const newAngle=dimensions.right_rotation===25?24:25;
 rotation.value=newAngle;rotation.dispatchEvent(new Event("change"));
 check(dimensions.right_rotation===newAngle&&studio.model.halves[1].rotation===newAngle,"independent rotation");
 check(! $("studio-download-panel").hidden,"rotation keeps CAD available");
 const q=worldPart(part("R_BALL"));
 check(q.angle===newAngle&&JSON.stringify(data.parts)===JSON.stringify(registered.candidate.parts),"2D posture keeps geometry");
 // Actual 2D pointer move under a rotated posture, with native capture stubbed.
 const key=part("R_C0_R2"),startKey=DesignerModel.clone(key),keyScreen=(x,y)=>{const t=svg.createSVGPoint();t.x=x;t.y=y;return t.matrixTransform(svg.getScreenCTM())};
 const w0=worldPart(key),[wx,wy]=ShapeModel.worldPoint(frames.right,key.x+2,key.y);
 const a0=keyScreen(w0.x,w0.y),a1=keyScreen(wx,wy);
 const targetKey=drawing.querySelector('[data-id="R_C0_R2"]');
 svg.setPointerCapture=()=>{};svg.hasPointerCapture=()=>false;
 const eventAt=(point,target)=>({target,clientX:point.x,clientY:point.y,button:0,pointerType:"mouse",pointerId:888,shiftKey:false,preventDefault(){}});
 beginPointer(eventAt(a0,targetKey));movePointer(eventAt(a1,svg));finish(eventAt(a1,svg));
 check(Math.abs(part("R_C0_R2").x-startKey.x-2)<.001&&Math.abs(part("R_C0_R2").y-startKey.y)<.001,"rotated mouse inverse coordinates");
 $("undo").click();
 $("undo").click();check(JSON.stringify(snapshot())===before,"rotation undo");
 $("outlineTools").open=true;outlineText();draw();
 const guide=[...drawing.querySelectorAll('polygon[stroke="#ff9a00"]')].at(-1).points;
 const coords=$("outlinePoints").value.trim().split("\\n").map(line=>line.split(" ").map(Number));
 check(guide.length===coords.length&&coords.every(([x,y],i)=>{
   const [u,v]=ShapeModel.worldPoint(frames.right,x,y);
   return Math.hypot(guide[i].x-u,guide[i].y-v)<.0001;
 }),"manual outline guide matches editable vertices");
 // On a registered manual design, make a real edit rather than reapplying it.
 if(registered.outlines?.case){
   const points=registered.outlines.case.map(([x,y])=>[x+.1,y]);
   $("outlinePoints").value=points.map(p=>p.join(" ")).join("\\n");
 }
 $("outlineApply").click();
 check(snapshot().outlines?.case?.length>=3,"manual outline saved");
 check($("studio-download-panel").hidden,"manual outline invalidates registered CAD");
 const savedManual=snapshot();
 $("outlineAuto").click();check(!snapshot().outlines?.case,"automatic reset");
 importShape(savedManual);check(JSON.stringify(snapshot().outlines)===JSON.stringify(savedManual.outlines),"manual outline import");
 importShape(registered);check(JSON.stringify(snapshot())===before,"manual outline reset round trip");
 $("outlineTools").open=false;
document.querySelector('[data-studio-view="cad"]').click();
await new Promise((resolve,reject)=>{
 let tries=0;const timer=setInterval(()=>{
  if(!$("studio-canvas").hidden){clearInterval(timer);resolve();}
  else if(++tries>100){clearInterval(timer);reject(Error("studio CAD load"));}
 },50);
});
const cupLayer = document.querySelector('[data-layer="cup"]');
check(!document.querySelector('[data-layer="plate"]') &&
      document.querySelector('[data-layer="upper"]') &&
      cupLayer && cupLayer.checked && !cupLayer.disabled, "detachable bowl layer enabled in CAD");
const registeredSTL = Object.values(boot.cad_meshes).flatMap(half=>Object.values(half).map(part=>new URL(part.url, location.href).href));
const downloads = [...$("studio-downloads").querySelectorAll("a")].map(a=>a.href).filter(url=>url.endsWith(".stl"));
check(!$("studio-layers").hidden && JSON.stringify(downloads.sort())===JSON.stringify(registeredSTL.sort()),
      "one download per registered CAD mesh");
check([...$("studio-downloads").querySelectorAll("a")].every(a=>a.href.includes("/cad-models/__GENERATION__/")),"all CAD downloads versioned");
const stage3D=$("studio-stage");
stage3D.style.width="296px";
check($("studio-status").getBoundingClientRect().right<=stage3D.querySelector(".zoom").getBoundingClientRect().left,"CAD status clears zoom controls");
stage3D.style.removeProperty("width");
rotation.value=newAngle;rotation.dispatchEvent(new Event("change"));
const rightGroup=studio.viewer.assembly.children[1];
const size=new Shape3D.Box3().setFromObject(rightGroup,true).getSize(new Shape3D.Vector3());
check($("studio-metrics").textContent.includes([size.x,size.z,size.y].map(n=>n.toFixed(2)).join(" × ")),"rotated CAD width, depth and height");
$("undo").click();
document.querySelector('[data-layer="ref-bmp"]').click();
check(document.querySelector('[data-layer="ref-bmp"]').checked, "CAD layer toggle");
check(JSON.stringify(snapshot()) === before, "view layers are not design edits");
document.querySelector('[data-studio-view="2d"]').click();
check(document.querySelector('[data-layer="ref-bmp"]').checked &&
 document.querySelectorAll('[data-electronics-view="controller"]').length===2,"CAD layer preserved in 2D");
check(document.querySelector('[data-layer="fit-board"]').disabled && cupLayer.disabled,
      "CAD-only layers unavailable in 2D");
check(!document.querySelector('[data-layer="ref-pcb"]').disabled,"PCB envelope available in 2D");
document.querySelector('[data-layer="ref-caps"]').click();
check(!document.querySelector(capSelector),"2D cap layer hidden");
document.querySelector('[data-layer="ref-caps"]').click();
check(document.querySelector(capSelector),"2D cap layer restored");
const priorLayers=[...document.querySelectorAll("[data-layer]")].map(x=>x.checked);
$("electronics-visible").click();
$("electronics-visible").click();
check(JSON.stringify([...document.querySelectorAll("[data-layer]")].map(x=>x.checked))===JSON.stringify(priorLayers),"restore pre-edit layers");
$("electronics-visible").click();
check(document.querySelectorAll("[data-electronic]").length===4,"both halves electronic overlay");
const number=document.querySelector('[data-electronics-field="x"]');
const oldContour=document.querySelector('[data-case-side="right"]').getAttribute("points");
const movedX=e.controller.x+1;
number.value=movedX;number.dispatchEvent(new Event("change"));
check(snapshot().electronics.controller.x===movedX,"electronics number edit");
check(document.querySelector('[data-case-side="right"]'),"case remains visible during edits");
number.value=-1000;number.dispatchEvent(new Event("change"));
const expectedWarning=registered.outlines?.case?"手動筐体外形が部品包絡を含みません":"許容外";
check($("studio-warning").textContent.includes(expectedWarning),"out-of-case warning: "+$("studio-warning").textContent);
$("undo").click();
$("undo").click();
check(snapshot().electronics.controller.x===e.controller.x,"electronics undo");
check(document.querySelector('[data-case-side="right"]').getAttribute("points")===oldContour,"contour restored");
const target=document.querySelector('[data-electronic="battery"][data-side="left"]');
check(getComputedStyle(target.querySelector("rect")).pointerEvents!=="none","editable electronic receives pointer events");
const point=svg.createSVGPoint();[point.x,point.y]=ShapeModel.worldPoint(frames.left,axis-e.battery.x,e.battery.y);
const screen=point.matrixTransform(svg.getScreenCTM());
const event={target,button:0,pointerType:"touch",pointerId:123,clientX:screen.x,clientY:screen.y,preventDefault(){}};
beginPointer(event);
[point.x,point.y]=ShapeModel.worldPoint(frames.left,axis-e.battery.x+2,e.battery.y+1);
const next=point.matrixTransform(svg.getScreenCTM());
movePointer({...event,clientX:next.x,clientY:next.y});
finish(event);
check(snapshot().electronics.battery.x<e.battery.x&&snapshot().electronics.battery.y>e.battery.y,"left drag mirrors right");
$("undo").click();
check(JSON.stringify(snapshot())===before,"electronics drag undo");
check(document.querySelector('[data-case-side="right"]').getAttribute("points")===oldContour,"outline undo");
document.querySelector('[data-studio-view="3d"]').click();
check($("studio-status").textContent.includes("電子部品"),"3D electronics preview");
check(document.querySelector('[data-layer="ref-battery"]').checked,"battery visibility preserved in 3D");
document.querySelector('[data-layer="ref-battery"]').click();
document.querySelector('[data-studio-view="2d"]').click();
check(!document.querySelector('[data-electronic="battery"]'),"3D layer change reflected in 2D");
document.querySelector('[data-layer="ref-battery"]').click();
document.querySelector('[data-studio-view="3d"]').click();
document.querySelector('[data-studio-camera="top"]').click();
const view=studio.viewer,cvs=$("studio-canvas"),mesh=view.assembly.children.flatMap(g=>g.children).find(m=>m.userData.electronic==="battery"&&m.userData.side==="right");
view.assembly.updateMatrixWorld(true);
view.camera.updateMatrixWorld();
for(const direction of [[1,0,0],[0,0,1],[0,.01,1]]){
 view.fit(new Shape3D.Vector3(...direction).normalize());
 view.camera.updateMatrixWorld();
 const r=cvs.getBoundingClientRect();
 check(view.planePoint({clientX:r.left+r.width/2,clientY:r.top+r.height/2},1)===null,"unstable drag projection");
}
view.preset("top");view.camera.updateMatrixWorld();
const center=mesh.getWorldPosition(new Shape3D.Vector3());
const screenPoint=p=>{const q=p.clone().project(view.camera),r=cvs.getBoundingClientRect();return {clientX:Math.round(r.left+(q.x+1)*r.width/2),clientY:Math.round(r.top+(1-q.y)*r.height/2)}};
// PointerEvent coordinates can be quantized to CSS pixels. In the orthographic
// top view, independently unproject the actual event positions to get the
// expected layout-space displacement instead of assuming exact millimetres.
const pointer=(type,p,shiftKey=false,pointerType="mouse")=>new PointerEvent(type,{...screenPoint(p),pointerId:456,pointerType,button:0,buttons:type==="pointerup"?0:1,bubbles:true,shiftKey});
// Project onto the battery top, not the middle of the camera's depth range.
// The top preset has a small nonzero tilt, so absolute X/Z coordinates depend on height.
const worldPoint=(event,height)=>{
  const r=cvs.getBoundingClientRect(),x=(event.clientX-r.left)*2/r.width-1,y=1-(event.clientY-r.top)*2/r.height;
  const near=new Shape3D.Vector3(x,y,-1).unproject(view.camera);
  const far=new Shape3D.Vector3(x,y,1).unproject(view.camera);
  return near.lerp(far,(height-near.y)/(far.y-near.y));
};
const top=box=>new Shape3D.Box3().setFromObject(box).max.y;
const surface=top(mesh);
const capture=cvs.setPointerCapture;cvs.setPointerCapture=()=>{};
const startEvent=pointer("pointerdown",center),start=worldPoint(startEvent,surface);
cvs.dispatchEvent(startEvent);
check(!view.controls.enabled && $("electronics-kind").value==="battery","3D battery picked");
const end=center.clone().add(new Shape3D.Vector3(2,0,1)),moveEvent=pointer("pointermove",end);
const delta=worldPoint(moveEvent,surface).sub(start);
check(delta.x>0 && delta.z>0,"3D drag has nonzero displacement on both axes");
cvs.dispatchEvent(moveEvent);
cvs.dispatchEvent(pointer("pointerup",end));
const dragged=snapshot().electronics.battery;
const [du,dv]=ShapeModel.localVector(studio.model.halves[1],delta.x,delta.z);
check(Math.abs(dragged.x-e.battery.x-du)<.002&&Math.abs(dragged.y-e.battery.y-dv)<.002,"3D pointer drag: actual "+JSON.stringify([dragged.x-e.battery.x,dragged.y-e.battery.y])+" expected "+JSON.stringify([delta.x,delta.z]));
check(view.controls.enabled,"3D drag releases orbit controls");
$("undo").click();check(JSON.stringify(snapshot())===before,"3D drag undo");
// Shift+drag rotates the selected part around its editable origin. Check
// both halves: left rotation must update the mirrored right pose.
for(const side of ["right","left"]){
  view.camera.updateMatrixWorld();
  const battery=view.assembly.children.flatMap(g=>g.children).find(m=>m.userData.electronic==="battery"&&m.userData.side===side);
  const pivot=battery.getWorldPosition(new Shape3D.Vector3());
  const posture=studio.model.halves.find(h=>h.side===side).rotation;
  const direction=(posture+(side==="left"?-1:1)*e.battery.angle)*Math.PI/180;
  const endAt=offset=>pivot.clone().add(new Shape3D.Vector3(12*Math.cos(direction+offset),0,12*Math.sin(direction+offset)));
  const touch=side==="right", shift=!touch, type=touch?"touch":"mouse";$("electronics-turn").checked=touch;
  const first=pointer("pointerdown",endAt(0),shift,type);
  const last=pointer("pointermove",endAt(.3),shift,type);
  const height=top(battery);
  const a=worldPoint(first,height).sub(pivot),b=worldPoint(last,height).sub(pivot);
  const turn=DesignerModel.angle((Math.atan2(b.z,b.x)-Math.atan2(a.z,a.x))*180/Math.PI);
  check(turn>10&&turn<50,"3D rotation has nonzero angle");
  cvs.dispatchEvent(first);
  check(!view.controls.enabled,"3D rotation picked "+side);
  cvs.dispatchEvent(last);
  cvs.dispatchEvent(pointer("pointerup",endAt(.3),shift,type));
  const pose=snapshot().electronics.battery;
  const expected=DesignerModel.angle(e.battery.angle+(side==="left"?-turn:turn));
  check(Math.abs(DesignerModel.angle(pose.angle-expected))<.002,"3D pointer rotation "+side+": actual "+pose.angle+" expected "+expected);
  check(pose.x===e.battery.x&&pose.y===e.battery.y&&view.controls.enabled,"rotation preserves origin and releases controls");
  $("undo").click();
  check(JSON.stringify(snapshot())===before,"3D rotation undo "+side);
}
cvs.setPointerCapture=capture;$("electronics-turn").checked=false;
const angle=document.querySelector('[data-electronics-field="angle"]');
const movedAngle=e.battery.angle===360?359:e.battery.angle+1;
angle.value=movedAngle;angle.dispatchEvent(new Event("change"));
check(snapshot().electronics.battery.angle===movedAngle,"3D angle edit");
document.querySelector('[data-studio-view="cad"]').click();
check($("studio-canvas").hidden&&!$("studio-metrics").textContent.includes("表示部品"),"changed electronics blocks stale CAD and metrics");
$("electronics-reset").click();
check(JSON.stringify(snapshot())===before,"reset electronics only");
check(!studio.viewer.bounds.isEmpty(),"CAD returns after reset");
check(studio.viewer.assembly.children.some(group=>group.children.some(mesh=>mesh.userData.cad==="ref-bmp")),"actual CAD mesh visible");
check(studio.model.halves.every(half=>half.outline===boot.cad_outlines[half.side]),"exact CAD outlines");
check(JSON.stringify(snapshot().electronics)===JSON.stringify(boot.default_electronics),"registered edited placement restored");
document.querySelector('[data-studio-camera="bottom"]').click();
check(studio.viewer.cameraDirection().y<-.99,"bottom camera");
document.querySelector('[data-studio-view="3d"]').click();
check(!studio.viewer.assembly.children.some(group=>group.children.some(mesh=>mesh.userData.cad)),"preview never shows stale CAD");
// A saved independent layout stays editable without registering a second preset.
const independent = snapshot(), rightUSB=electronics.controller;
const leftUSB=independent.electronics.left_controller={...rightUSB,x:axis-rightUSB.x,angle:-rightUSB.angle};
importShape(independent);
studio.select("2d");
studio.selectElectronic("left_controller");
check(studio.electronicKind()==="left_controller"&&number.valueAsNumber===leftUSB.x&&number.validity.valid,"left USB datum");
check($("studio-download-panel").hidden&&$("studio-warning").textContent.includes("未対応"),"trial cannot download stock CAD");
number.value=leftUSB.x+1;number.dispatchEvent(new Event("change"));
check(electronics.left_controller.x===leftUSB.x+1&&electronics.controller.x===rightUSB.x,"independent BMP edit");
$("undo").click();
studio.select("3d");
const [leftBoard,rightBoard]=studio.model.electronicsBoxes.filter(b=>b.name==="board");
check(Math.abs(leftBoard.x+rightBoard.x-axis)<1e-6&&Math.abs(leftBoard.y-rightBoard.y)<1e-6&&leftBoard.angle===-rightBoard.angle,"mirrored BMP boards");
const depth=boot.electronics_spec.bmp_board_mm[1]/2,yaw=leftUSB.angle*Math.PI/180;
check(Math.abs(leftBoard.x-leftUSB.x+depth*Math.sin(yaw))<1e-6&&Math.abs(leftBoard.y-leftUSB.y-depth*Math.cos(yaw))<1e-6,"left board behind USB");
studio.select("cad");
check($("studio-canvas").hidden&&$("studio-status").textContent.includes("未対応"),"trial refuses mismatched CAD");
$("undo").click();
check(!electronics.left_controller&&!$("studio-download-panel").hidden&&studio.electronicKind()==="controller","undo restores mirrored CAD");
studio.select("2d");
$("electronics-visible").click();
{
const fixtureLinks = Array.from($("assembly-note").querySelectorAll("a"), a => a.href);
check(!$("assembly-note").hidden && [81,140,52].every(number =>
  fixtureLinks.some(url => url.endsWith("/issues/"+number))) && $("save-previous").hidden, "prototype guidance, fresh browser");
check(boot.dpad.cap_diameter_mm===__DISK__ && !electronics.left_controller, "integrated disk with linked controllers");
const aa = __AA__, opening = aa.opening_mm;
check($("assembly-note").textContent.includes("__SHAFT__ mm角軸"), "press-fit dimension matches CAD");
check(aa.catch_overlap_mm > 0 && $("assembly-note").textContent.includes("折り返し爪"), "integrated snap hatch");
check(boot.battery_pcb_notch.join() === aa.pcb_notch_mm.join() &&
      boot.electronics_spec.battery_opening_mm.join() === opening.join(), "battery clearances match integrated CAD");
for (const half of studio.model.halves) {
  const [a,b,c] = half.batteryHatch;
  const span = (p,q) => Math.hypot(p[0]-q[0],p[1]-q[1]);
  check(Math.abs(span(a,b)-opening[0])<1e-6 && Math.abs(span(b,c)-opening[1])<1e-6,
        "floor shows the battery opening, not the PCB notch or lid recess");
}
const circle = document.querySelector('[data-id="L_DPAD"] circle:nth-of-type(2)');
check(circle && Number(circle.getAttribute("r")) === boot.dpad.cap_diameter_mm/2, "2D D-pad diameter");
const sweep = document.querySelector('[data-id="L_DPAD"] circle');
check(Number(sweep.getAttribute("r")) === boot.dpad.surface_envelope_mm/2, "2D D-pad sweep");
check(cadMatchesLayout(), "registered D-pad placement");
function cadMatchesLayout() {
  return !!ShapeModel.cadOutlines(boot,data,dimensions,electronics,snapshot().outlines??{});
}
check(studio.model.dpad.cap_protrusion_mm === boot.dpad.cap_protrusion_mm, "3D D-pad height source");
studio.select("cad");
for (let i=0; i<100 && $("studio-canvas").hidden; i++)
  await new Promise(resolve=>setTimeout(resolve,50));
check(!$("studio-canvas").hidden, "candidate CAD loads");
const loaded = name => studio.viewer.assembly.children.some(g=>g.children.some(m=>m.userData.cad===name));
const shells = studio.viewer.assembly.children;
check(shells.length===2 && shells.every(g=>["upper","bottom"].every(name=>g.children.some(m=>m.userData.cad===name))),
      "both press-fit shell pairs");
check(loaded("dpad-cap") && loaded("dpad-face") && loaded("dpad-press") && loaded("dpad-dome"), "assembled D-pad including the press plate and dome");
check(!boot.cad_meshes.right["dpad-dome"], "retainer only on left");
check(loaded("cup") && boot.cad_meshes.right.cup && !boot.cad_meshes.left.cup &&
      !shells[0].children.some(m=>m.userData.cad==="cup") &&
      shells[1].children.some(m=>m.userData.cad==="cup"), "detachable cup only on right");
cupLayer.click();
check(!loaded("cup") && loaded("upper"), "cup can be hidden independently");
cupLayer.click();
check(loaded("cup") && loaded("upper"), "cup visibility restored");
document.querySelector('[data-layer="dpad-press"]').click();
check(!loaded("dpad-press") && loaded("dpad-cap"), "independent press plate inspection");
document.querySelector('[data-layer="dpad-press"]').click();
const capMesh=studio.viewer.assembly.children.flatMap(g=>g.children).find(m=>m.userData.cad==="dpad-cap");
const size=new Shape3D.Box3().setFromObject(capMesh,true).getSize(new Shape3D.Vector3());
check(Math.abs(size.x-boot.dpad.cap_diameter_mm)<.1, "2D/3D diameter equals actual CAD");
check($("studio-metrics").textContent.includes("接点未検証"), "unpowered candidate notice");
const draft=snapshot();
draft.candidate.parts.find(p=>p.id==="L_DPAD").x += .1;
importShape(draft);
check(!cadMatchesLayout() && $("studio-canvas").hidden && $("studio-download-panel").hidden, "changed D-pad blocks stale CAD");
check($("studio-status").textContent.includes("--input"), "edited assembly uses the integrated generator");
// Probe the sweep against the actual thumb, also for user-supplied layouts.
const thumb=part("L_T0"), offset=thumb.width/2+18, direction=thumb.angle*Math.PI/180;
Object.assign(draft.candidate.parts.find(p=>p.kind==="dpad"),
              {x:thumb.x-offset*Math.cos(direction),y:thumb.y-offset*Math.sin(direction)});
importShape(draft);
studio.select("3d");
check($("status").textContent.includes("L_T0") && $("studio-warning").textContent.includes("部品の重なり"),
      "D-pad sweep conflicts with the thumb in both editors");
}
""".replace("__AREAS__", json.dumps([report["right"]["bottom_area_mm2"], report["right"]["outer_area_mm2"]])).replace(
    "__DISK__",str(report["dpad"]["cap_diameter_mm"])).replace(
    "__AA__",json.dumps(aa)).replace("__SHAFT__", f"{shaft:g}")
}


chrome = shutil.which("google-chrome") or shutil.which("chromium")
with tempfile.TemporaryDirectory() as tmp:
    preview = Path(tmp)/"keyboard"
    shutil.copytree(pages, preview)
    if len(sys.argv) > 3:
        # An already-open tab retains the old HTML while the server hosts only the new CAD.
        shutil.copyfile(Path(sys.argv[3])/"index.html", preview/"old.html")
        scripts["old.html"] = """
const urls = [...$("studio-downloads").querySelectorAll("a")].map(a=>a.href);
for (const suffix of [".stl",".step","keyboard-shape.json"]) {
  const url=urls.find(u=>u.endsWith(suffix));
  check(url && (await fetch(url)).status===404,"stale asset not replaced: "+suffix);
}
studio.select("cad");
for(let tries=0;tries<100 && !$("studio-status").textContent.includes("再読み込み");tries++)
  await new Promise(resolve=>setTimeout(resolve,50));
check($("studio-status").textContent.includes("再読み込み") && $("studio-canvas").hidden &&
      $("studio-download-panel").hidden,"missing CAD prompts refresh without offering downloads");
"""
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=tmp))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for name, code in scripts.items():
            file = preview/name
            script = (
                '<script>(async()=>{try {function check(ok,label){if(!ok)throw Error(label)}\n'
                + code.replace('__GENERATION__', generation) + '\n document.body.dataset.smoke="PASS";'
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
