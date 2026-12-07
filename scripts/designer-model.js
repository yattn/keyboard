/* Pure geometry and edit operations shared by browser and Node tests. */
(function (root) {
"use strict";
const clone = x => JSON.parse(JSON.stringify(x));
const rad = a => a * Math.PI / 180;
const round = x => Math.round(x * 10000) / 10000;
const angle = a => ((a + 180) % 360 + 360) % 360 - 180;
const keys = p => p.kind === "key" || p.kind === "thumb" || p.kind === "palm";
const corners = p => {
  const c=Math.cos(rad(p.angle)),s=Math.sin(rad(p.angle));
  return [[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>{
    const x=i*p.width/2,y=j*p.height/2;
    return [p.x+x*c-y*s,p.y+x*s+y*c];
  });
};
function overlap(a,b) {
  if(a.kind==="ball"||b.kind==="ball"){
    if(b.kind==="ball")[a,b]=[b,a];
    const t=rad(-b.angle),dx=a.x-b.x,dy=a.y-b.y;
    const x=dx*Math.cos(t)-dy*Math.sin(t),y=dx*Math.sin(t)+dy*Math.cos(t);
    return Math.max(Math.abs(x)-b.width/2,0)**2+Math.max(Math.abs(y)-b.height/2,0)**2<(a.width/2)**2-1e-8;
  }
  const ac=corners(a),bc=corners(b);
  for(const p of [a,b]){
    const t=rad(p.angle);
    for(const [u,v] of [[Math.cos(t),Math.sin(t)],[-Math.sin(t),Math.cos(t)]]){
      const ap=ac.map(([x,y])=>x*u+y*v),bp=bc.map(([x,y])=>x*u+y*v);
      if(Math.min(Math.max(...ap),Math.max(...bp))-Math.max(Math.min(...ap),Math.min(...bp))<=1e-8)return false;
    }
  }
  return true;
}
function conflicts(parts) {
  const out=[];
  for(let i=0;i<parts.length;i++)for(let j=i+1;j<parts.length;j++){
    if(parts[i].side===parts[j].side&&overlap(parts[i],parts[j]))out.push([parts[i].id,parts[j].id]);
  }
  return out;
}
function bounds(parts) {
  if(!parts.length)return {x:0,y:0,w:1,h:1};
  const v=parts.flatMap(corners),xs=v.map(p=>p[0]),ys=v.map(p=>p[1]);
  const x=Math.min(...xs),y=Math.min(...ys);
  return {x,y,w:Math.max(...xs)-x,h:Math.max(...ys)-y};
}
function counterpart(parts,p){return p.pair?parts.find(q=>q.id!==p.id&&q.pair===p.pair):undefined}
function sync(parts,ids,axis,activeSide) {
  const set=new Set(ids);
  for(const p of parts.filter(p=>set.has(p.id))){
    const q=counterpart(parts,p);
    if(!q||set.has(q.id)&&p.side!==activeSide)continue;
    Object.assign(q,{x:round(axis-p.x),y:p.y,angle:angle(-p.angle),width:p.width,height:p.height,
      cap:p.cap,radius:p.radius,direction:angle(-p.direction),row:p.row,column:p.column,group:p.group});
  }
}
function move(parts,ids,dx,dy) {
  for(const p of parts)if(ids.includes(p.id)){p.x=round(p.x+dx);p.y=round(p.y+dy)}
}
function rotate(parts,ids,degrees) {
  const ps=parts.filter(p=>ids.includes(p.id));
  if(!ps.length)return;
  const x=ps.reduce((s,p)=>s+p.x,0)/ps.length,y=ps.reduce((s,p)=>s+p.y,0)/ps.length;
  const c=Math.cos(rad(degrees)),s=Math.sin(rad(degrees));
  for(const p of ps){
    const dx=p.x-x,dy=p.y-y;
    p.x=round(x+dx*c-dy*s);p.y=round(y+dx*s+dy*c);
    if(p.kind!=="ball")p.angle=angle(p.angle+degrees);
  }
}
function stretch(parts,ids,sx,sy) {
  const ps=parts.filter(p=>ids.includes(p.id));if(!ps.length)return;
  const x=ps.reduce((s,p)=>s+p.x,0)/ps.length,y=ps.reduce((s,p)=>s+p.y,0)/ps.length;
  for(const p of ps){p.x=round(x+(p.x-x)*sx);p.y=round(y+(p.y-y)*sy)}
}
function distribute(parts,ids,axis,pitch) {
  const ps=parts.filter(p=>ids.includes(p.id)).sort((a,b)=>a[axis]-b[axis]);
  if(!ps.length)return;
  const origin=ps[0][axis];
  ps.forEach((p,i)=>p[axis]=round(origin+i*pitch));
}
function newId(parts,prefix) {
  let n=1;while(parts.some(p=>p.id===prefix+n||p.pair===prefix+n))n++;
  return prefix+n;
}
function unpair(parts,p){const q=counterpart(parts,p);if(q)q.pair=null;p.pair=null}
function remove(parts,ids,mirror) {
  const set=new Set(ids);
  for(const p of parts.filter(p=>set.has(p.id))){
    const q=counterpart(parts,p);
    if(q&&mirror)set.add(q.id);
  }
  const result=parts.filter(p=>!set.has(p.id));
  for(const p of result)if(p.pair&&!counterpart(result,p))p.pair=null;
  return result;
}
function add(parts,side,kind,x,y,catalog,mirror,axis,source=null) {
  if(kind==="ball"&&(side!=="right"||parts.some(p=>p.kind==="ball")))throw Error("ボールは右に1個まで");
  if(parts.length+(mirror&&kind!=="ball"?2:1)>200)throw Error("最大200部品");
  const p={id:newId(parts,side==="left"?"L_NEW":"R_NEW"),side,kind,x:round(x),y:round(y),width:18,height:18,angle:0,
    pair:null,row:null,column:null,group:kind==="thumb"?"thumb":"",cap:keys({kind})?"1U":null,diameter:null,radius:0,direction:0};
  if(kind==="palm")Object.assign(p,{width:catalog.keycaps["1.5U"][0],height:catalog.keycaps["1.5U"][1],cap:"1.5U"});
  if(kind==="ball"){const d=catalog.ball_diameters_mm[0];Object.assign(p,{diameter:d,width:d+5,height:d+5})}
  if(source){for(const k of ["width","height","angle","row","column","group","cap","diameter","radius","direction"])p[k]=source[k]}
  parts.push(p);
  if(mirror&&kind!=="ball"){
    const pair=newId(parts,"PAIR"),q={...p,id:newId(parts,side==="left"?"R_NEW":"L_NEW"),
      side:side==="left"?"right":"left",pair,x:round(axis-p.x),angle:angle(-p.angle),direction:angle(-p.direction)};
    p.pair=pair;parts.push(q);
  }
  return p;
}
function link(parts,a,b){
  if(!a||!b||a.side===b.side||a.kind!==b.kind||a.kind==="ball")throw Error("左右の同種部品を2個選択");
  unpair(parts,a);unpair(parts,b);
  a.pair=b.pair=newId(parts,"PAIR");
}
function shapeCheck(data,base,cat){
  const exact=(obj,fields)=>obj&&Object.keys(obj).sort().join(",")===fields.split(" ").sort().join(",");
  const validId=x=>typeof x==="string"&&/^[A-Za-z0-9_-]{1,64}$/.test(x);
  const num=(x,l,h)=>typeof x==="number"&&Number.isFinite(x)&&x>=l&&x<=h;
  if(!exact(data,"version revision name parts guides view")||data.version!==2||data.revision!==base.revision||typeof data.name!=="string"||!data.name.length||data.name.length>100||
    !Array.isArray(data.parts)||!data.parts.length||data.parts.length>200||!Array.isArray(data.guides)||data.guides.length>100)throw Error("試作案の形式または元設計が一致しません");
  const ids=new Set(),pairs=new Map();let balls=0;
  for(const p of data.parts){
    if(!exact(p,"id side kind x y width height angle pair row column group cap diameter radius direction")||!validId(p.id)||ids.has(p.id)||!["left","right"].includes(p.side)||!["key","thumb","ball","palm"].includes(p.kind)||
      !num(p.x,-1000,1000)||!num(p.y,-1000,1000)||!num(p.width,1,200)||!num(p.height,1,200)||!num(p.angle,-360,360)||
      !num(p.radius,0,Math.min(p.width,p.height)/2)||!num(p.direction,-360,360)||
      ![p.row,p.column].every(v=>v===null||Number.isInteger(v)&&num(v,0,99))||typeof p.group!=="string"||p.group.length>64)throw Error("不正な部品");
    ids.add(p.id);
    if(p.pair!==null){if(!validId(p.pair)||p.kind==="ball")throw Error("不正なペア");if(!pairs.has(p.pair))pairs.set(p.pair,[]);pairs.get(p.pair).push(p)}
    if(p.kind==="palm"&&p.cap!=="1.5U")throw Error("PALMは既製1.5Uキーキャップを使用");
    if(keys(p)){const dims=cat.keycaps[p.cap];if(!Array.isArray(dims)||dims[0]!==p.width||dims[1]!==p.height)throw Error("キーサイズはカタログから選択")}
    else if(p.cap!==null)throw Error("不正なキーサイズ");
    if(p.kind==="ball"){
      if(++balls>1||p.side!=="right"||!cat.ball_diameters_mm.includes(p.diameter)||p.width!==p.height||p.width<p.diameter||p.angle!==0)throw Error("不正なボール径またはホルダー");
    }else if(p.diameter!==null)throw Error("不正なボール径");
  }
  for(const ps of pairs.values())if(ps.length!==2||ps[0].side===ps[1].side||ps[0].kind!==ps[1].kind)throw Error("不正な左右ペア");
  for(const g of data.guides)if(!exact(g,"side kind name x y radius")||!["left","right"].includes(g.side)||!["home","reach"].includes(g.kind)||typeof g.name!=="string"||g.name.length>80||!num(g.x,-1000,1000)||!num(g.y,-1000,1000)||!num(g.radius,0,200))throw Error("不正なガイド");
  const v=data.view;if(!exact(v,"gap px_per_mm zoom")||!num(v.gap,0,300)||!num(v.px_per_mm,.5,30)||!num(v.zoom,.1,5))throw Error("不正な表示設定");
  return data;
}
// Repair the exact legacy default topology, not explicitly customized pairs.
function repairLegacyThumbPairs(parts) {
  const old={L_T0:"_T0",L_T1:"_T1",L_T2:null,R_T0:"_T0",R_T1:"_T1"};
  const byId=Object.fromEntries(parts.map(p=>[p.id,p]));
  if(!Object.entries(old).every(([id,pair])=>byId[id]?.kind==="thumb"&&byId[id].pair===pair))return false;
  byId.L_T0.pair=null;
  byId.L_T2.pair="_T0";
  return true;
}
function ballDimensions(p, values, catalog) {
  const diameter = values.diameter ?? p.diameter;
  if (!catalog.ball_diameters_mm.includes(diameter)) throw Error("ボール径はカタログから選択");
  // Preserve the diametral allowance unless the holder was explicitly edited.
  const width = Object.hasOwn(values, "width") ? values.width : round(diameter + p.width - p.diameter);
  if (!Number.isFinite(width) || width < diameter || width > 200) throw Error("ホルダー外径はボール径以上・200mm以下にしてください");
  return {diameter, width, height: width};
}
function upgradeRevision(data,base,cat,compatible) {
  if(data?.revision!==base.revision && !compatible.includes(data?.revision))throw Error("試作案の元設計が一致しません");
  // Validate using the current catalog before accepting the migration.
  const next={...data,revision:base.revision};
  if(data.revision!==base.revision&&Array.isArray(next.parts))for(const p of next.parts){
    if(p?.kind==="palm"&&p.cap===null){const [width,height]=cat.keycaps["1.5U"];Object.assign(p,{width,height,cap:"1.5U",radius:0,direction:0})}
  }
  return shapeCheck(next,base,cat);
}
const api={upgradeRevision,ballDimensions,repairLegacyThumbPairs,clone,round,angle,keys,corners,overlap,conflicts,bounds,counterpart,sync,move,rotate,stretch,distribute,newId,unpair,remove,add,link,shapeCheck};
if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.DesignerModel=api;
})(typeof globalThis!=="undefined"?globalThis:this);
