/* Offline editor: SVG world coordinates are in mm, independent of screen zoom. */
"use strict";
const M=DesignerModel, $=id=>document.getElementById(id);
const boot=JSON.parse($("design-data").textContent),base=boot.initial,cat=boot.catalog,axis=boot.mirror_axis;
const ns="http://www.w3.org/2000/svg";
const colors={key:"#9298a4",thumb:"var(--thumb)",palm:"var(--palm)",ball:"var(--ball)",dpad:"#ff9a00"};
const fills={key:"#363940",thumb:"#402758",palm:"#163d2c",ball:"#0d4b72",dpad:"#674000"};
const kindNames={key:"メインキー",thumb:"親指キー",dpad:"十字キー"};
const project=ShapeState.create(boot),storageKey=project.key;
const loaded=project.open();
let dimensions=loaded.draft.dimensions,electronics=loaded.draft.electronics,manual=loaded.draft.outlines??{};
const svg=$("scene"),drawing=$("drawing"),canvas=$("canvas");
let data=loaded.draft.candidate,selected=new Set(),active=null,drag=null,undo=[],redo=[],dirty=new Set(),world={x:-35,y:-35,w:350,h:180};
let studio;
const pcbMode=()=>studio?.mode==="pcb";
let pcbLayer="both", pcbCase=true;
const narrow=matchMedia("(max-width:800px)");
let touchMode="pan",touchMulti=false;
const touches=new Map();
let touchStart=null,pinch=null,touchBlocked=false;
function notice(t){$("notice").textContent=t}
function part(id){return data.parts.find(p=>p.id===id)}
function act(){return part(active)||data.parts.find(p=>selected.has(p.id))}
let frames={left:{dx:0,dy:0,rotation:0},right:{dx:0,dy:0,rotation:0}};
function updateOffsets(model=preview()){
 // Freeze the displayed coordinate frame during a drag.
 if(drag)return;
 const left=model.halves.find(h=>h.side==="left");
 for(const h of model.halves)frames[h.side]={rotation:h.rotation,dx:h.dx-(left?.dx??0),dy:h.dy};
}
let previewKey,previewValue;
function preview(){
 const key=JSON.stringify([data.parts,dimensions,electronics,manual]);
 if(key!==previewKey){previewValue=ShapeModel.previewModel(boot,data,dimensions,electronics,manual);previewKey=key}
 return previewValue;
}
function worldPoint(side,x,y){return ShapeModel.worldPoint(frames[side],x,y)}
function localVector(side,x,y){return ShapeModel.localVector(frames[side],x,y)}
function worldPart(p){const [x,y]=worldPoint(p.side,p.x,p.y);return {...p,x,y,angle:p.angle+frames[p.side].rotation}}
function element(tag,attrs,parent){
 const n=document.createElementNS(ns,tag);
 Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));
 if(parent)parent.append(n);return n;
}
function option(select,value,label=value){const o=document.createElement("option");o.value=value;o.textContent=label;select.append(o)}
function on(id,fn){$(id).addEventListener("click",fn)}
function snapshot(candidate=data){return M.clone(project.shape(candidate,dimensions,electronics,manual))}
function setShape(shape){const next=M.clone(shape);data=next.candidate;dimensions=next.dimensions;electronics=next.electronics;manual=next.outlines??{}}
function persist(){
 if(drag)return false;
 try{project.save(snapshot());return true}
 catch(e){notice(e.message);return false}
}
function visiblePart(p){return p&&(!studio||studio.visibleLayer(p.kind==="ball"?"ref-ball":"ref-caps"))}
function trimSelection(){selected=new Set([...selected].filter(id=>visiblePart(part(id))));if(!selected.has(active))active=[...selected][0]||null}
function remember(before){
 if(JSON.stringify(before)!==JSON.stringify(snapshot())){undo.push(before);if(undo.length>100)undo.shift();redo=[];persist()}
}
function change(fn,refit=false){
 const before=snapshot();
 try{fn();M.shapeCheck(data,base,cat,axis);remember(before);trimSelection();dirty.clear();if(refit)expand();render()}
 catch(e){setShape(before);trimSelection();updateSize();notice(e.message);render()}
}
function perSide(fn){
 for(const side of ["left","right"]){const ids=[...selected].filter(id=>part(id)?.side===side);if(ids.length)fn(ids)}
}
function sync(){if(act())M.sync(data.parts,[...selected],axis,act().side)}
function select(id,shift=false){
 const p=part(id);if(!visiblePart(p))return;
 const mode=$("mode").value;
 const ids=data.parts.filter(q=>visiblePart(q)&&q.side===p.side&&(q.id===id||
   mode==="column"&&p.column!==null&&q.column===p.column||
   mode==="row"&&p.row!==null&&q.row===p.row||
   mode==="group"&&q.kind===p.kind)).map(q=>q.id);
 if(!shift)selected.clear();
 const remove=shift&&ids.every(x=>selected.has(x));
 for(const x of ids){if(remove)selected.delete(x);else selected.add(x)}
 active=selected.has(id)?id:[...selected][0]||null;dirty.clear();
}
function downloadJSON(value,name){
 const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)+"\n"],{type:"application/json"}));
 const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function bounds(side=null){
 const model=preview();updateOffsets(model);
 const pts=data.parts.filter(p=>!side||p.side===side).map(worldPart);
 const outlines=Object.fromEntries(model.halves.map(h=>[h.side,h.outline]));
 for(const [half,points] of Object.entries(outlines)){
  if(!side||side===half)pts.push(...points.map(([x,y])=>{const [u,v]=worldPoint(half,x,y);return {x:u,y:v,width:0,height:0,angle:0}}));
 }
 if(studio&&["ref-battery","ref-bmp","ref-usb-access","ref-hatch"].some(studio.visibleLayer))for(const half of ["left","right"].filter(h=>(!side||h===side)&&data.parts.some(p=>p.side===h)))
  pts.push(...ShapeModel.electronicsBoxes(electronics,boot.electronics_spec,boot.electronics_floor,dimensions.height,axis,half).map(worldPart));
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
 if(drag)return;
 const rect=canvas.getBoundingClientRect();
 const x=cx??rect.left+canvas.clientWidth/2,y=cy??rect.top+canvas.clientHeight/2;
 const anchor=coordinate({clientX:x,clientY:y});
 data.view.zoom=Math.min(5,Math.max(.1,z));updateSize();
 const at=anchor.matrixTransform(svg.getScreenCTM());
 canvas.scrollLeft+=at.x-(nx??x);canvas.scrollTop+=at.y-(ny??y);
 if(save){persist();draw()}
}
const rulerMM=Number($("measured").defaultValue);
function drawRuler(){
 const r=$("ruler"),z=data.view.px_per_mm,w=rulerMM+4;
 r.replaceChildren();r.style.width=w*z+"px";r.style.height=8*z+"px";r.setAttribute("viewBox","-2 0 "+w+" 8");
 element("path",{d:"M0 1 H"+rulerMM,stroke:"#eee","stroke-width":.3},r);
 for(let i=0;i<=rulerMM;i++){element("path",{d:"M"+i+" 1 v"+(i%10===0?3:i%5===0?2:1),stroke:"#eee","stroke-width":.2},r);if(i%10===0)element("text",{x:i,y:6,"font-size":2,"text-anchor":"middle",fill:"#eee"},r).textContent=i}
}
function drawPart(root,p,{bad=false,chosen=false}={}){
 const q=worldPart(p);
 const g=element("g",{transform:"translate("+q.x+" "+q.y+") rotate("+q.angle+")",class:"part"+(bad?" invalid":"")+(chosen?" selected":"")},root);
 g.dataset.id=p.id;
 const color=colors[p.kind],fill=fills[p.kind];
 const common={class:"outline",stroke:color,fill,"stroke-width":.48};
 if(p.kind==="ball"){
  element("circle",{...common,r:p.width/2,"stroke-dasharray":"1 1",fill:"none"},g);
  element("circle",{r:p.diameter/2,stroke:color,fill,"stroke-width":.5},g);
 }else if(p.kind==="dpad"){
  element("circle",{...common,r:boot.dpad.surface_envelope_mm/2,"stroke-dasharray":"1 1",fill:"none"},g);
  const r=boot.dpad.cap_diameter_mm/2;
  element("circle",{...common,r},g);
  const outline=boot.dpad.face_outline;
  element("path",{d:"M "+outline.map(([x,y])=>`${x} ${y}`).join(" L ")+" Z",stroke:color,fill:color,"fill-opacity":.25,"pointer-events":"none"},g);
 }else{
  element("rect",{...common,x:-p.width/2,y:-p.height/2,width:p.width,height:p.height,rx:1.1},g);
  if(M.keys(p))element("rect",{x:-boot.switch_cutout/2,y:-boot.switch_cutout/2,width:boot.switch_cutout,height:boot.switch_cutout,fill:"none",stroke:"#626771","stroke-width":.2,"pointer-events":"none"},g);
 }
 element("text",{class:"part-label",y:1,fill:"#eee","font-size":p.kind==="ball"?3.6:2.7,"text-anchor":"middle"},g).textContent=p.kind==="ball"?"Ø"+p.diameter:p.kind==="dpad"?"":p.kind==="palm"?p.id+" "+p.cap:p.id;
 if(chosen&&p.kind!=="ball"&&p.id===active){
  element("path",{d:"M0 "+(-p.height/2)+" v-5",stroke:"var(--accent)","stroke-width":.5},g);
  const h=element("circle",{cx:0,cy:-p.height/2-5,r:2.2,fill:"var(--accent)",class:"handle"},g);h.dataset.rotate=p.id;
 }
}
function drawCaseOutline(root,side,points){
 element("polygon",{points:points.map(([x,y])=>worldPoint(side,x,y).join(",")).join(" "),
  "data-case-side":side,fill:"none",stroke:"#797979","stroke-width":.5,"pointer-events":"none"},root);
}
function drawPCB(model){
 const current=boot.pcb&&ShapeModel.cadOutlines(boot,data,dimensions,electronics,manual);
 const panel=$("pcb-checks");
 panel.replaceChildren();
 for(const button of $("pcb-controls").querySelectorAll("[data-pcb-layer]"))button.disabled=!current;
 for(const {side,outline,pcbOutline} of model.halves){
  if(pcbCase)drawCaseOutline(drawing,side,outline);
  const board=current&&boot.pcb.sides[side];
  const {dx,dy,rotation}=frames[side];
  const root=element("g",{"data-pcb-side":side,transform:"translate("+dx+" "+dy+") rotate("+rotation+")"},drawing);
  if(!board){
   if(pcbOutline)element("polygon",{points:pcbOutline.map(p=>p.join(",")).join(" "),
    "data-pcb-approximate":"",fill:"none",stroke:"#63b593","stroke-width":.45,"stroke-dasharray":"2 1"},root);
   continue;
  }
  element("path",{d:board.outline,"data-pcb-outline":"",fill:"#162b25","fill-rule":"evenodd",stroke:"#9fd2bc","stroke-width":.35},root);
  const visible=layer=>pcbLayer==="both"||layer===pcbLayer;
  for(const layer of ["back","front"].filter(visible)){
   const tracks=element("g",{"data-pcb-copper":layer,class:"pcb-"+layer,fill:"currentColor"},root);
   for(const kind of ["traces","lands"])for(const [net,d] of Object.entries(board.layers[layer][kind])){
    const p=element("path",{d,"data-net":net,"data-pcb-kind":kind,opacity:kind==="traces"?.8:1},tracks);
    if(net)element("title",{},p).textContent=net.replace(/^\//,"");
   }
  }
  for(const hole of board.holes){
   if(Array.isArray(hole))element("circle",{cx:hole[0],cy:hole[1],r:hole[2],fill:"#101414","data-pcb-hole":""},root);
   else element("path",{d:hole,fill:"#101414","data-pcb-hole":""},root);
  }
  for(const [layer,ref,value,x,y,d] of board.parts.filter(p=>visible(p[0]))){
   const g=element("g",{"data-pcb-part":ref,"data-pcb-face":layer},root);
   if(d)element("path",{d,fill:layer==="front"?"#ddd":"#a9bdc9",opacity:.5},g);
   element("title",{},g).textContent=ref+" · "+value;
   element("text",{x,y,class:"pcb-label",fill:"#fff","font-size":1.6,"text-anchor":"middle"},g).textContent=ref;
  }
  const drc=board.drc;
  const line=document.createElement("div");
  line.textContent=(side==="left"?"左":"右")+"：ERC 通過 ／ "+(drc
   ? "DRC "+drc.violations+"件・未配線 "+drc.unconnected+"件（配置済み分）"
   : "配置のみ・未配線・DRC未実施")+" ／ 未配置 "+(board.unplaced.join("、")||"なし");
  panel.append(line);
 }
 const status=$("status");
 status.classList.toggle("bad",!current);
 status.textContent=current ? "暫定PCB · 発注・製造・通電不可" : (boot.pcb
  ? "編集中の外形概略のみ · 現在案のPCBは未生成"
  : "PCB生成結果なし · 外形概略のみ");
 return new Set();
}
function draw(){
 const model=preview();updateOffsets(model);
 drawing.replaceChildren();
 if(pcbMode())return drawPCB(model);
 const show=name=>!studio||studio.visibleLayer(name);
 const showElectronics=studio&&["ref-battery","ref-bmp","ref-usb-access","ref-hatch"].some(show);
 const visibleOutline=Object.fromEntries(model.halves.map(h=>[h.side,h.outline]));
 if($("outlineTools").open||studio?.visibleLayer("ref-pcb"))for(const h of model.halves){
  const profile=model.caseProfile;
  const inner=profile&&h.side==="left"?profile.map(([x,y])=>[axis-x,y]):profile??h.innerOutline;
  for(const [points,color] of [[$("outlineTools").open?inner:null,"#ff9a00"],[h.pcbOutline,"#00f050"]]){
   if(points)element("polygon",{points:points.map(([x,y])=>worldPoint(h.side,x,y).join(",")).join(" "),fill:"none",stroke:color,"stroke-width":.5,"stroke-dasharray":"2 1","pointer-events":"none"},drawing);
  }
 }
 if(visibleOutline&&(show("upper")||show("bottom")))for(const [side,points] of Object.entries(visibleOutline))drawCaseOutline(drawing,side,points);
 for(const side of ["left","right"]){
  const parts=data.parts.filter(p=>p.side===side).map(worldPart);
  if(!parts.length)continue;
  const b=M.bounds(parts);
  element("text",{x:b.x+b.w/2,y:b.y-7,fill:"#aaa","font-size":4,"text-anchor":"middle"},drawing).textContent=side==="left"?"L":"R";
 }
 const pairs=M.conflicts(data.parts,boot.dpad.surface_envelope_mm),bad=new Set(pairs.flat());
 for(const p of data.parts)if(show(p.kind==="ball"?"ref-ball":"ref-caps"))drawPart(drawing,p,{bad:bad.has(p.id),chosen:selected.has(p.id)});
 if(show("upper")&&model.ballOpeningRadius){
  const q=worldPart(model.ball);
  element("circle",{cx:q.x,cy:q.y,r:model.ballOpeningRadius,
   "data-ball-opening":"right",fill:"none",stroke:"#a3a9b7","stroke-width":.3,"pointer-events":"none"},drawing);
 }
 if(showElectronics)for(const side of ["left","right"].filter(h=>data.parts.some(p=>p.side===h))){
  const boxes=ShapeModel.electronicsBoxes(electronics,boot.electronics_spec,boot.electronics_floor,dimensions.height,axis,side);
  for(const b of boxes.filter(p=>["hatch","usb","battery","board","receptacle"].includes(p.name)&&show(studio.boxLayer(p.name)))){
   const active=studio.electronicKind()===b.kind,main=["battery","board"].includes(b.name),color=b.kind==="battery"?"#ffe500":"#009dff";
   const q=worldPart(b);
   const g=element("g",{transform:"translate("+q.x+" "+q.y+") rotate("+q.angle+")"},drawing);
   const attrs={x:-b.width/2,y:-b.height/2,width:b.width,height:b.height,rx:.6,stroke:color,"stroke-width":active?.8:.45,fill:color,"fill-opacity":main?.45:.06};
   if(main&&studio.electronicsVisible()){g.dataset.electronic=b.kind;g.dataset.side=side}
   else if(main){g.setAttribute("pointer-events","none");g.dataset.electronicsView=b.kind}
   else {attrs["stroke-dasharray"]="2 1";attrs["pointer-events"]="none"}
   element("rect",attrs,g);
   if(main)element("text",{fill:"#fff","font-size":3,"text-anchor":"middle",y:1},g).textContent=b.kind==="battery"?"AA":"BMP";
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
  button.textContent=p.id+" · "+(p.kind==="ball"?"Ø"+p.diameter:p.kind==="palm"?p.cap:kindNames[p.kind])+(p.pair?" ↔":"");
  button.style.setProperty("--part-color",colors[p.kind]);
  button.disabled=!visiblePart(p);button.setAttribute("aria-pressed",String(selected.has(p.id)));
  button.classList.toggle("bad",bad.has(p.id));
  button.onclick=e=>{select(p.id,e.shiftKey||touchMulti);render()};
  list.append(button);
 }
 $("count").textContent=data.parts.length+"点";$("name").value=data.name;
 $("undo").disabled=!undo.length;$("redo").disabled=!redo.length;
 const p=act(),ps=data.parts.filter(q=>selected.has(q.id));
 $("widthLabel").textContent=ps.length&&ps.every(q=>q.kind==="ball")?"ホルダー外径":"幅";
 $("selection").textContent=p?p.id+(ps.length>1?"（XY基準）":"")+" · "+ps.length+"個選択"+(p.pair?" ↔ "+p.pair:""):"";
 $("selection").hidden=$("props").hidden=!p;
 $("selectionHint").hidden=!!p;
 for(const input of document.querySelectorAll("[data-prop]")){
  const k=input.dataset.prop,all=(fn)=>ps.length>0&&ps.every(fn);
  const enabled=!!p&&(k==="cap"?all(q=>M.keys(q)&&q.kind!=="palm"):k==="width"?all(q=>q.kind==="ball"):k==="angle"?all(q=>q.kind!=="ball"):true);
  input.disabled=input.closest(".field").hidden=!enabled;
  input.value=p&&enabled&&(k==="x"||k==="y"||ps.every(q=>q[k]===p[k]))?(p[k]??""):"";
 }
 dirty.clear();$("applyProps").disabled=!p;
 if($("outlineTools").open&&!outlineDirty)outlineText();
 studio?.refresh();
}
function coordinate(e){
 const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform(svg.getScreenCTM().inverse());
}
function snap(v){const s=Number($("snap").value);return M.round(s?Math.round(v/s)*s:v)}
function selectedPivot(side){const ps=data.parts.filter(p=>selected.has(p.id)&&p.side===side);const [x,y]=worldPoint(side,ps.reduce((n,p)=>n+p.x,0)/ps.length,ps.reduce((n,p)=>n+p.y,0)/ps.length);return {x,y}}
function beginPointer(e,additive=e.shiftKey){
 if(drag)return;
 if(e.button===1||pcbMode()&&e.button===0&&e.pointerType!=="touch"){e.preventDefault();drag={kind:"pan",id:e.pointerId,x:e.clientX,y:e.clientY,left:canvas.scrollLeft,top:canvas.scrollTop};svg.setPointerCapture(e.pointerId);return}
 if(pcbMode())return;
 if(e.button!==0)return;e.preventDefault();const at=coordinate(e),node=e.target.closest("[data-id]"),handle=e.target.closest("[data-rotate]");
 const electronic=e.target.closest("[data-electronic]");
 if(electronic&&studio?.electronicsVisible()){
  studio.selectElectronic(electronic.dataset.electronic);
  selected.clear();active=null;
  const kind=electronic.dataset.electronic,side=electronic.dataset.side,pose=electronics[kind];
  drag={kind:"electronic",id:e.pointerId,start:at,electronicBefore:snapshot(),part:kind,side,
   rotate:e.shiftKey||$("electronics-turn").checked,pivot:worldPoint(side,ShapeModel.mirrored(kind,side)?axis-pose.x:pose.x,pose.y)};
  if(e.pointerType!=="touch")svg.setPointerCapture(e.pointerId);
  render();return;
 }
 if(node){
  const id=node.dataset.id;if(!selected.has(id)||additive)select(id,additive);else active=id;
  if(!selected.has(id)){render();return}
  const p=act();drag={kind:handle?"rotate":"move",id:e.pointerId,start:at,before:M.clone(data),side:p.side,pivot:selectedPivot(p.side)};
 }else{
  if(!additive)selected.clear();active=[...selected][0]||null;
  drag={kind:"box",id:e.pointerId,start:at,end:at,prior:new Set(selected)};
 }
 if(e.pointerType!=="touch")svg.setPointerCapture(e.pointerId);render();
}
function movePointer(e){
 if(!drag||e.pointerId!==drag.id)return;
 if(drag.kind==="pan"){canvas.scrollLeft=drag.left-(e.clientX-drag.x);canvas.scrollTop=drag.top-(e.clientY-drag.y);return}
 const at=coordinate(e);if(drag.kind==="box"){drag.end=at;draw();return}
 if(drag.kind==="electronic"){
  const [u,v]=localVector(drag.side,at.x-drag.start.x,at.y-drag.start.y);
  const [x,y]=drag.pivot;
  electronics=drag.rotate?ShapeModel.turnElectronics(drag.electronicBefore.electronics,drag.part,drag.side,
   [drag.start.x-x,drag.start.y-y],[at.x-x,at.y-y]):
   ShapeModel.moveElectronics(drag.electronicBefore.electronics,drag.part,drag.side,snap(u),snap(v));
  draw();studio?.refresh();return;
 }
 data=M.clone(drag.before);
 if(drag.kind==="move"){perSide(ids=>{const [u,v]=localVector(part(ids[0]).side,at.x-drag.start.x,at.y-drag.start.y);M.move(data.parts,ids,snap(u),snap(v))});sync()}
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
 else if(d.before){if(cancel)data=d.before;else{try{M.shapeCheck(data,base,cat,axis);remember(snapshot(d.before));expand()}catch(err){data=d.before;notice(err.message)}}}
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
  touchStart={event:e,left:canvas.scrollLeft,top:canvas.scrollTop,selected:new Set(selected),active,moved:false};
  return;
 }
 if(drag?.electronicBefore)setShape(drag.electronicBefore);
 else if(drag?.before)data=drag.before;
 drag=null;
 if(touchStart){selected=touchStart.selected;active=touchStart.active;render()}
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
  if(touchMode==="box"&&!pcbMode()){
   const at=coordinate(s.event);if(!touchMulti)selected.clear();
   active=[...selected][0]||null;
   drag={kind:"box",id:e.pointerId,start:at,end:at,prior:new Set(selected)};
  }else if(touchMode==="edit"&&!pcbMode()&&s.event.target.closest("[data-id],[data-electronic]")){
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
  if(cancel){selected=s.selected;active=s.active;render()}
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
function finite(id,min,max){const raw=$(id).value,v=Number(raw);if(!raw.trim()||!Number.isFinite(v)||v<min||v>max)throw Error("数値範囲を確認: "+id);return v}
function undoIt(){if(!undo.length)return;redo.push(snapshot());setShape(undo.pop());trimSelection();expand();persist();render()}
function redoIt(){if(!redo.length)return;undo.push(snapshot());setShape(redo.pop());trimSelection();expand();persist();render()}
on("undo",undoIt);on("redo",redoIt);
let outlineDirty=false;
function outlineText(){
 outlineDirty=false;
 const key=$("outlineKind").value,h=preview().halves.find(h=>h.side==="right");
 const poly=manual[key]??(key==="case"?(preview().caseProfile??h?.innerOutline):h?.pcbOutline);
 $("outlinePoints").value=poly?poly.map(p=>p.join(" ")).join("\n"):"";
 $("outlineMode").textContent=Object.hasOwn(manual,key)?"手動":"自動";
}
$("outlineKind").onchange=outlineText;
$("outlinePoints").oninput=()=>{outlineDirty=true};
$("outlineTools").addEventListener("toggle",()=>{if($("outlineTools").open)outlineText();draw()});
on("outlineLoad",outlineText);
on("outlineApply",()=>change(()=>{
 const key=$("outlineKind").value,poly=$("outlinePoints").value.trim().split(/\n+/).map(line=>line.trim().split(/\s+/).map(Number));
 manual=ShapeModel.manualOutlines({...manual,[key]:poly});outlineDirty=false;
},true));
on("outlineAuto",()=>change(()=>{delete manual[$("outlineKind").value];outlineDirty=false},true));
on("reset",()=>{if(confirm("登録時の配列・寸法・電子部品配置に戻しますか？"))change(()=>{const view=data.view;setShape(project.defaults);data.view=view;selected.clear();active=null},true)});
for(const k of Object.keys(cat.keycaps))option($("cap"),k);
for(const input of document.querySelectorAll("[data-prop]"))input.addEventListener("input",()=>dirty.add(input.dataset.prop));
on("applyProps",()=>{
 const values={};
 for(const input of document.querySelectorAll("[data-prop]")){
  const k=input.dataset.prop;if(input.disabled||!dirty.has(k))continue;
  const raw=input.value;
  if(k==="cap")values[k]=raw;
  else if(!raw.trim()||!Number.isFinite(Number(raw))){notice("不正な数値");return}
  else values[k]=Number(raw);
 }
 change(()=>{
  if(selected.size>1&&("x" in values||"y" in values)){
   const p=act();
   M.move(data.parts,[...selected],(values.x??p.x)-p.x,(values.y??p.y)-p.y);
   delete values.x;delete values.y;
  }
  for(const p of data.parts.filter(p=>selected.has(p.id))){
   Object.assign(p,values);
   if(p.kind==="ball")p.height=p.width;
   if("angle" in values)p.angle=M.angle(p.angle);
   if("cap" in values)[p.width,p.height]=cat.keycaps[p.cap];
  }
  sync();
 },true);
});
on("rotate",()=>change(()=>{const n=finite("rot",-360,360);perSide(ids=>M.rotate(data.parts,ids,n));sync()},true));
on("stretch",()=>change(()=>{const x=finite("sx",.1,5),y=finite("sy",.1,5);perSide(ids=>M.stretch(data.parts,ids,x,y));sync()},true));
for(const [id,k] of [["pitchX","x"],["pitchY","y"]])on(id,()=>change(()=>{const n=finite("pitch",1,200);perSide(ids=>M.distribute(data.parts,ids,k,n));sync()},true));
$("name").addEventListener("change",()=>change(()=>{data.name=$("name").value.trim()||"無題の設計"}));
$("zoom").oninput=()=>setZoom(Number($("zoom").value));
on("fit",fit);on("fitLeft",()=>fitView("left"));on("fitRight",()=>fitView("right"));
on("zoomOut",()=>setZoom(data.view.zoom/1.25));on("zoomIn",()=>setZoom(data.view.zoom*1.25));
on("actual",()=>{world=bounds();setZoom(1);canvas.scrollLeft=0;canvas.scrollTop=0;draw()});
$("cal").onchange=()=>change(()=>{data.view.px_per_mm=finite("cal",.5,30);updateSize()});
on("calibrate",()=>change(()=>{data.view.px_per_mm=M.round(data.view.px_per_mm*rulerMM/finite("measured",1,1000));updateSize()}));
on("save",()=>{
 if(drag)return;
 const out=M.clone(data);out.name=$("name").value.trim()||"無題の設計";
 try{M.shapeCheck(out,base,cat,axis)}catch(e){notice(e.message);return}
 downloadJSON(snapshot(out),"keyboard-shape.json");
 notice(electronics.left_controller?"検討用JSONを保存しました。BMPの個別配置は製造CADには未対応です。":"JSON保存。干渉のある案も保存可能、CAD生成時に検証します。");
});
on("load",()=>$("file").click());
$("save-previous").hidden=!project.previousDraft();
on("save-previous",()=>{
 const draft=project.previousDraft();
 if(draft)downloadJSON(draft,"keyboard-shape-previous.json");
 else notice("以前の保存案を読み出せません。再読み込みしてください。");
});
function importShape(raw){
 const incoming=project.read(raw);
 incoming.candidate.view.px_per_mm=data.view.px_per_mm;
 change(()=>{setShape(incoming);selected.clear();active=null},true);
 updateSize();
 if(persist())notice("読み込み: "+data.name);
}
$("file").onchange=async()=>{const file=$("file").files[0];if(!file)return;try{if(file.size>2e6)throw Error("JSONが大きすぎます");importShape(JSON.parse(await file.text()))}catch(e){notice("読込失敗（編集内容は変更していません）: "+e.message)}finally{$("file").value=""}};

document.addEventListener("keydown",e=>{
 if(e.target.matches("input,textarea,select,[contenteditable]")||drag)return;
 const key=e.key.toLowerCase();
 if((e.ctrlKey||e.metaKey)&&key==="z"){e.preventDefault();e.shiftKey?redoIt():undoIt();return}
 if((e.ctrlKey||e.metaKey)&&key==="y"){e.preventDefault();redoIt();return}
});
const touchModes=[["touchPan","pan"],["touchEdit","edit"],["touchBox","box"]];
for(const [id,mode] of touchModes)on(id,()=>{
 touchMode=mode;
 for(const [button,value] of touchModes)$(button).setAttribute("aria-pressed",String(value===mode));
});
on("touchMulti",()=>{touchMulti=!touchMulti;$("touchMulti").setAttribute("aria-pressed",String(touchMulti))});
for(const b of $("pcb-controls").querySelectorAll("[data-pcb-layer]"))b.onclick=()=>{
 pcbLayer=b.dataset.pcbLayer;
 for(const other of $("pcb-controls").querySelectorAll("[data-pcb-layer]"))other.setAttribute("aria-pressed",String(other===b));
 draw();
};
on("pcb-case",()=>{pcbCase=!pcbCase;$("pcb-case").setAttribute("aria-pressed",String(pcbCase));draw()});
world=bounds();updateSize();render();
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
   resetDimensions:()=>change(()=>{dimensions={...project.defaults.dimensions}},true),
   redraw2D:()=>{trimSelection();expand();render()},
   viewChanged:in3D=>{selected.clear();active=null;for(const id of ["editPanel","partsPanel","editTools"])$(id).hidden=in3D;render()},
   resize2D:()=>{updateSize();render()},
 });
const initialView=new URLSearchParams(location.search).get("view");
if(initialView==="3d"||initialView==="pcb"||initialView==="cad"&&boot.cad_meshes)studio.select(initialView);
