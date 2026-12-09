/* Millimetres. Layout X points right, layout Y points toward the user. */
(function (root) {
"use strict";

const designer = typeof module === "undefined" ? root.DesignerModel : require("./designer-model.js");
const spec = {
  height: [12, 50, 28, "ケース高さ"],
  side: [1, 20, 4, "左右の余白"],
  front: [1, 25, 4, "手前の余白"],
  back: [1, 25, 4, "奥の余白"],
  key: [6, 20, 12, "キートップ高さ"],
  exposure: [4, 55, 16, "ボール露出"],
  gap: [5, 200, 35, "左右ケースの間隔"],
};
const defaults = Object.fromEntries(Object.entries(spec).map(([key, [, , value]]) => [key, value]));
const clamp = (n, min, max) => Math.min(max, Math.max(min, n));
const radians = degrees => degrees * Math.PI / 180;

function dimensions(input) {
  const out = {};
  for (const [key, [min, max, value, label]] of Object.entries(spec)) {
    const n = input?.[key] ?? value;
    if (!Number.isFinite(n) || n < min || n > max) throw Error(label + "が範囲外です");
    out[key] = n;
  }
  return out;
}

function setDepth(dims, total) {
  const [min, max] = spec.front;
  const front = clamp((total + dims.front - dims.back) / 2,
    Math.max(min, total - max), Math.min(max, total - min));
  return { ...dims, front, back: total - front };
}

function circle(x, y, radius, steps = 64) {
  return Array.from({ length: steps }, (_, i) => {
    const angle = 2 * Math.PI * i / steps;
    return [x + radius * Math.cos(angle), y + radius * Math.sin(angle)];
  });
}

function roundedRect(x0, y0, x1, y1, radius, segments = 5) {
  radius = Math.min(radius, (x1 - x0) / 2, (y1 - y0) / 2);
  const centers = [[x1 - radius, y1 - radius], [x0 + radius, y1 - radius],
    [x0 + radius, y0 + radius], [x1 - radius, y0 + radius]];
  return centers.flatMap(([x, y], quadrant) => Array.from({ length: segments + 1 }, (_, i) => {
    const angle = (quadrant + i / segments) * Math.PI / 2;
    return [x + radius * Math.cos(angle), y + radius * Math.sin(angle)];
  }));
}

function hull(points) {
  const ordered = points.slice().sort(([x, y], [u, v]) => x - u || y - v);
  const cross = ([ax, ay], [bx, by], [cx, cy]) => (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
  const chain = sequence => {
    const result = [];
    for (const point of sequence) {
      while (result.length > 1 && cross(result.at(-2), result.at(-1), point) <= 1e-8) result.pop();
      result.push(point);
    }
    return result.slice(0, -1);
  };
  return chain(ordered).concat(chain(ordered.reverse()));
}

function footprints(parts) {
  return parts.flatMap(part => part.kind === "ball"
    ? circle(part.x, part.y, part.width / 2) : designer.corners(part));
}

function envelope(points, d) {
  const base = hull(points);
  // Minkowski sum with a rounded margin keeps the specified X/Y extents.
  const margin = d.side===d.front&&d.side===d.back?circle(0,0,d.side,20):roundedRect(-d.side, -d.back, d.side, d.front, 4);
  return hull(base.flatMap(([x, y]) => margin.map(([u, v]) => [x + u, y + v])));
}

function bounds(outline) {
  const xs = outline.map(([x]) => x);
  const ys = outline.map(([, y]) => y);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  return { outline, x0, x1, y0, y1, width: x1 - x0, depth: y1 - y0 };
}

function electronicsPlacement(raw) {
  const exact = (value, keys) => value && typeof value === "object" &&
    !Array.isArray(value) && Object.keys(value).length === keys.length &&
    keys.every(key => Object.hasOwn(value, key));
  if (!exact(raw, ["battery", "controller"])) throw Error("電子部品配置の形式が違います");
  const result = {};
  for (const kind of ["battery", "controller"]) {
    const fields = {x: [-1000, 1000], y: [-1000, 1000], angle: [-360, 360]};
    if (kind === "controller") fields.header_gap = [.5, 8];
    if (!exact(raw[kind], Object.keys(fields))) throw Error("電子部品の項目が違います: " + kind);
    result[kind] = {};
    for (const [key, [lo, hi]] of Object.entries(fields)) {
      const n = raw[kind][key];
      if (!Number.isFinite(n) || n < lo || n > hi) throw Error("電子部品の数値範囲: " + kind + "." + key);
      result[kind][key] = n;
    }
  }
  return result;
}

// Layout-space rectangles with vertical bounds from the same nominal dimensions
// as CAD. USB-side endpoint and battery center are the editable origins.
function electronicsBoxes(placement, spec, floor, height, axis, side) {
  const e = electronicsPlacement(placement);
  const out = [];
  const pose = kind => {
    const p = e[kind];
    return side === "right" ? p : {...p, x: axis-p.x, angle: -p.angle};
  };
  const add = (kind, name, x, y, width, depth, z0, z1) => {
    const p = pose(kind), t = radians(p.angle);
    out.push({kind, name, side, angle: p.angle,
      x: p.x+x*Math.cos(t)-y*Math.sin(t), y:p.y+x*Math.sin(t)+y*Math.cos(t),
      width, height:depth, z0, z1});
  };
  const [bw, bl, bh] = spec.battery_holder_mm;
  add("battery","battery",0,0,bw,bl,floor,floor+bh);
  const [hw, hl] = spec.battery_opening_mm;
  add("battery","hatch",0,0,hw,hl,0,floor);
  const [w, l, thick] = spec.bmp_board_mm;
  const pcbBottom = height-spec.pcb_top_below_plate_mm-spec.pcb_thickness_mm;
  const top = pcbBottom-e.controller.header_gap, low = top-thick;
  add("controller","board",0,l/2,w,l,low,top);
  add("controller","above",0,l/2,w,l,top,top+spec.bmp_top_protrusion_mm);
  add("controller","components",0,(l+6.3)/2,w,l-6.3,low-spec.bmp_bottom_protrusion_mm,low);
  const [uw, ul, uh] = spec.usb_receptacle_mm;
  add("controller","receptacle",0,3.07,uw,ul,low-uh,low);
  for (const x of [-7.62,7.62]) add("controller","header",x,16.52,2,31.75,top,pcbBottom);
  const [aw, al, ah] = spec.usb_access_mm;
  const z = low-uh/2;
  add("controller","usb",0,-al/2,aw,al,z-ah/2,z+ah/2);
  return out;
}

// Required footprint guides, not the boolean-union CAD result.
function expansionGuides(placement, spec, axis, side, wall) {
  const e=electronicsPlacement(placement);
  const guides=[];
  const add=(kind, width, y0, y1, margin)=>{
    const p=e[kind], angle=side==="left"?-p.angle:p.angle;
    const x=side==="left"?axis-p.x:p.x, y=p.y;
    const t=radians(angle), offset=(y0+y1)/2;
    guides.push({kind,side,angle,x:x-offset*Math.sin(t),y:y+offset*Math.cos(t),
      width:width+2*margin,height:y1-y0+2*margin});
  };
  const [bw,bl]=spec.battery_bay_mm;
  add("battery",bw,-bl/2,bl/2,wall);
  const [w,l]=spec.bmp_board_mm;
  add("controller",w,-.08,l,wall+.5);
  return guides;
}

function moveElectronics(placement, kind, side, dx, dy) {
  const result=electronicsPlacement(placement), p=result[kind];
  p.x=designer.round(clamp(p.x+(side==="left"?-dx:dx),-1000,1000));
  p.y=designer.round(clamp(p.y+dy,-1000,1000));
  return result;
}

function electronicsWarnings(boxes, spec, floor, height, plateThickness=1.5) {
  const solid=boxes.filter(p=>p.name!=="hatch"&&p.name!=="usb");
  const pcb=height-spec.pcb_top_below_plate_mm-spec.pcb_thickness_mm;
  const warnings=[];
  if (solid.some(p=>p.z0<floor-1e-7||p.z1>(p.kind==="battery"?height-plateThickness:pcb)+1e-7))
    warnings.push("底面・天板またはPCBの高さ範囲を超えています");
  if (boxes.some(p=>p.name==="usb"&&p.z0<=floor))
    warnings.push("USB挿入範囲が床面に達しています");
  const battery=solid.find(p=>p.name==="battery");
  if (solid.some(p=>p.kind==="controller"&&Math.min(p.z1,battery.z1)-Math.max(p.z0,battery.z0)>1e-7&&designer.overlap(p,battery)))
    warnings.push("電池とマイコンの寸法包絡が干渉しています");
  return warnings;
}

function cadOutlines(boot, candidate, dims, electronics=boot.default_electronics) {
  if (boot.default_electronics && JSON.stringify(electronicsPlacement(electronics)) !==
      JSON.stringify(electronicsPlacement(boot.default_electronics))) return null;
  if (!boot.cad_outlines || ["height", "side", "front", "back", "exposure"]
    .some(key => dims[key] !== boot.default_dimensions[key])) return null;
  if (candidate.parts.length !== boot.initial.parts.length) return null;
  const byId = new Map(boot.initial.parts.map(part => [part.id, part]));
  const fields = ["side", "kind", "x", "y", "width", "height", "angle", "diameter"];
  const matches = candidate.parts.every(part => {
    const original = byId.get(part.id);
    return original && fields.every(key => part[key] === original[key]);
  });
  return matches ? boot.cad_outlines : null;
}

// A registered outline may also serve as a reference during electronics edits.
// It is not the current generated CAD unless cadOutlines matches all placement.
const area = poly=>poly.reduce((a,p,i)=>{const q=poly[(i+1)%poly.length];return a+p[0]*q[1]-p[1]*q[0]},0)/2;
const ccw = poly=>area(poly)<0?poly.slice().reverse():poly;
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]];
const cross=(a,b)=>a[0]*b[1]-a[1]*b[0];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
const same=(a,b)=>Math.hypot(...sub(a,b))<1e-6;
function inside(point,poly) {
  let hit=false;
  for(let i=0,j=poly.length-1;i<poly.length;j=i++){
    const a=poly[j],b=poly[i],v=sub(b,a),w=sub(point,a);
    if(dot(v,v)>1e-14&&Math.abs(cross(v,w))<1e-7&&dot(w,sub(point,b))<=1e-7)return true;
    if((a[1]>point[1])!==(b[1]>point[1])&&point[0]<(b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit;
  }
  return hit;
}
// Union connected polygons; reject disconnected or ambiguous results rather
// than showing an invented contour. Exact solids remain the CAD authority.
function union(a,b){
  a=ccw(a);b=ccw(b);
  const edges=[];
  function add(poly,other){
    for(let i=0;i<poly.length;i++){
      const p=poly[i],q=poly[(i+1)%poly.length],v=sub(q,p),n=dot(v,v);
      if(n<1e-14)continue;
      const ts=[0,1];
      for(let j=0;j<other.length;j++){
        const x=other[j],y=other[(j+1)%other.length],w=sub(y,x),d=sub(x,p),den=cross(v,w);
        if(Math.abs(den)>1e-10){
          const t=cross(d,w)/den,u=cross(d,v)/den;
          if(t>0&&t<1&&u>=-1e-8&&u<=1+1e-8)ts.push(t);
        }else if(Math.abs(cross(d,v))<1e-7){
          for(const z of [x,y]){const t=dot(sub(z,p),v)/n;if(t>0&&t<1)ts.push(t)}
        }
      }
      ts.sort((u,v)=>u-v);
      const at=t=>[p[0]+v[0]*t,p[1]+v[1]*t];
      for(let k=1;k<ts.length;k++){
        const x=at(ts[k-1]),y=at(ts[k]);if(same(x,y))continue;
        const mid=at((ts[k-1]+ts[k])/2),len=Math.sqrt(n);
        // A small point just outside the CCW edge distinguishes shared boundaries.
        const out=[mid[0]+v[1]*1e-5/len,mid[1]-v[0]*1e-5/len];
        if(!inside(out,other)&&!edges.some(([u,v])=>same(u,x)&&same(v,y)))edges.push([x,y]);
      }
    }
  }
  add(a,b);add(b,a);
  if(!edges.length)return null;
  const first=edges.shift(),out=[first[0]],start=first[0];let end=first[1];
  while(!same(end,start)){
    out.push(end);const i=edges.findIndex(([p])=>same(p,end));if(i<0)return null;
    end=edges.splice(i,1)[0][1];
  }
  return edges.length||out.length<3?null:out;
}
// The cavity's rear supporting lines define the silhouette. Round the
// outside with the same wall offset as CAD; retain the protected front.
function clipPlane(poly,n,h){
  return poly.flatMap((p,i)=>{
    const q=poly[(i+1)%poly.length],a=dot(p,n)-h,b=dot(q,n)-h;
    return [...(a<=1e-8?[p]:[]),...((a< -1e-8&&b>1e-8||a>1e-8&&b< -1e-8)?
      [[p[0]+(q[0]-p[0])*a/(a-b),p[1]+(q[1]-p[1])*a/(a-b)]]:[])];
  });
}
function rearProfile(poly,limit,join){
  const pts=clipPlane(poly,[0,1],limit),b=bounds(pts);
  const seam=pts.filter(p=>Math.abs(p[1]-limit)<1e-6);
  const leftPts=clipPlane(poly,[0,1],join);
  const leftSeam=leftPts.filter(p=>Math.abs(p[1]-join)<1e-6);
  if(seam.length<2||leftSeam.length<2)return null;
  const lo=Math.min(...leftSeam.map(p=>p[0])),hi=Math.max(...seam.map(p=>p[0]));
  const l=Math.max(...leftPts.filter(p=>p[1]<join-1e-8).map(p=>(lo-p[0])/(join-p[1])));
  const r=Math.max(...pts.filter(p=>p[1]<limit-1e-8).map(p=>(p[0]-hi)/(limit-p[1])));
  const x1=Math.max(b.x1,hi+r*(limit-b.y0));
  let profile=[[b.x0,b.y0],[x1,b.y0],[x1,limit],[b.x0,limit]];
  profile=clipPlane(profile,[-1,l],-lo+l*join);
  for(const n of [[1,r],[1,-1]])
    profile=clipPlane(profile,n,Math.max(...pts.map(p=>dot(p,n))));
  return hull(profile);
}
function simplifyStraight(poly){
  return poly.filter((p,i)=>{
    const u=sub(p,poly[(i+poly.length-1)%poly.length]),v=sub(poly[(i+1)%poly.length],p);
    return Math.abs(cross(u,v))>1e-8||dot(u,v)<0;
  });
}
// Fill outside re-entrant corners without changing the cavity or front.
function softenConcave(poly,limit,distance){
  poly=ccw(simplifyStraight(poly));
  return poly.flatMap((p,i)=>{
    const prev=poly[(i+poly.length-1)%poly.length],next=poly[(i+1)%poly.length];
    const u=sub(prev,p),v=sub(next,p),a=Math.hypot(...u),b=Math.hypot(...v);
    if(p[1]>=limit-1e-7||cross(u,v)<=1e-7||a<1e-7||b<1e-7)return [p];
    const d=Math.min(distance,a/3,b/3,
      ...[u,v].map((w,k)=>w[1]>0?(limit-p[1])*[a,b][k]/w[1]:Infinity));
    if(d<.05)return [p];
    const x=p.map((n,k)=>n+u[k]*d/a),y=p.map((n,k)=>n+v[k]*d/b);
    return Array.from({length:6},(_,j)=>{const t=j/5;return p.map((n,k)=>(1-t)**2*x[k]+2*t*(1-t)*n+t*t*y[k])});
  });
}
function previewModel(boot,candidate,dims,electronics){
  const exact=cadOutlines(boot,candidate,dims,electronics),orbit=boot.orbit,bay=boot.case_bay,e=boot.electronics_spec;
  const warnings=[];
  const raw=layout(candidate.parts,dims,boot.mirror_axis);
  const c4=raw.ball?.diameter===40&&raw.halves.length===2;
  if(orbit){
    if(!c4)warnings.push("C4 CADには左右のキーと40mm球が必要");
    if(dims.height!==orbit.sensor_case_height_mm||dims.exposure!==orbit.ball_diameter_mm+orbit.ball_bottom_clearance_mm-orbit.sensor_case_height_mm)warnings.push("C4 CADはケース20mm・球露出25mm固定");
    if(dims.front!==dims.side||dims.back!==dims.side||dims.side<=2.5)warnings.push("C4 CADは同じ余白（2.5mm超）が必要");
    if(dims.key<7)warnings.push("キーキャップ包絡がプレートに干渉");
    if(raw.halves.some(h=>h.members.filter(designer.keys).length>24))warnings.push("片側4×6マトリクスの容量を超過");
  }
  let outlines=exact,innerOutlines;
  if(c4&&bay&&e&&electronics){
    const axis=boot.mirror_axis;
    const points=footprints(candidate.parts.filter(p=>p.side==="right")).concat(footprints(candidate.parts.filter(p=>p.side==="left")).map(([x,y])=>[axis-x,y]),boot.front_clearance||[]);
    const base=envelope(points,dims);
    if(boot.standard_shape){
      const std=boot.standard_shape,sp=std.candidate.parts;
      const ref=envelope(footprints(sp.filter(p=>p.side==="right")).concat(footprints(sp.filter(p=>p.side==="left")).map(([x,y])=>[axis-x,y]),boot.front_clearance||[]),std.dimensions);
      const front=poly=>poly.flatMap((p,i)=>{const q=poly[(i+1)%poly.length],y=bay.protected_front_y_mm;return [...(p[1]>=y?[p]:[]),...((p[1]>=y)!==(q[1]>=y)?[[p[0]+(q[0]-p[0])*(y-p[1])/(q[1]-p[1]),y]]:[])]});
      const a=front(base),b=front(ref);
      if(!a.length||!b.length||a.some(p=>!inside(p,b))||b.some(p=>!inside(p,a)))warnings.push("C4の保護された手前輪郭が変更されています");
    }
    let right=base;
    const limit=bay.protected_front_y_mm;
    // Use inner and PCB footprint containment to match the CAD growth trigger.
    const inset=n=>envelope(points,{side:dims.side-n,front:dims.front-n,back:dims.back-n});
    let inner=dims.side>2.5&&dims.front>2.5&&dims.back>2.5?inset(2):null;
    let pcb=inner?inset(2.5):null;
    if(dims.side>2.5&&dims.front>2.5&&dims.back>2.5&&inner&&pcb){
      // Match case_plan: rotate the required footprints first, then add the
      // wall to their common axis-aligned bounds, not in local part axes.
      const bb=bounds(expansionGuides(electronics,e,axis,"right",0).flatMap(designer.corners));
      const rect=n=>[[bb.x0+n-2,bb.y0+n-2],[bb.x1-n+2,bb.y0+n-2],[bb.x1-n+2,bb.y1-n+2],[bb.x0+n-2,bb.y1-n+2]];
      const pts=rect(0), next=union(right,pts), nextInner=union(inner,rect(2)), nextPCB=union(pcb,rect(2.5));
      const size=next?bounds(next):null, volume=boot.build_volume||[180,180,180];
      if(!next||!nextInner||!nextPCB||size.width>volume[0]+1e-6||size.depth>volume[1]+1e-6||
        pts.some(p=>p[1]>=limit&&!inside(p,right))){
        warnings.push("電池・マイコンの収容領域が許容外");
      }else{
        const profile=rearProfile(nextInner,limit-2,Math.min(limit-2,Math.max(limit-4,bb.y1+.1)));
        const rounded=profile&&hull(profile.flatMap(([x,y])=>circle(x,y,2,20)));
        const designed=rounded&&union(base,rounded), cavity=profile&&union(nextInner,profile);
        if(!designed||!cavity||bounds(designed).width>volume[0]+1e-6||bounds(designed).depth>volume[1]+1e-6)
          warnings.push("筐体の外形を生成できません");
        else {right=softenConcave(designed,limit,2);inner=cavity;pcb=nextPCB;}
      }
    }
    // Match the nominal MX body check for the AA notch, including old saved AAA poses.
    const [bw,bl]=e.battery_holder_mm;
    for(const side of ["left","right"]){
      const p=electronics.battery,angle=side==="left"?-p.angle:p.angle,t=radians(angle);
      const offset=Math.sin(radians(p.angle))>=0?1.5:-1.5;
      const notch={x:(side==="left"?axis-p.x:p.x)-offset*Math.sin(t),
        y:p.y+offset*Math.cos(t),angle,width:bw+.3,height:bl+3.3};
      if(candidate.parts.some(k=>k.side===side&&designer.keys(k)&&designer.overlap(notch,{...k,width:15.6,height:15.6}))){
        warnings.push("電池用PCB切り欠きがMXスイッチと干渉");break;
      }
    }
    if(!inner||!pcb)warnings.push("内周・PCBの収容領域を計算できません");
    if(inner)innerOutlines={right:inner,left:inner.slice().reverse().map(([x,y])=>[axis-x,y])};
    if(!exact)outlines={right,left:right.slice().reverse().map(([x,y])=>[axis-x,y])};
  }
  const model=layout(candidate.parts,dims,boot.mirror_axis,outlines);
  for(const h of model.halves)h.innerOutline=innerOutlines?.[h.side];
  model.warnings=warnings;model.electronicsFloor=boot.electronics_floor??1.2;
  model.plateThickness=boot.plate_thickness??1.5;
  return model;
}

function layout(parts, raw, mirrorAxis, outlines = null) {
  const d = dimensions(raw);
  const halves = [];
  const left = parts.filter(part => part.side === "left");
  const right = parts.filter(part => part.side === "right");
  let leftOutline, rightOutline;
  if (outlines) {
    ({ left: leftOutline, right: rightOutline } = outlines);
  } else if (left.length && right.length) {
    if (!Number.isFinite(mirrorAxis)) throw Error("mirror axis is required");
    // Use the same reflection as the 2D designer. Include both halves so
    // asymmetric keys or a larger holder can never be clipped by the case.
    const reflect = points => points.map(([x, y]) => [mirrorAxis - x, y]);
    leftOutline = envelope([...footprints(left), ...reflect(footprints(right))], d);
    rightOutline = reflect(leftOutline).reverse(); // keep counterclockwise winding
  } else {
    if (left.length) leftOutline = envelope(footprints(left), d);
    if (right.length) rightOutline = envelope(footprints(right), d);
  }
  let x = 0;
  for (const [side, members, outline] of [["left", left, leftOutline], ["right", right, rightOutline]]) {
    if (!members.length) continue;
    const outer = bounds(outline);
    halves.push({ side, members, ...outer, dx: x - outer.x0 });
    x += outer.width + d.gap;
  }
  const ball = parts.find(part => part.kind === "ball");
  const exposure = ball ? Math.min(d.exposure, ball.diameter) : 0;
  return {
    d, halves, ball, exposure,
    ballBottom: ball ? d.height + exposure - ball.diameter : null,
    ballAboveKeys: ball ? exposure - d.key : null,
  };
}

function ballOpening(model, lower, upper) {
  const { ball, d, exposure } = model;
  const radius = ball.diameter / 2;
  const center = d.height + exposure - radius;
  const offset = clamp(center, lower, upper) - center;
  const opening = Math.sqrt(Math.max(0, radius ** 2 - offset ** 2)) + .45;
  return Math.min(ball.width / 2, opening);
}

const api = { spec, defaults,
  clamp, radians, dimensions, setDepth, circle, roundedRect, electronicsPlacement, electronicsBoxes, expansionGuides, moveElectronics, electronicsWarnings, cadOutlines, previewModel, layout, ballOpening };
if (typeof module === "undefined") root.ShapeModel = api;
else module.exports = api;
})(globalThis);
