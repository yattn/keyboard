/* Dependency-free orthographic Canvas preview. */
"use strict";
const $=id=>document.getElementById(id),boot=JSON.parse($("boot").textContent),S=ShapeModel,M=DesignerModel;
const c=$("scene"),ctx=c.getContext("2d"),key="keyboard-shape-v1:"+boot.initial.revision;
let source="B",candidate=M.upgradeRevision(boot.trials.B,boot.initial,boot.catalog,boot.compatible),dims={...S.defaults},yaw=-.25,pitch=.85,zoom=1,drag=null,imported=null;
function note(s){$("notice").textContent=s}
function validate(data){const p=M.upgradeRevision(data,boot.initial,boot.catalog,boot.compatible);if(!["left","right"].every(s=>p.parts.some(q=>q.side===s)))throw Error("左右の部品が必要");return p}
function draft(){
 for(const r of [boot.initial.revision,...boot.compatible]){
  const raw=localStorage.getItem("keyboard-designer-v2:"+r);
  if(raw)return validate(JSON.parse(raw).draft);
 }
 throw Error("2D保存案がありません。JSON読込も利用できます");
}
function persist(){try{localStorage.setItem(key,JSON.stringify({version:1,source,candidate,dimensions:dims}))}catch{note("ブラウザ保存不可。寸法JSONを保存してください")}}
function applySource(v){
 try{candidate=v==="draft"?draft():v==="imported"?validate(imported):validate(boot.trials[v]);source=v;$("source").value=v;persist();draw();note("配列: "+candidate.name)}
 catch(e){$("source").value=source;note(e.message)}
}
try{
 const saved=JSON.parse(localStorage.getItem(key)||"null");
 if(saved?.version===1){const next=validate(saved.candidate),d=S.dimensions(saved.dimensions);candidate=next;dims=d;source="imported";imported=next;$("source").querySelector('[value="imported"]').hidden=false}
}catch{}
if(new URLSearchParams(location.search).get("draft")==="1"){
 try{candidate=draft();source="draft"}catch(e){note(e.message)}
}
$("source").value=source;
for(const [k,[lo,hi,v,label]] of Object.entries(S.spec)){
 const el=document.createElement("label");el.className="field";
 const span=document.createElement("span");span.textContent=label;
 const out=document.createElement("output");out.id="out-"+k;
 const input=document.createElement("input");input.id="dim-"+k;input.type="range";input.min=lo;input.max=hi;input.step=".5";input.value=dims[k];input.setAttribute("aria-label",label);
 input.oninput=()=>{dims[k]=Number(input.value);persist();draw()};
 el.append(span,out,input);$("fields").append(el);
}
function refreshFields(){for(const k of Object.keys(S.spec)){$("dim-"+k).value=dims[k];$("out-"+k).textContent=dims[k].toFixed(1)}}
const shade=(color,light)=>"#"+[1,3,5].map(i=>Math.round(Math.max(0,Math.min(255,parseInt(color.slice(i,i+2),16)*light))).toString(16).padStart(2,"0")).join("");
function draw(){
 refreshFields();const {faces,model:m}=S.mesh(candidate.parts,dims,$("half").value);
 const fmt=n=>n.toFixed(1);
 $("stats").textContent=m.halves.map(h=>(h.side==="left"?"左":"右")+": "+fmt(h.width)+" × "+fmt(h.depth)+" × "+fmt(dims.height)+" mm").join("\n")+(m.ball?"\n球の実効露出: "+fmt(m.exposure)+" mm\n球底とケース底: "+fmt(m.ballBottom)+" mm\n球頂とキートップ: "+fmt(m.ballAboveKeys)+" mm":"");
 const warnings=[];
 if(m.ball&&dims.exposure>m.ball.diameter)warnings.push("露出高さは球径までに制限");
 if(m.ball&&m.ballBottom<0)warnings.push("球がケース底面より下に出る");
 else if(m.ball&&m.ballBottom<5)warnings.push("球底の余裕が5mm未満。センサー・支持部の空間は未検証");
 if(m.halves.some(h=>h.width>180||h.depth>180))warnings.push("180mm造形範囲を超える外形");
 if(M.conflicts(candidate.parts).length)warnings.push("元の2D配列に干渉あり");
 $("warning").textContent=warnings.join(" / ");
 const w=c.clientWidth,h=c.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
 if(!w||!h)return;
 c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);
 const sy=Math.sin(yaw),cy=Math.cos(yaw),sp=Math.sin(pitch),cp=Math.cos(pitch);
 const project=([x,y,z])=>{const a=x*cy-y*sy,b=x*sy+y*cy;return [a,b*sp-z*cp,b*cp+z*sp]};
 const transformed=faces.map(f=>({f,p:f.v.map(project)}));
 const vertices=transformed.flatMap(f=>f.p);
 const xmin=Math.min(...vertices.map(p=>p[0])),xmax=Math.max(...vertices.map(p=>p[0])),ymin=Math.min(...vertices.map(p=>p[1])),ymax=Math.max(...vertices.map(p=>p[1]));
 const scale=Math.min((w-36)/Math.max(xmax-xmin,1),(h-36)/Math.max(ymax-ymin,1))*zoom;
 const ox=w/2-scale*(xmin+xmax)/2,oy=h/2-scale*(ymin+ymax)/2;
 transformed.sort((a,b)=>a.p.reduce((s,p)=>s+p[2],0)/a.p.length-b.p.reduce((s,p)=>s+p[2],0)/b.p.length);
 for(const {f,p} of transformed){
  const a=f.v[0],b=f.v[1],q=f.v[2],u=b.map((v,i)=>v-a[i]),v=q.map((v,i)=>v-a[i]),n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],len=Math.hypot(...n)||1;
  const light=.53+.47*Math.abs((-.3*n[0]-.4*n[1]+.866*n[2])/len);
  ctx.beginPath();p.forEach(([x,y],i)=>i?ctx.lineTo(ox+x*scale,oy+y*scale):ctx.moveTo(ox+x*scale,oy+y*scale));ctx.closePath();ctx.fillStyle=shade(f.c,light);ctx.fill();
  if(f.c!=="#009dff"){ctx.strokeStyle="rgba(0,0,0,.12)";ctx.lineWidth=.4;ctx.stroke()}
 }
 c.dataset.faces=String(faces.length);
}
$("source").onchange=e=>applySource(e.target.value);
$("half").onchange=()=>{zoom=1;draw()};
$("reset").onclick=()=>{dims={...S.defaults};persist();draw()};
for(const [id,a,b] of [["iso",-.25,.85],["top",0,Math.PI/2],["front",0,0],["right",Math.PI/2,0]])$(id).onclick=()=>{yaw=a;pitch=b;zoom=1;draw()};
function magnify(f){zoom=Math.max(.4,Math.min(4,zoom*f));draw()}
$("zoomIn").onclick=()=>magnify(1.2);$("zoomOut").onclick=()=>magnify(1/1.2);
c.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.001))};
c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]};
c.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.008;pitch=Math.max(-.2,Math.min(Math.PI/2,pitch+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];draw()};
c.onpointerup=c.onpointercancel=c.onlostpointercapture=()=>{drag=null};
$("load").onclick=()=>$("file").click();
$("file").onchange=async()=>{try{
 const f=$("file").files[0];if(!f)return;if(f.size>2e6)throw Error("JSONが大きすぎます");
 const obj=JSON.parse(await f.text()),isShape=obj.version===1&&obj.candidate&&obj.dimensions;
 const next=validate(isShape?obj.candidate:obj),d=isShape?S.dimensions(obj.dimensions):dims;
 imported=next;candidate=next;dims=d;source="imported";$("source").querySelector('[value="imported"]').hidden=false;$("source").value=source;persist();draw();note("読み込みました: "+candidate.name);
 }catch(e){note(e.message)}finally{$("file").value=""}};
$("save").onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify({version:1,candidate,dimensions:dims},null,2)+"\n"],{type:"application/json"})),a=document.createElement("a");a.href=url;a.download="keyboard-shape.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
new ResizeObserver(draw).observe(c);draw();
