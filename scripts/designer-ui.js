/* Offline editor: SVG world coordinates are in mm, independent of screen zoom. */
"use strict";
const M=DesignerModel, $=id=>document.getElementById(id);
const boot=JSON.parse($("design-data").textContent),base=boot.initial,cat=boot.catalog,axis=boot.mirror_axis;
const ns="http://www.w3.org/2000/svg";
const colors={key:"#9298a4",thumb:"var(--thumb)",palm:"var(--palm)",ball:"var(--ball)"};
const fills={key:"#363940",thumb:"#402758",palm:"#163d2c",ball:"#0d4b72"};
const kindNames={key:"メインキー",thumb:"親指キー",palm:"PALM"};
const guideColors={"小指":"#ff3030","薬指":"#ff9a00","中指":"#ffe500","人差し指":"#00f050","親指":"#b050ff","手のひら":"#009dff"};
const project=ShapeState.create(boot),storageKey=project.key;
const loaded=project.open();
let dimensions=loaded.draft.dimensions,electronics=loaded.draft.electronics;
const compatible=boot.compatible_revisions||[];
const svg=$("scene"),drawing=$("drawing"),canvas=$("canvas");
let data=loaded.draft.candidate,selected=new Set(),active=null,guideIndex=null,drag=null,tool=null,undo=[],redo=[],dirty=new Set(),variants=loaded.variants,world={x:-35,y:-35,w:350,h:180};
let storageOK=true,profiles=Object.create(null),studio;
const narrow=matchMedia("(max-width:800px)");
let touchMode="pan",touchMulti=false;
const touches=new Map();
let touchStart=null,pinch=null,touchBlocked=false;
try{for(const [name,v] of Object.entries(JSON.parse(localStorage.getItem("keyboard-designer-monitors")||"{}")))if(typeof v==="number"&&v>=.5&&v<=30)profiles[name]=v}catch{}
function profileOptions(){const el=$("profiles"),old=el.value;el.replaceChildren();option(el,"","選択");for(const name of Object.keys(profiles).sort())option(el,name);if(Object.hasOwn(profiles,old))el.value=old}
function saveProfiles(){try{localStorage.setItem("keyboard-designer-monitors",JSON.stringify(profiles))}catch{notice("画面プロファイルを保存できません")}}
function notice(t){$("notice").textContent=t}
function part(id){return data.parts.find(p=>p.id===id)}
function act(){return part(active)||data.parts.find(p=>selected.has(p.id))}
let offsets={left:0,right:0};
function updateOffsets(model=preview()){
 // Freeze the displayed coordinate frame during a drag.
 if(drag)return;
 const left=model.halves.find(h=>h.side==="left"),right=model.halves.find(h=>h.side==="right");
 offsets={left:0,right:left&&right?right.dx-left.dx:0};
}
let previewKey,previewValue;
function preview(){
 const key=JSON.stringify([data.parts,dimensions,electronics]);
 if(key!==previewKey){previewValue=ShapeModel.previewModel(boot,data,dimensions,electronics);previewKey=key}
 return previewValue;
}
function dx(side){return offsets[side]}
function worldPart(p){return {...p,x:p.x+dx(p.side)}}
function element(tag,attrs,parent){
 const n=document.createElementNS(ns,tag);
 Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));
 if(parent)parent.append(n);return n;
}
function option(select,value,label=value){const o=document.createElement("option");o.value=value;o.textContent=label;select.append(o)}
function on(id,fn){$(id).addEventListener("click",fn)}
function snapshot(candidate=data){return M.clone(project.shape(candidate,dimensions,electronics))}
function setShape(shape){const next=M.clone(shape);data=next.candidate;dimensions=next.dimensions;electronics=next.electronics}
function persist(){
 try{project.save(snapshot(),variants);storageOK=true;return true}
 catch(e){storageOK=false;notice(e.message);return false}
}
function visiblePart(p){return p&&(!studio||studio.visibleLayer(p.kind==="ball"?"ref-ball":"ref-caps"))}
function trimSelection(){selected=new Set([...selected].filter(id=>visiblePart(part(id))));if(!selected.has(active))active=[...selected][0]||null;if(guideIndex!==null&&guideIndex>=data.guides.length)guideIndex=null}
function remember(before){
 if(JSON.stringify(before)!==JSON.stringify(snapshot())){undo.push(before);if(undo.length>100)undo.shift();redo=[];persist()}
}
function change(fn,refit=false){
 const before=snapshot();
 try{fn();M.shapeCheck(data,base,cat);remember(before);trimSelection();dirty.clear();if(refit)expand();render()}
 catch(e){setShape(before);trimSelection();updateSize();notice(e.message);render()}
}
function perSide(fn){
 for(const side of ["left","right"]){const ids=[...selected].filter(id=>part(id)?.side===side);if(ids.length)fn(ids)}
}
function sync(){if($("mirror").checked&&act())M.sync(data.parts,[...selected],axis,act().side)}
function select(id,shift=false){
 const p=part(id);if(!visiblePart(p))return;
 const mode=$("mode").value;
 const ids=data.parts.filter(q=>visiblePart(q)&&q.side===p.side&&(q.id===id||
   mode==="column"&&p.column!==null&&q.column===p.column||
   mode==="row"&&p.row!==null&&q.row===p.row||
   mode==="group"&&p.group&&q.group===p.group)).map(q=>q.id);
 if(!shift)selected.clear();
 const remove=shift&&ids.every(x=>selected.has(x));
 for(const x of ids){if(remove)selected.delete(x);else selected.add(x)}
 active=selected.has(id)?id:[...selected][0]||null;guideIndex=null;dirty.clear();
}
function refreshVariants(){
 for(const id of ["variants","ghost"]){
  const el=$(id),old=el.value;el.replaceChildren();option(el,"",id==="ghost"?"なし":"保存案を選択");
  if(id==="ghost")option(el,"initial","初期配置");
  for(const name of Object.keys(variants).sort())option(el,"v:"+name,name);
  if([...el.options].some(o=>o.value===old))el.value=old;
 }
}
function bounds(side=null){
 const model=preview();updateOffsets(model);
 const pts=data.parts.filter(p=>!side||p.side===side).map(worldPart);
 const outlines=Object.fromEntries(model.halves.map(h=>[h.side,h.outline]));
 for(const [half,points] of Object.entries(outlines)){
  if(!side||side===half)pts.push(...points.map(([x,y])=>({x:x+dx(half),y,width:0,height:0,angle:0})));
 }
 if(studio&&["ref-battery","ref-bmp","ref-usb-access","ref-hatch"].some(studio.visibleLayer))for(const half of ["left","right"].filter(h=>(!side||h===side)&&data.parts.some(p=>p.side===h)))
  pts.push(...ShapeModel.electronicsBoxes(electronics,boot.electronics_spec,boot.electronics_floor,dimensions.height,axis,half).map(worldPart));
 if($("showGuides").checked)for(const g of data.guides.filter(g=>!side||g.side===side)){const r=g.kind==="reach"?g.radius:2;pts.push({x:g.x+dx(g.side),y:g.y,width:2*r||1,height:2*r||1,angle:0})}
 const b=M.bounds(pts);return {x:b.x-15,y:b.y-20,w:b.w+30,h:b.h+35};
}
function sizeScene(){
 const z=data.view.px_per_mm*data.view.zoom;
 const width=Math.max(world.w*z,canvas.clientWidth-1),height=Math.max(world.h*z,canvas.clientHeight-1);
 const w=width/z,h=height/z,x=world.x+(world.w-w)/2,y=world.y+(world.h-h)/2;
 svg.setAttribute("viewBox",[x,y,w,h].join(" "));
 svg.setAttribute("width",width);svg.setAttribute("height",height);
 svg.classList.toggle("compact-labels",z<1.8);
 for(const [name,value] of Object.entries({x,y,width:w,height:h}))$("gridPlane").setAttribute(name,value);
}
function updateSize(){
 sizeScene();
 $("zoom").value=data.view.zoom;$("zoomText").textContent=Math.round(data.view.zoom*100)+"%";
 $("cal").value=data.view.px_per_mm;
 drawRuler();
}
function expand(){const b=bounds(),x=Math.min(b.x,world.x),y=Math.min(b.y,world.y);world={x,y,w:Math.max(b.x+b.w,world.x+world.w)-x,h:Math.max(b.y+b.h,world.y+world.h)-y};updateSize()}
function fitView(side=null,save=true){
 if(side&&!data.parts.some(p=>p.side===side))return;
 world=bounds();const b=side?bounds(side):world;
 data.view.zoom=Math.min(5,Math.max(.1,Math.min((canvas.clientWidth-6)/b.w,(canvas.clientHeight-6)/b.h)/data.view.px_per_mm));
 updateSize();
 const z=data.view.px_per_mm*data.view.zoom;
 canvas.scrollLeft=(b.x-world.x+b.w/2)*z-canvas.clientWidth/2;
 canvas.scrollTop=(b.y-world.y+b.h/2)*z-canvas.clientHeight/2;
 if(save)persist();draw();
}
function fit(){fitView()}
function setZoom(z,cx=null,cy=null,save=true,nx=cx,ny=cy){
 const rect=canvas.getBoundingClientRect();
 const x=cx??rect.left+canvas.clientWidth/2,y=cy??rect.top+canvas.clientHeight/2;
 const anchor=coordinate({clientX:x,clientY:y});
 data.view.zoom=Math.min(5,Math.max(.1,z));updateSize();
 const at=anchor.matrixTransform(svg.getScreenCTM());
 canvas.scrollLeft+=at.x-(nx??x);canvas.scrollTop+=at.y-(ny??y);
 if(save){persist();draw()}
}
function drawRuler(){
 const r=$("ruler"),z=data.view.px_per_mm;r.replaceChildren();r.style.width=104*z+"px";r.style.height=8*z+"px";r.setAttribute("viewBox","-2 0 104 8");
 element("path",{d:"M0 1 H100",stroke:"#eee","stroke-width":.3},r);
 for(let i=0;i<=100;i++){element("path",{d:"M"+i+" 1 v"+(i%10===0?3:i%5===0?2:1),stroke:"#eee","stroke-width":.2},r);if(i%10===0)element("text",{x:i,y:6,"font-size":2,"text-anchor":"middle",fill:"#eee"},r).textContent=i}
}
function drawPart(root,p,{ghost=false,print=false,bad=false,chosen=false,global=true}={}){
 const g=element("g",{transform:"translate("+(p.x+(global?dx(p.side):0))+" "+p.y+") rotate("+p.angle+")",class:ghost?"ghost":"part"+(bad?" invalid":"")+(chosen?" selected":"")},root);
 if(!ghost&&!print)g.dataset.id=p.id;
 const color=print?"#111":colors[p.kind],fill=print||ghost?"none":fills[p.kind];
 const common={class:"outline",stroke:color,fill,"stroke-width":print?.25:.48};
 if(ghost){common["stroke-dasharray"]="1 1";g.setAttribute("opacity",".38");g.setAttribute("pointer-events","none")}
 if(p.kind==="ball"){
  element("circle",{...common,r:p.width/2,"stroke-dasharray":"1 1",fill:"none"},g);
  element("circle",{r:p.diameter/2,stroke:color,fill,"stroke-width":print?.25:.5},g);
 }else{
  element("rect",{...common,x:-p.width/2,y:-p.height/2,width:p.width,height:p.height,rx:1.1},g);
  if(M.keys(p))element("rect",{x:-7,y:-7,width:14,height:14,fill:"none",stroke:print?"#888":"#626771","stroke-width":.2,"pointer-events":"none"},g);
 }
 if(!ghost)element("text",{class:"part-label",y:1,fill:print?"#111":"#eee","font-size":p.kind==="ball"?3.6:2.7,"text-anchor":"middle"},g).textContent=p.kind==="ball"?"Ø"+p.diameter:p.id;
 if(chosen&&!print&&p.kind!=="ball"&&p.id===active){
  element("path",{d:"M0 "+(-p.height/2)+" v-5",stroke:"var(--accent)","stroke-width":.5},g);
  const h=element("circle",{cx:0,cy:-p.height/2-5,r:2.2,fill:"var(--accent)",class:"handle"},g);h.dataset.rotate=p.id;
 }
 return g;
}
function drawGuide(root,g,i,print=false,global=true){
 const color=print?"#777":guideColors[g.name]||"#009dff",x=g.x+(global?dx(g.side):0);
 const group=element("g",{class:"guide",transform:"translate("+x+" "+g.y+")"},root);
 group.dataset.guide=i;
 if(g.kind==="reach")element("circle",{r:g.radius,stroke:color,fill:print?"none":color,"fill-opacity":.08,"stroke-dasharray":"2 1","stroke-width":.5},group);
 element("path",{d:"M-3 0 H3 M0 -3 V3",stroke:color,"stroke-width":i===guideIndex?.9:.45},group);
 element("text",{x:3,y:-3,fill:color,"font-size":3},group).textContent=g.name;
}
function drawCaseOutline(root,side,points,print=false){
 const offset=print?0:dx(side);
 element("polygon",{points:points.map(([x,y])=>[x+offset,y].join(",")).join(" "),
  "data-case-side":side,fill:"none",stroke:print?"#444":"#797979",
  "stroke-width":print?.25:.5,"pointer-events":"none"},root);
}
function draw(){
 const model=preview();updateOffsets(model);
 drawing.replaceChildren();
 const outlines=ShapeModel.cadOutlines(boot,data,dimensions,electronics);
 const show=name=>!studio||studio.visibleLayer(name);
 const showElectronics=studio&&["ref-battery","ref-bmp","ref-usb-access","ref-hatch"].some(show);
 const visibleOutline=Object.fromEntries(model.halves.map(h=>[h.side,h.outline]));
 if(visibleOutline&&(show("plate")||show("bottom")))for(const [side,points] of Object.entries(visibleOutline))drawCaseOutline(drawing,side,points);
 if(showElectronics&&!outlines&&visibleOutline&&(show("plate")||show("bottom"))){
  for(const side of ["left","right"])for(const guide of ShapeModel.expansionGuides(electronics,boot.electronics_spec,axis,side,2)){
   const points=M.corners(worldPart(guide));
   element("polygon",{points:points.map(p=>p.join(",")).join(" "),fill:"none",stroke:"#ff9a00",
     "stroke-width":.6,"stroke-dasharray":"2 1","pointer-events":"none","data-extension-guide":guide.kind},drawing);
  }
 }
 for(const side of ["left","right"]){
  const parts=data.parts.filter(p=>p.side===side).map(worldPart);
  if(!parts.length)continue;
  const b=M.bounds(parts);
  element("text",{x:b.x+b.w/2,y:b.y-7,fill:"#aaa","font-size":4,"text-anchor":"middle"},drawing).textContent=side==="left"?"L":"R";
 }
 const gv=$("ghost").value,g=gv==="initial"?base:gv.startsWith("v:")?variants[gv.slice(2)]?.candidate:null;
 if(g)for(const p of g.parts)if(show(p.kind==="ball"?"ref-ball":"ref-caps"))drawPart(drawing,p,{ghost:true});
 if($("showGuides").checked)for(const [i,g] of data.guides.entries())drawGuide(drawing,g,i);
 const pairs=M.conflicts(data.parts),bad=new Set(pairs.flat());
 for(const p of data.parts)if(show(p.kind==="ball"?"ref-ball":"ref-caps"))drawPart(drawing,p,{bad:bad.has(p.id),chosen:selected.has(p.id)});
 if(showElectronics)for(const side of ["left","right"].filter(h=>data.parts.some(p=>p.side===h))){
  const boxes=ShapeModel.electronicsBoxes(electronics,boot.electronics_spec,boot.electronics_floor,dimensions.height,axis,side);
  for(const b of boxes.filter(p=>["hatch","usb","battery","board","receptacle"].includes(p.name)&&show(studio.boxLayer(p.name)))){
   const active=studio.electronicKind()===b.kind,main=["battery","board"].includes(b.name),color=b.kind==="battery"?"#ffe500":"#009dff";
   const g=element("g",{transform:"translate("+(b.x+dx(side))+" "+b.y+") rotate("+b.angle+")"},drawing);
   const attrs={x:-b.width/2,y:-b.height/2,width:b.width,height:b.height,rx:.6,stroke:color,"stroke-width":active?.8:.45,fill:color,"fill-opacity":main?.45:.06};
   if(main&&studio.electronicsVisible()){g.dataset.electronic=b.kind;g.dataset.side=side}
   else if(main){g.setAttribute("pointer-events","none");g.dataset.electronicsView=b.kind}
   else {attrs["stroke-dasharray"]="2 1";attrs["pointer-events"]="none"}
   element("rect",attrs,g);
   if(main)element("text",{fill:"#fff","font-size":3,"text-anchor":"middle",y:1},g).textContent=b.kind==="battery"?"AAA":"BMP";
  }
 }
 if(drag?.kind==="box"){
  const a=drag.start,b=drag.end;
  element("rect",{x:Math.min(a.x,b.x),y:Math.min(a.y,b.y),width:Math.abs(a.x-b.x),height:Math.abs(a.y-b.y),stroke:"var(--accent)",fill:"var(--accent)","fill-opacity":.12,"stroke-dasharray":"1 1","stroke-width":.5,"pointer-events":"none"},drawing);
 }
 const errors=pairs.map(p=>p.join(" / "));
 for(const side of ["left","right"])if(!data.parts.some(p=>p.side===side&&M.keys(p)))errors.push(side+"：MXキーなし");
 const status=errors.length?"配列を確認 · "+errors.slice(0,6).join("、")+(errors.length>6?" 他":""):data.parts.filter(M.keys).length+"キー";
 $("status").classList.toggle("bad",errors.length>0);
 if($("status").textContent!==status)$("status").textContent=status;
 return bad;
}
function render(){
 trimSelection();const bad=draw();const list=$("parts");list.replaceChildren();
 for(const p of data.parts){
  const button=document.createElement("button");
  button.textContent=p.id+" · "+(p.kind==="ball"?"Ø"+p.diameter:kindNames[p.kind])+(p.pair?" ↔":"");
  button.style.setProperty("--part-color",colors[p.kind]);
  button.disabled=!visiblePart(p);button.setAttribute("aria-pressed",String(selected.has(p.id)));
  button.classList.toggle("bad",bad.has(p.id));
  button.onclick=e=>{select(p.id,e.shiftKey||touchMulti);render()};
  list.append(button);
 }
 $("count").textContent=data.parts.length+"点";$("name").value=data.name;
 const gl=$("guideList");gl.replaceChildren();option(gl,"","ガイドを選択");for(const [i,g] of data.guides.entries())option(gl,String(i),g.side+" / "+g.name+" / "+g.kind);gl.value=guideIndex===null?"":String(guideIndex);
 $("undo").disabled=!undo.length;$("redo").disabled=!redo.length;
 const p=act(),ps=data.parts.filter(q=>selected.has(q.id));
 $("widthLabel").textContent=ps.length&&ps.every(q=>q.kind==="ball")?"ホルダー外径":"幅";
 $("selection").textContent=p?p.id+" · "+ps.length+"個選択"+(p.pair?" ↔ "+p.pair:""):"";
 $("selection").hidden=$("props").hidden=!p;
 $("selectionHint").hidden=!!p;
 for(const input of document.querySelectorAll("[data-prop]")){
  const k=input.dataset.prop,all=(fn)=>ps.length>0&&ps.every(fn);
  const enabled=!!p&&(k==="cap"?all(q=>M.keys(q)&&q.kind!=="palm"):k==="diameter"?all(q=>q.kind==="ball"):k==="width"?all(q=>q.kind==="ball"):k==="angle"?all(q=>q.kind!=="ball"):true);
  input.disabled=input.closest(".field").hidden=!enabled;
  input.value=p&&enabled&&ps.every(q=>q[k]===p[k])?(p[k]??""):"";
 }
 $("ballHelp").hidden=$("diameter").disabled;
 dirty.clear();$("applyProps").disabled=!p;
 studio?.refresh();
}
function coordinate(e){
 const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform(svg.getScreenCTM().inverse());
}
function snap(v){const s=Number($("snap").value);return M.round(s?Math.round(v/s)*s:v)}
function setTool(t){
 tool=t;svg.style.cursor=t?"crosshair":"";
 $("placement").hidden=!t;
 $("placementLabel").textContent=t?.label??"";
 sizeScene();
 if(t&&narrow.matches)$("stage").scrollIntoView({block:"nearest"});
}
function selectedPivot(side){const ps=data.parts.filter(p=>selected.has(p.id)&&p.side===side);return {x:ps.reduce((n,p)=>n+p.x,0)/ps.length+dx(side),y:ps.reduce((n,p)=>n+p.y,0)/ps.length}}
function beginPointer(e,additive=e.shiftKey){
 if(drag)return;
 if(e.button===1){e.preventDefault();drag={kind:"pan",id:e.pointerId,x:e.clientX,y:e.clientY,left:canvas.scrollLeft,top:canvas.scrollTop};svg.setPointerCapture(e.pointerId);return}
 if(e.button!==0)return;e.preventDefault();const at=coordinate(e),node=e.target.closest("[data-id]"),handle=e.target.closest("[data-rotate]"),guide=e.target.closest("[data-guide]");
 if(tool){
  const t=tool;setTool(null);
  change(()=>{if(t.kind==="add"){const p=M.add(data.parts,t.side,t.part,snap(at.x-dx(t.side)),snap(at.y),cat,$("mirror").checked,axis);selected=new Set([p.id]);active=p.id}
   else{data.guides.push({side:t.side,kind:t.kind,name:$("guideName").value,x:snap(at.x-dx(t.side)),y:snap(at.y),radius:t.kind==="home"?0:Number($("guideRadius").value)});guideIndex=data.guides.length-1;selected.clear();active=null}},true);return;
 }
 const electronic=e.target.closest("[data-electronic]");
 if(electronic&&studio?.electronicsVisible()){
  studio.selectElectronic(electronic.dataset.electronic);
  selected.clear();active=null;guideIndex=null;
  drag={kind:"electronic",id:e.pointerId,start:at,electronicBefore:snapshot(),part:electronic.dataset.electronic,side:electronic.dataset.side};
  if(e.pointerType!=="touch")svg.setPointerCapture(e.pointerId);
  render();return;
 }
 if(guide&&!node){guideIndex=Number(guide.dataset.guide);selected.clear();active=null;const g=data.guides[guideIndex];$("guideSide").value=g.side;$("guideName").value=g.name;$("guideRadius").value=g.radius;drag={kind:"guide",id:e.pointerId,start:at,before:M.clone(data),index:guideIndex};if(e.pointerType!=="touch")svg.setPointerCapture(e.pointerId);render();return}
 if(node){
  const id=node.dataset.id;if(!selected.has(id)||additive)select(id,additive);else active=id;
  if(!selected.has(id)){render();return}
  const p=act();drag={kind:handle?"rotate":"move",id:e.pointerId,start:at,before:M.clone(data),side:p.side,pivot:selectedPivot(p.side)};
 }else{
  if(!additive)selected.clear();active=[...selected][0]||null;guideIndex=null;
  drag={kind:"box",id:e.pointerId,start:at,end:at,prior:new Set(selected)};
 }
 if(e.pointerType!=="touch")svg.setPointerCapture(e.pointerId);render();
}
function movePointer(e){
 if(!drag||e.pointerId!==drag.id)return;
 if(drag.kind==="pan"){canvas.scrollLeft=drag.left-(e.clientX-drag.x);canvas.scrollTop=drag.top-(e.clientY-drag.y);return}
 const at=coordinate(e);if(drag.kind==="box"){drag.end=at;draw();return}
 if(drag.kind==="electronic"){
  electronics=ShapeModel.moveElectronics(drag.electronicBefore.electronics,drag.part,drag.side,
    snap(at.x-drag.start.x),snap(at.y-drag.start.y));
  draw();studio?.refresh();return;
 }
 data=M.clone(drag.before);
 if(drag.kind==="guide"){const g=data.guides[drag.index];g.x=M.round(g.x+snap(at.x-drag.start.x));g.y=M.round(g.y+snap(at.y-drag.start.y))}
 if(drag.kind==="move"){M.move(data.parts,[...selected],snap(at.x-drag.start.x),snap(at.y-drag.start.y));sync()}
 if(drag.kind==="rotate"){
  const p=drag.pivot,a=Math.atan2(drag.start.y-p.y,drag.start.x-p.x),b=Math.atan2(at.y-p.y,at.x-p.x);
  const deg=Math.round((b-a)*180/Math.PI);perSide(ids=>M.rotate(data.parts,ids,deg));sync();
 }
 draw();
}
function finish(e,cancel=false){
 if(!drag||drag.id!==e.pointerId)return;const d=drag;drag=null;
 if(d.kind==="box"&&!cancel){
  const x=Math.min(d.start.x,d.end.x),y=Math.min(d.start.y,d.end.y),w=Math.abs(d.start.x-d.end.x),h=Math.abs(d.start.y-d.end.y);
  selected=d.prior;if(w>.3||h>.3)for(const p of data.parts.filter(visiblePart)){const q=worldPart(p);if(q.x>=x&&q.x<=x+w&&q.y>=y&&q.y<=y+h)selected.add(p.id)}
  active=[...selected][0]||null;
 }else if(d.electronicBefore){if(cancel)setShape(d.electronicBefore);else{remember(d.electronicBefore);expand()}}
 else if(d.before){if(cancel)data=d.before;else{try{M.shapeCheck(data,base,cat);remember(snapshot(d.before));expand()}catch(err){data=d.before;notice(err.message)}}}
 if(svg.hasPointerCapture(e.pointerId))svg.releasePointerCapture(e.pointerId);render();
}
// Defer edits until a tap or drag is distinguished from a two-finger gesture.
function pinchPoints(){
 const [a,b]=[...touches.values()];
 return {x:(a.clientX+b.clientX)/2,y:(a.clientY+b.clientY)/2,
  distance:Math.max(1,Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY))};
}
function touchDown(e){
 e.preventDefault();touches.set(e.pointerId,e);svg.setPointerCapture(e.pointerId);
 if(touches.size===1){
  touchStart={event:e,left:canvas.scrollLeft,top:canvas.scrollTop,selected:new Set(selected),active,guideIndex,moved:false};
  return;
 }
 if(drag?.electronicBefore)setShape(drag.electronicBefore);
 else if(drag?.before)data=drag.before;
 drag=null;
 if(touchStart){selected=touchStart.selected;active=touchStart.active;guideIndex=touchStart.guideIndex;render()}
 touchStart=null;touchBlocked=true;pinch=pinchPoints();
}
function touchMove(e){
 if(!touches.has(e.pointerId))return;
 touches.set(e.pointerId,e);
 if(touches.size>=2&&pinch){
  const next=pinchPoints();
  setZoom(data.view.zoom*next.distance/pinch.distance,pinch.x,pinch.y,false,next.x,next.y);
  pinch=next;return;
 }
 if(touchBlocked||!touchStart)return;
 const s=touchStart,dx=e.clientX-s.event.clientX,dy=e.clientY-s.event.clientY;
 if(!s.moved&&Math.hypot(dx,dy)<6)return;
 if(!s.moved){
  s.moved=true;
  if(!tool&&touchMode==="box"){
   const at=coordinate(s.event);if(!touchMulti)selected.clear();
   active=[...selected][0]||null;guideIndex=null;
   drag={kind:"box",id:e.pointerId,start:at,end:at,prior:new Set(selected)};
  }else if(!tool&&touchMode==="edit"&&s.event.target.closest("[data-id],[data-guide],[data-electronic]")){
   const node=s.event.target.closest("[data-id]");
   beginPointer(s.event,touchMulti&&(!node||!selected.has(node.dataset.id)));
  }else s.pan=true;
 }
 if(s.pan){canvas.scrollLeft=s.left-dx;canvas.scrollTop=s.top-dy}
 else movePointer(e);
}
function touchEnd(e,cancel=false){
 if(!touches.has(e.pointerId))return;
 touches.delete(e.pointerId);
 if(touchBlocked){
  pinch=touches.size>=2?pinchPoints():null;
  if(!touches.size){touchBlocked=false;touchStart=null;persist();draw()}
 }else if(touchStart){
  const s=touchStart;touchStart=null;
  if(!cancel&&!s.moved){beginPointer(s.event,touchMulti);finish(e)}
  else if(drag)finish(e,cancel);
  if(cancel){selected=s.selected;active=s.active;guideIndex=s.guideIndex;render()}
 }
 if(svg.hasPointerCapture(e.pointerId))svg.releasePointerCapture(e.pointerId);
}
canvas.addEventListener("pointerdown",e=>{if(e.pointerType==="touch")touchDown(e)});
canvas.addEventListener("pointermove",e=>{if(e.pointerType==="touch")touchMove(e)});
canvas.addEventListener("pointerup",e=>{if(e.pointerType==="touch")touchEnd(e)});
canvas.addEventListener("pointercancel",e=>{if(e.pointerType==="touch")touchEnd(e,true)});
canvas.addEventListener("lostpointercapture",e=>{if(e.pointerType==="touch")touchEnd(e,true)});
svg.addEventListener("pointerdown",e=>{if(e.pointerType!=="touch")beginPointer(e)});
svg.addEventListener("pointermove",e=>{if(e.pointerType!=="touch")movePointer(e)});
svg.addEventListener("pointerup",e=>{if(e.pointerType!=="touch")finish(e)});
svg.addEventListener("pointercancel",e=>{if(e.pointerType!=="touch")finish(e,true)});
svg.addEventListener("lostpointercapture",e=>{if(e.pointerType!=="touch")finish(e,true)});
canvas.addEventListener("wheel",e=>{e.preventDefault();setZoom(data.view.zoom*Math.exp(-e.deltaY*.0015),e.clientX,e.clientY)},{passive:false});
svg.addEventListener("auxclick",e=>{if(e.button===1)e.preventDefault()});
svg.addEventListener("contextmenu",e=>{e.preventDefault();if(e.pointerType==="touch"||touches.size)return;const node=e.target.closest("[data-id]");if(node){if(!selected.has(node.dataset.id))select(node.dataset.id);active=node.dataset.id;render();$("menu").hidden=false;$("menu").style.left=Math.min(e.clientX,innerWidth-150)+"px";$("menu").style.top=Math.min(e.clientY,innerHeight-150)+"px"}});
document.addEventListener("pointerdown",e=>{if(!e.target.closest("#menu"))$("menu").hidden=true});
$("menu").addEventListener("click",e=>{const id=e.target.dataset.action;if(id)$(id).click();$("menu").hidden=true});
function finite(id,min,max){const raw=$(id).value,v=Number(raw);if(!raw.trim()||!Number.isFinite(v)||v<min||v>max)throw Error("数値範囲を確認: "+id);return v}
function undoIt(){if(!undo.length)return;redo.push(snapshot());setShape(undo.pop());trimSelection();expand();persist();render()}
function redoIt(){if(!redo.length)return;undo.push(snapshot());setShape(redo.pop());trimSelection();expand();persist();render()}
on("undo",undoIt);on("redo",redoIt);
on("reset",()=>{if(confirm("登録時の配列・寸法・電子部品配置に戻しますか？"))change(()=>{const view=data.view;setShape(project.defaults);data.view=view;selected.clear();active=null;guideIndex=null},true)});
on("delete",()=>change(()=>{data.parts=M.remove(data.parts,[...selected],$("mirror").checked);selected.clear();active=null}));
on("duplicate",()=>change(()=>{
 const originals=data.parts.filter(p=>selected.has(p.id)),created=[];
 const mirrored=$("mirror").checked,done=new Set();
 for(const p of originals){
  if(p.kind==="ball"||done.has(p.id))continue;
  const q=M.counterpart(data.parts,p);if(mirrored&&q)done.add(q.id);
  const n=M.add(data.parts,p.side,p.kind,p.x+(p.side==="left"?3:-3),p.y+3,cat,mirrored&&!!q,axis,p);created.push(n.id);
 }
 selected=new Set(created);active=created[0]||null;
},true));
on("add",()=>setTool({kind:"add",side:$("addSide").value,part:$("addKind").value,label:"配列上で追加位置を指定"}));
on("link",()=>change(()=>{const ps=data.parts.filter(p=>selected.has(p.id));if(ps.length!==2)throw Error("左右の部品を2個選択");M.link(data.parts,ps[0],ps[1]);if($("mirror").checked)sync()}));
on("unlink",()=>change(()=>{for(const p of data.parts.filter(p=>selected.has(p.id)))M.unpair(data.parts,p)}));
for(const [id,side] of [["copyLR","left"],["copyRL","right"]])on(id,()=>change(()=>{M.sync(data.parts,data.parts.filter(p=>p.side===side).map(p=>p.id),axis,side)},true));
for(const k of Object.keys(cat.keycaps))option($("cap"),k);
for(const d of cat.ball_diameters_mm)option($("diameter"),d,d+" mm");
for(const input of document.querySelectorAll("[data-prop]"))input.addEventListener("input",()=>dirty.add(input.dataset.prop));
on("applyProps",()=>{
 const values={};
 for(const input of document.querySelectorAll("[data-prop]")){
  const k=input.dataset.prop;if(input.disabled||!dirty.has(k))continue;
  const raw=input.value;
  if(k==="group"||k==="cap")values[k]=raw;
  else if((k==="row"||k==="column")&&!raw.trim())values[k]=null;
  else if(!raw.trim()||!Number.isFinite(Number(raw))){notice("不正な数値");return}
  else values[k]=Number(raw);
 }
 change(()=>{
  for(const p of data.parts.filter(p=>selected.has(p.id))){
   const dimensions=p.kind==="ball"?M.ballDimensions(p,values,cat):{};
   Object.assign(p,values,dimensions);
   if("angle" in values)p.angle=M.angle(p.angle);if("direction" in values)p.direction=M.angle(p.direction);
   if("cap" in values)[p.width,p.height]=cat.keycaps[p.cap];
  }
  sync();
 },true);
});
on("rotate",()=>change(()=>{const n=finite("rot",-360,360);perSide(ids=>M.rotate(data.parts,ids,n));sync()},true));
on("stretch",()=>change(()=>{const x=finite("sx",.1,5),y=finite("sy",.1,5);perSide(ids=>M.stretch(data.parts,ids,x,y));sync()},true));
for(const [id,k] of [["pitchX","x"],["pitchY","y"]])on(id,()=>change(()=>{const n=finite("pitch",1,200);perSide(ids=>M.distribute(data.parts,ids,k,n));sync()},true));
for(const [id,k] of [["alignX","x"],["alignY","y"]])on(id,()=>change(()=>{perSide(ids=>{const ps=ids.map(part),n=M.round(ps.reduce((s,p)=>s+p[k],0)/ps.length);ps.forEach(p=>p[k]=n)});sync()},true));
for(const kind of ["home","reach"])on(kind,()=>setTool({kind,side:$("guideSide").value,label:"配列上でガイドの位置を指定"}));
on("deleteGuide",()=>change(()=>{if(guideIndex!==null)data.guides.splice(guideIndex,1);guideIndex=null}));
$("guideList").onchange=()=>{guideIndex=$("guideList").value===""?null:Number($("guideList").value);if(guideIndex!==null){const g=data.guides[guideIndex];$("guideSide").value=g.side;$("guideName").value=g.name;$("guideRadius").value=g.radius;selected.clear();active=null}render()};
for(const id of ["guideName","guideRadius"])$(id).addEventListener("change",()=>{if(guideIndex!==null)change(()=>{const g=data.guides[guideIndex];g.name=$("guideName").value;g.radius=g.kind==="reach"?finite("guideRadius",0,200):0},true)});
$("showGuides").onchange=draw;
$("ghost").onchange=draw;$("name").addEventListener("change",()=>change(()=>{data.name=$("name").value.trim()||"Prototype"}));
$("zoom").oninput=()=>setZoom(Number($("zoom").value));
on("fit",fit);on("fitLeft",()=>fitView("left"));on("fitRight",()=>fitView("right"));
on("zoomOut",()=>setZoom(data.view.zoom/1.25));on("zoomIn",()=>setZoom(data.view.zoom*1.25));
on("actual",()=>{world=bounds();setZoom(1);canvas.scrollLeft=0;canvas.scrollTop=0;draw()});
$("cal").onchange=()=>change(()=>{data.view.px_per_mm=finite("cal",.5,30);updateSize()});
on("calibrate",()=>change(()=>{data.view.px_per_mm=M.round(data.view.px_per_mm*100/finite("measured",1,1000));updateSize()}));
on("profileSave",()=>{const name=$("profileName").value.trim();if(!name)return;profiles[name]=data.view.px_per_mm;saveProfiles();profileOptions();$("profiles").value=name});
on("profileLoad",()=>{const name=$("profiles").value;if(Object.hasOwn(profiles,name))change(()=>{data.view.px_per_mm=profiles[name];$("profileName").value=name;updateSize()})});
on("profileDelete",()=>{const name=$("profiles").value;if(Object.hasOwn(profiles,name)){delete profiles[name];saveProfiles();profileOptions()}});
on("save",()=>{
 const out=M.clone(data);out.name=$("name").value.trim()||"Prototype";
 try{M.shapeCheck(out,base,cat)}catch(e){notice(e.message);return}
 const url=URL.createObjectURL(new Blob([JSON.stringify(snapshot(out),null,2)+"\n"],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="keyboard-shape.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 notice("JSON保存。干渉のある案も保存可能、CAD生成時に検証します。");
});
on("load",()=>$("file").click());
function importShape(raw){
 const incoming=project.read(raw,snapshot());
 change(()=>{setShape(incoming);selected.clear();active=null;guideIndex=null},true);
 updateSize();
 if(persist())notice("読み込み: "+data.name);
}
$("file").onchange=async()=>{const file=$("file").files[0];if(!file)return;try{if(file.size>2e6)throw Error("JSONが大きすぎます");importShape(JSON.parse(await file.text()))}catch(e){notice("読込失敗（現在の案は変更していません）: "+e.message)}finally{$("file").value=""}};

on("saveVariant",()=>{const name=$("name").value.trim()||"Prototype";if(name==="__proto__"||name==="constructor")return;if(Object.hasOwn(variants,name)&&!confirm("同名の案を上書きしますか？"))return;variants[name]=snapshot();persist();refreshVariants();$("variants").value="v:"+name;if(storageOK)notice("試作案をブラウザに記録しました")});
on("restoreVariant",()=>{const v=variants[$("variants").value.slice(2)];if(v)change(()=>{setShape(v);selected.clear();active=null;guideIndex=null;updateSize()},true)});
on("deleteVariant",()=>{const k=$("variants").value.slice(2);if(Object.hasOwn(variants,k)&&confirm("記録した案を消去しますか？")){delete variants[k];persist();refreshVariants();draw()}});
on("print",()=>{
 const area=$("printArea");area.replaceChildren();
 const outlines=Object.fromEntries(preview().halves.map(h=>[h.side,h.outline]));
  for(const side of ["left","right"]){
  const ps=data.parts.filter(p=>p.side===side);if(!ps.length)continue;
  const guideBounds=$("showGuides").checked?data.guides.filter(g=>g.side===side).map(g=>({x:g.x,y:g.y,width:Math.max(6,2*g.radius),height:Math.max(6,2*g.radius),angle:0})):[];
  const caseBounds=outlines?.[side].map(([x,y])=>({x,y,width:0,height:0,angle:0}))||[];
  const b=M.bounds([...ps,...guideBounds,...caseBounds]),w=Math.max(110,b.w+10),h=b.h+25;
  if(w>190||h>255){notice("A4実寸印刷範囲を超えています: "+side);return}
  const page=document.createElement("section");page.className="print-page";area.append(page);
  const label=document.createElement("p");label.textContent=data.name+" / "+side+" / 100%・余白10mm・拡大縮小なし";page.append(label);
  const s=element("svg",{width:w+"mm",height:h+"mm",viewBox:[b.x-5,b.y-5,w,h].join(" ")},page);
  if(outlines)drawCaseOutline(s,side,outlines[side],true);
  for(const p of ps)drawPart(s,p,{print:true,global:false});
  if($("showGuides").checked)for(const [i,g] of data.guides.entries())if(g.side===side)drawGuide(s,g,i,true,false);
  const y=b.y+b.h+9,x=b.x;
  element("path",{d:"M"+x+" "+y+" h100 M"+x+" "+(y-2)+" v4 M"+(x+100)+" "+(y-2)+" v4",stroke:"#111","stroke-width":.3,fill:"none"},s);
  element("text",{x:x+50,y:y+5,"text-anchor":"middle","font-size":3,fill:"#111"},s).textContent="100 mm";
 }
 window.print();
});
document.addEventListener("keydown",e=>{
 if(e.key==="Escape"){setTool(null);$("menu").hidden=true;return}
 if(e.target.matches("input,textarea,select,[contenteditable]")||drag)return;
 const key=e.key.toLowerCase();
 if((e.ctrlKey||e.metaKey)&&key==="z"){e.preventDefault();e.shiftKey?redoIt():undoIt();return}
 if((e.ctrlKey||e.metaKey)&&key==="y"){e.preventDefault();redoIt();return}
 if(studio?.in3D())return;
  if((e.ctrlKey||e.metaKey)&&key==="d"){e.preventDefault();$("duplicate").click();return}
 if(e.key==="Delete"){e.preventDefault();if(guideIndex!==null)$("deleteGuide").click();else $("delete").click();return}
 const dirs={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
 if(dirs[e.key]&&selected.size){e.preventDefault();const n=e.shiftKey?1:Number($("snap").value)||.1,[x,y]=dirs[e.key];change(()=>{M.move(data.parts,[...selected],x*n,y*n);sync()},true)}
});
const touchModes=[["touchPan","pan"],["touchEdit","edit"],["touchBox","box"]];
for(const [id,mode] of touchModes)on(id,()=>{
 touchMode=mode;
 for(const [button,value] of touchModes)$(button).setAttribute("aria-pressed",String(value===mode));
});
on("touchMulti",()=>{touchMulti=!touchMulti;$("touchMulti").setAttribute("aria-pressed",String(touchMulti))});
on("cancelTool",()=>setTool(null));
refreshVariants();profileOptions();world=bounds();updateSize();render();
if(narrow.matches||data.view.zoom===base.view.zoom)fitView(null,false);
new ResizeObserver(sizeScene).observe(canvas);
if(loaded.notice)notice(loaded.notice);
window.addEventListener("storage",e=>{if(e.key===storageKey||e.key===null)notice("別の画面で保存されました。再読み込みして最新の案を開いてください。")});

studio=createStudioView(boot,{
   read:snapshot,
   preview,
   dimensions:next=>change(()=>{dimensions=ShapeModel.dimensions(next)},true),
   previewDimensions:next=>{dimensions=ShapeModel.dimensions(next);draw()},
   commitPreview:before=>{remember(before);expand();render()},
   previewElectronics:next=>{electronics=ShapeModel.electronicsPlacement(next);draw()},
   cancelPreview:before=>{setShape(before);expand();render()},
   electronics:next=>change(()=>{electronics=ShapeModel.electronicsPlacement(next)},true),
   trial:id=>{if(id==="C")change(()=>{const view=data.view;setShape(project.read(boot.standard_shape??project.defaults));data.view=view},true);
     else if(boot.trials[id])importShape(boot.trials[id])},
   resetDimensions:()=>change(()=>{dimensions={...project.defaults.dimensions}},true),
   redraw2D:()=>{trimSelection();expand();render()},
   viewChanged:in3D=>{setTool(null);selected.clear();active=null;guideIndex=null;for(const id of ["editPanel","partsPanel","editTools"])$(id).hidden=in3D;render()},
   resize2D:()=>{updateSize();render()},
 });
const initialView=new URLSearchParams(location.search).get("view");
if(initialView==="3d"||initialView==="cad"&&boot.cad_meshes)studio.select(initialView);
