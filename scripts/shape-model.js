/* Millimetres; x right, y toward user, z up. Preview geometry only. */
(function(root){
"use strict";
const spec={
 height:[12,50,28,"ケース高さ"],
 side:[1,20,4,"左右余白"],
 front:[1,25,4,"手前余白"],
 back:[1,25,4,"奥側余白"],
 key:[6,20,12,"キートップ高さ"],
 palm:[0,15,4,"PALM高さ"],
 exposure:[4,55,16,"ボール露出高さ"],
 gap:[5,200,35,"ケース間隔"]
};
const defaults=Object.fromEntries(Object.entries(spec).map(([k,v])=>[k,v[2]]));
const rad=a=>a*Math.PI/180;
function dimensions(input){
 const out={};
 for(const [k,[lo,hi,d]] of Object.entries(spec)){
  const n=input?.[k]??d;
  if(typeof n!=="number"||!Number.isFinite(n)||n<lo||n>hi)throw Error("範囲外: "+k);
  out[k]=n;
 }
 return out;
}
function footprint(p){
 if(p.kind==="ball")return [p.x-p.width/2,p.y-p.height/2,p.x+p.width/2,p.y+p.height/2];
 const a=rad(p.angle),w=(Math.abs(Math.cos(a))*p.width+Math.abs(Math.sin(a))*p.height)/2,
 h=(Math.abs(Math.sin(a))*p.width+Math.abs(Math.cos(a))*p.height)/2;
 return [p.x-w,p.y-h,p.x+w,p.y+h];
}
function layout(parts,raw){
 const d=dimensions(raw);
 const halves=["left","right"].map(side=>{
  const members=parts.filter(p=>p.side===side);
  if(!members.length)throw Error("左右両方の部品が必要");
  const b=members.map(footprint);
  return {side,members,x0:Math.min(...b.map(v=>v[0]))-d.side,
   x1:Math.max(...b.map(v=>v[2]))+d.side,
   y0:Math.min(...b.map(v=>v[1]))-d.back,y1:Math.max(...b.map(v=>v[3]))+d.front};
 });
 // Preserve local XY positions and align the original y coordinate systems.
 const [l,r]=halves;l.dx=-l.x0;r.dx=l.x1-l.x0+d.gap-r.x0;
 for(const h of halves){h.width=h.x1-h.x0;h.depth=h.y1-h.y0;}
 const ball=parts.find(p=>p.kind==="ball");
 const exposure=ball?Math.min(d.exposure,ball.diameter):0;
 return {d,halves,ball,exposure,ballBottom:ball?d.height+exposure-ball.diameter:null,
  ballAboveKeys:ball?exposure-d.key:null};
}
function mesh(parts,raw,show){
 const m=layout(parts,raw),d=m.d,faces=[];
 const add=(v,c)=>faces.push({v,c});
 function prism(x,y,w,h,z0,z1,a,c,topScale=1){
  if(z1<=z0)return;
  const t=rad(a),rot=(u,v,z)=>[x+u*Math.cos(t)-v*Math.sin(t),y+u*Math.sin(t)+v*Math.cos(t),z];
  const low=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>rot(u*w/2,v*h/2,z0));
  const high=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>rot(u*w/2*topScale,v*h/2*topScale,z1));
  for(let i=0;i<4;i++)add([low[i],low[(i+1)%4],high[(i+1)%4],high[i]],c);
  add(high,c);add(low.slice().reverse(),c);
 }
 function polar(x,y,r,a,z){return [x+r*Math.cos(a),y+r*Math.sin(a),z]}
 function sphereCap(x,y,r,zc,minZ,c){
  const start=Math.asin(Math.max(-1,Math.min(1,(minZ-zc)/r))),n=48,rows=16;
  for(let j=0;j<rows;j++){
   const p=start+(Math.PI/2-start)*j/rows,q=start+(Math.PI/2-start)*(j+1)/rows;
   for(let i=0;i<n;i++){
    const a=2*Math.PI*i/n,b=2*Math.PI*(i+1)/n;
    add([polar(x,y,r*Math.cos(p),a,zc+r*Math.sin(p)),polar(x,y,r*Math.cos(p),b,zc+r*Math.sin(p)),
      polar(x,y,r*Math.cos(q),b,zc+r*Math.sin(q)),polar(x,y,r*Math.cos(q),a,zc+r*Math.sin(q))],c);
   }
  }
 }
 for(const h of m.halves){
  if(show!=="both"&&show!==h.side)continue;
  const x0=h.x0+h.dx,x1=h.x1+h.dx,y0=h.y0,y1=h.y1,deck=d.height;
  const b=h.members.find(p=>p.kind==="ball");
  // Envelope box: top cover cutout is represented by a radial mesh, not CAD.
  const corners=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]];
  for(let i=0;i<4;i++){const p=corners[i],q=corners[(i+1)%4];add([[...p,0],[...q,0],[...q,deck],[...p,deck]],"#30343b")}
  add(corners.slice().reverse().map(p=>[...p,0]),"#22262c");
  if(b){
   const x=b.x+h.dx,y=b.y,r=b.diameter/2,zc=deck+m.exposure-r;
   const opening=Math.min(b.width/2,Math.sqrt(Math.max(0,r*r-(deck-zc)**2))+.5);
   const angles=[...Array.from({length:64},(_,i)=>2*Math.PI*i/64),...corners.map(([u,v])=>(Math.atan2(v-y,u-x)+2*Math.PI)%(2*Math.PI))].sort((a,b)=>a-b);
   const outer=a=>{const u=Math.cos(a),v=Math.sin(a),t=Math.min(u>1e-9?(x1-x)/u:u<-1e-9?(x0-x)/u:Infinity,v>1e-9?(y1-y)/v:v<-1e-9?(y0-y)/v:Infinity);return [x+t*u,y+t*v,deck]};
   for(let i=0;i<angles.length;i++){const a=angles[i],q=angles[(i+1)%angles.length];add([polar(x,y,opening,a,deck),outer(a),outer(q),polar(x,y,opening,q,deck)],"#3d424b")}
   // Visible ball cap only. Sub-deck clearance is reported numerically.
   sphereCap(x,y,r,zc,deck,"#009dff");
  }else add(corners.map(p=>[...p,deck]),"#3d424b");
  for(const p of h.members){
   const x=p.x+h.dx,y=p.y;
   if(p.kind==="key"||p.kind==="thumb"){
    prism(x,y,14,14,deck,deck+Math.max(1,d.key-7),p.angle,"#252a30");
    prism(x,y,p.width,p.height,deck+Math.max(1,d.key-7),deck+d.key,p.angle,p.kind==="thumb"?"#ad50e8":"#777e89",.83);
   }else if(p.kind==="palm"&&d.palm>0)prism(x,y,p.width,p.height,deck,deck+d.palm,p.angle,"#00c963",.97);
  }
 }
 return {faces,model:m};
}
const api={spec,defaults,dimensions,footprint,layout,mesh};
if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.ShapeModel=api;
})(typeof globalThis!=="undefined"?globalThis:this);
