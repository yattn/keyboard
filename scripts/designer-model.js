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
      cap:p.cap});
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
function shapeCheck(data,base,cat,axis){
  const exact=(obj,fields)=>obj&&Object.keys(obj).sort().join(",")===fields.split(" ").sort().join(",");
  const validId=x=>typeof x==="string"&&/^[A-Za-z0-9_-]{1,64}$/.test(x);
  const num=(x,l,h)=>typeof x==="number"&&Number.isFinite(x)&&x>=l&&x<=h;
  if(!exact(data,"version revision name parts guides view")||data.version!==2||data.revision!==base.revision||typeof data.name!=="string"||!data.name.length||data.name.length>100||
    !Array.isArray(data.parts)||data.parts.length!==base.parts.length||!Array.isArray(data.guides)||data.guides.length>100)throw Error("試作案の形式または元設計が一致しません");
  const ids=new Set(),standard=new Map(base.parts.map(p=>[p.id,p]));
  for(const p of data.parts){
    if(!exact(p,"id side kind x y width height angle pair row column group cap diameter")||!validId(p.id)||ids.has(p.id)||!["left","right"].includes(p.side)||!["key","thumb","ball","palm"].includes(p.kind)||
      !num(p.x,-1000,1000)||!num(p.y,-1000,1000)||!num(p.width,1,200)||!num(p.height,1,200)||!num(p.angle,-360,360)||
      ![p.row,p.column].every(v=>v===null||Number.isInteger(v)&&num(v,0,99))||typeof p.group!=="string"||p.group.length>64)throw Error("不正な部品");
    ids.add(p.id);
    const original=standard.get(p.id);
    if(!original||["side","kind","pair","row","column"].some(k=>p[k]!==original[k]))throw Error("43キーの固定配列に反しています");
    if(p.kind==="palm"&&p.cap!=="1.5U")throw Error("PALMは既製1.5Uキーキャップを使用");
    if(keys(p)){const dims=typeof p.cap==="string"&&cat.keycaps[p.cap];if(!Array.isArray(dims)||dims[0]!==p.width||dims[1]!==p.height)throw Error("キーサイズはカタログから選択")}
    else if(p.cap!==null)throw Error("不正なキーサイズ");
    if(p.kind==="ball"){
      if(p.diameter!==40||p.diameter!==original.diameter||p.width!==p.height||p.width<p.diameter||p.angle!==0)throw Error("不正なボール径またはホルダー");
    }else if(p.diameter!==null)throw Error("不正なボール径");
  }
  for(const [side,thumbs,balls] of [["left",3,0],["right",2,1]]){
    const members=data.parts.filter(p=>p.side===side),grid=members.filter(p=>p.kind==="key");
    if(grid.length!==18||new Set(grid.map(p=>p.row+":"+p.column)).size!==18||grid.some(p=>![1,2,3].includes(p.row)||![0,1,2,3,4,5].includes(p.column))||
      [["thumb",thumbs],["palm",1],["ball",balls]].some(([kind,count])=>members.filter(p=>p.kind===kind).length!==count))throw Error("固定3×6配列に反しています");
  }
  const pairs=data.parts.filter(p=>p.pair!==null);
  if(pairs.some(p=>typeof p.pair!=="string"||!p.pair)||new Set(pairs.map(p=>p.pair)).size!==21||
    pairs.some(p=>pairs.filter(q=>q.pair===p.pair&&q.side===p.side).length!==1)||pairs.length!==42)throw Error("固定鏡映ペアに反しています");
  for(const p of data.parts.filter(p=>p.side==="left"&&p.pair)){
    const q=counterpart(data.parts,p);
    if(!q||Math.abs(p.x+q.x-axis)>.0001||Math.abs(p.y-q.y)>.0001||Math.abs(angle(p.angle+q.angle))>.0001||
      p.cap!==q.cap||p.width!==q.width||p.height!==q.height)throw Error("左右鏡映に反しています");
  }
  const ball=data.parts.find(p=>p.kind==="ball");
  if(data.parts.some(p=>p.side==="right"&&p.kind==="thumb"&&p.x>=ball.x))throw Error("右親指はキー・キー・球の順に配置してください");
  for(const g of data.guides)if(!exact(g,"side kind name x y radius")||!["left","right"].includes(g.side)||!["home","reach"].includes(g.kind)||typeof g.name!=="string"||g.name.length>80||!num(g.x,-1000,1000)||!num(g.y,-1000,1000)||!num(g.radius,0,200))throw Error("不正なガイド");
  const v=data.view;if(!exact(v,"px_per_mm zoom")||!num(v.px_per_mm,.5,30)||!num(v.zoom,.1,5))throw Error("不正な表示設定");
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
function upgradeRevision(data,base,cat,compatible,axis) {
  if(data?.revision!==base.revision && !compatible.includes(data?.revision))throw Error("試作案の元設計が一致しません");
  // Validate using the current catalog before accepting the migration.
  const next=clone(data);next.revision=base.revision;
  if(next.view&&typeof next.view==="object"&&!Array.isArray(next.view))delete next.view.gap;
  if(Array.isArray(next.parts))for(const p of next.parts){
    if(!p||typeof p!=="object"||Array.isArray(p))continue;
    delete p.radius;delete p.direction;
    if(data.revision!==base.revision&&p.kind==="palm"&&p.cap===null){const [width,height]=cat.keycaps["1.5U"];Object.assign(p,{width,height,cap:"1.5U"})}
  }
  if(Array.isArray(next.parts))repairLegacyThumbPairs(next.parts);
  return shapeCheck(next,base,cat,axis);
}
const api={upgradeRevision,repairLegacyThumbPairs,clone,round,angle,keys,corners,overlap,conflicts,bounds,counterpart,sync,move,rotate,stretch,distribute,shapeCheck};
if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.DesignerModel=api;
})(typeof globalThis!=="undefined"?globalThis:this);
