/* Millimetres. Layout X points right, layout Y points toward the user. */
(function (root) {
"use strict";

const designer = typeof module === "undefined" ? root.DesignerModel : require("./designer-model.js");
const embedded = typeof module === "undefined" ? JSON.parse(document.getElementById("design-data").textContent) : null;
const spec = embedded ? embedded.dimension_spec : require("../design/shape-bounds.json");
const clamp = (n, min, max) => Math.min(max, Math.max(min, n));
const radians = degrees => degrees * Math.PI / 180;

function dimensions(input) {
  if(!input||Object.keys(input).length!==Object.keys(spec).length)throw Error("寸法の形式が違います");
  const out = {};
  for (const [key, [min, max, label]] of Object.entries(spec)) {
    const n = input[key];
    const posture=key==="gap"||key.endsWith("_rotation");
    if (!Number.isFinite(n) || (!posture&&(n < min || n > max))) throw Error(label + "が範囲外です");
    out[key] = n;
  }
  return out;
}

function circle(x, y, radius, steps = 64) {
  return Array.from({ length: steps }, (_, i) => {
    const angle = 2 * Math.PI * i / steps;
    return [x + radius * Math.cos(angle), y + radius * Math.sin(angle)];
  });
}

function dpadCross(d) {
  const r=d.cap_diameter_mm/2,w=d.cap_cross_width_mm/2,t=Math.asin(w/r),points=[];
  for(let i=0;i<4;i++){
    const angle=i*Math.PI/2;
    for(let j=0;j<=8;j++){
      const a=angle-t+2*t*j/8;
      points.push([r*Math.cos(a),r*Math.sin(a)]);
    }
    points.push([w*(Math.cos(angle)-Math.sin(angle)),w*(Math.sin(angle)+Math.cos(angle))]);
  }
  return points;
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
  return parts.flatMap(part => designer.circular(part)
    ? circle(part.x, part.y, part.width / 2) : designer.corners(part));
}

function roundOffset(base, radius) {
  // Same 20-sided disk offset as case_outline.py.
  const margin = circle(0,0,radius,20);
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
  const kinds = ["battery", "controller"];
  if (Object.hasOwn(raw ?? {}, "left_controller")) kinds.push("left_controller");
  if (!exact(raw, kinds)) throw Error("電子部品配置の形式が違います");
  const result = {};
  for (const kind of kinds) {
    const fields = {x: [-1000, 1000], y: [-1000, 1000], angle: [-360, 360]};
    if (kind !== "battery") fields.header_gap = [.5, 8];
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

// Only the independent left USB datum uses left-hand coordinates.
function mirrored(kind, side) {
  return side === "left" && kind !== "left_controller";
}

// Layout-space rectangles with vertical bounds from the same nominal dimensions
// as CAD. USB-side endpoint and battery center are the editable origins.
function electronicsBoxes(placement, spec, floor, height, axis, side) {
  const e = electronicsPlacement(placement);
  const out = [];
  const pose = kind => {
    const p = e[kind];
    return mirrored(kind, side) ? {...p, x: axis-p.x, angle: -p.angle} : p;
  };
  const add = (kind, name, x, y, width, depth, z0, z1) => {
    const p = pose(kind), t = radians(p.angle);
    out.push({kind, name, side, angle: p.angle,
      x: p.x+x*Math.cos(t)-y*Math.sin(t), y:p.y+x*Math.sin(t)+y*Math.cos(t),
      width, height:depth, z0, z1});
  };
  const [length,diameter] = spec.battery_cell_mm;
  const [bw,bl] = spec.battery_opening_mm;
  const cellBase=floor+spec.battery_insulation_space_mm;
  add("battery","battery",0,0,length,diameter,cellBase,cellBase+diameter);
  add("battery","hatch",0,0,bw,bl,0,floor);
  const [w, l, thick] = spec.bmp_board_mm;
  const pcbBottom = height-spec.pcb_top_below_plate_mm-spec.pcb_thickness_mm;
  const controller = side === "left" && e.left_controller ? "left_controller" : "controller";
  const top = pcbBottom-e[controller].header_gap, low = top-thick;
  add(controller,"board",0,l/2,w,l,low,top);
  add(controller,"above",0,l/2,w,l,top,top+spec.bmp_top_protrusion_mm);
  const [uw, ul, uh] = spec.usb_receptacle_mm;
  add(controller,"components",0,(l+ul)/2,w,l-ul,low-spec.bmp_bottom_protrusion_mm,low);
  add(controller,"receptacle",0,ul/2-spec.usb_receptacle_overhang_mm,uw,ul,low-uh,low);
  const [hx,hy,hw,hl]=spec.bmp_header_row_mm;
  for (const x of [-hx,hx]) add(controller,"header",x,hy,hw,hl,top,pcbBottom);
  const [aw, al, ah] = spec.usb_access_mm;
  const z = low-uh/2;
  add(controller,"usb",0,-al/2,aw,al,z-ah/2,z+ah/2);
  return out;
}

// Reserve each oriented component independently, as in CAD.
function storageRegions(placement, spec, batteryMargin, axis, inset=0) {
  const e=electronicsPlacement(placement);
  const footprint=(p,width,y0,y1,margin=0)=>{
    const t=radians(p.angle), offset=(y0+y1)/2;
    return designer.corners({...p,x:p.x-offset*Math.sin(t),y:p.y+offset*Math.cos(t),
      width:width+2*margin-2*inset,height:y1-y0+2*margin-2*inset});
  };
  const [bw,bl]=spec.battery_hatch_mm,[w,l]=spec.bmp_board_mm;
  const board=p=>hull(footprint(p,w,-spec.usb_receptacle_overhang_mm,l,.5));
  const regions=[hull(footprint(e.battery,bw,-bl/2,bl/2,batteryMargin)),board(e.controller)];
  if(e.left_controller)regions.push(board(e.left_controller).map(([x,y])=>[axis-x,y]));
  return regions;
}

function moveElectronics(placement, kind, side, dx, dy) {
  const result=electronicsPlacement(placement), p=result[kind];
  p.x=designer.round(clamp(p.x+(mirrored(kind,side)?-dx:dx),-1000,1000));
  p.y=designer.round(clamp(p.y+dy,-1000,1000));
  return result;
}

function turnElectronics(placement, kind, side, start, end) {
  const next=electronicsPlacement(placement), angle=([x,y])=>Math.atan2(y,x);
  next[kind].angle=designer.angle(next[kind].angle+(mirrored(kind,side)?-1:1)*(angle(end)-angle(start))*180/Math.PI);
  return next;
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
  if (solid.some(p=>p.kind!=="battery"&&Math.min(p.z1,battery.z1)-Math.max(p.z0,battery.z0)>1e-7&&designer.overlap(p,battery)))
    warnings.push("電池とマイコンの寸法包絡が干渉しています");
  return warnings;
}

function manualOutlines(raw={}) {
  if(!raw||typeof raw!=="object"||Array.isArray(raw)||Object.keys(raw).some(k=>!["case","pcb"].includes(k)))throw Error("外形の形式が違います");
  const out={};
  for(const key of ["case","pcb"]){
    if(!Object.hasOwn(raw,key))continue;
    const poly=raw[key];
    if(!Array.isArray(poly)||poly.length<3||poly.length>256||poly.some(p=>!Array.isArray(p)||p.length!==2||p.some(v=>!Number.isFinite(v)||Math.abs(v)>1000)))throw Error("外形頂点は3〜256個のXY座標");
    for(let i=0;i<poly.length;i++){
      const j=(i+1)%poly.length,a=poly[i],b=poly[j];
      if(poly.some((q,k)=>k!==i&&k!==j&&(b[0]-a[0])*(q[1]-a[1])-(b[1]-a[1])*(q[0]-a[0])<=1e-8))throw Error("外形は反時計回りの凸多角形（重複・直線上の中間点なし）");
    }
    out[key]=poly.map(p=>p.slice());
  }
  return out;
}
function cadOutlines(boot, candidate, dims, electronics=boot.default_electronics, manual=boot.default_outlines??{}) {
  if(JSON.stringify(manualOutlines(manual))!==JSON.stringify(manualOutlines(boot.default_outlines??{})))return null;
  if (boot.default_electronics && JSON.stringify(electronicsPlacement(electronics)) !==
      JSON.stringify(electronicsPlacement(boot.default_electronics))) return null;
  if (!boot.cad_outlines || ["height", "wall", "margin", "key", "exposure"]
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
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]];
const cross=(a,b)=>a[0]*b[1]-a[1]*b[0];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
function inside(point,poly) {
  let hit=false;
  for(let i=0,j=poly.length-1;i<poly.length;j=i++){
    const a=poly[j],b=poly[i],v=sub(b,a),w=sub(point,a);
    if(dot(v,v)>1e-14&&Math.abs(cross(v,w))<1e-7&&dot(w,sub(point,b))<=1e-7)return true;
    if((a[1]>point[1])!==(b[1]>point[1])&&point[0]<(b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit;
  }
  return hit;
}
// Supporting lines enclose the actual cavity; no fixed front mask.
function clipPlane(poly,n,h){
  return poly.flatMap((p,i)=>{
    const q=poly[(i+1)%poly.length],a=dot(p,n)-h,b=dot(q,n)-h;
    return [...(a<=1e-8?[p]:[]),...((a< -1e-8&&b>1e-8||a>1e-8&&b< -1e-8)?
      [[p[0]+(q[0]-p[0])*a/(a-b),p[1]+(q[1]-p[1])*a/(a-b)]]:[])];
  });
}
// Positive-area overlap between two convex polygons (USB posture warning).
function bayConnected(poly,region){
  for(let i=0;i<region.length;i++){
    const a=region[i],b=region[(i+1)%region.length],v=sub(b,a),n=[v[1],-v[0]];
    poly=clipPlane(poly,n,dot(a,n));
  }
  return Math.abs(area(poly))>1e-6;
}
function postureWarnings(model,boxes){
  for(const half of model.halves){
    const other=model.halves.find(h=>h.side!==half.side);
    if(!other)continue;
    const outline=hull(other.outline.map(([x,y])=>worldPoint(other,x,y)));
    const access=boxes.find(p=>p.side===half.side&&p.name==="usb");
    if(access&&access.z1>0&&access.z0<model.d.height&&bayConnected(outline,hull(designer.corners(access).map(([x,y])=>worldPoint(half,x,y)))))
      return ["現在の使用姿勢ではUSB挿入範囲が反対側筐体に重なります"];
  }
  return [];
}
function supportProfile(points){
  const required=hull(points),b=bounds(required);
  const normals=[[-1,0],[1,0],[0,-1],[1,-1]];
  let transition=null;
  for(let i=0;i<required.length;i++){
    const a=required[i],z=required[(i+1)%required.length],v=sub(z,a),n=[v[1],-v[0]],len=Math.hypot(...n);
    if(n[1]>0&&n[1]>=Math.abs(n[0])-1e-8)normals.push(n.map(x=>x/len));
    else if(n[0]<0&&n[1]>0&&(!transition||len>transition.len))transition={n:n.map(x=>x/len),len};
  }
  if(transition)normals.push(transition.n);
  let profile=[[b.x0,b.y0],[b.x1,b.y0],[b.x1,b.y1],[b.x0,b.y1]];
  for(const n of normals)profile=clipPlane(profile,n,Math.max(...required.map(p=>dot(p,n))));
  return hull(profile);
}
// All inputs to case clipping are convex and counterclockwise.
function insetConvex(points, boundary, distance=0) {
  for(let i=0;i<boundary.length&&points.length;i++){
    const a=boundary[i],v=sub(boundary[(i+1)%boundary.length],a);
    const n=[v[1],-v[0]];
    points=clipPlane(points,n,dot(a,n)-distance*Math.hypot(...v));
  }
  return hull(points);
}
function previewModel(boot,candidate,dims,electronics,manual=boot.default_outlines??{}){
  const exact=cadOutlines(boot,candidate,dims,electronics,manual),orbit=boot.orbit,e=boot.electronics_spec;
  const warnings=[];
  if(dims.gap<spec.gap[0]||dims.gap>spec.gap[1])warnings.push("使用間隔は表示範囲の端でプレビューしています。設計JSONと単品寸法は変更しません");
  const raw=layout(candidate.parts,dims,boot.mirror_axis);
  const c4=raw.ball?.diameter===40&&raw.halves.length===2;
  const wall=dimensions(dims).wall, pcbGap=boot.pcb_edge_clearance, minimumMargin=wall+pcbGap;
  if(orbit){
    if(!c4)warnings.push("C4 CADには左右のキーと40mm球が必要");
    if(raw.ball&&raw.ballBottom<=orbit.sensor_case_floor_mm)warnings.push("球がケース底面に干渉");
    if(raw.ball&&orbit.sensor_holder_depth_mm!==undefined){
      const a=radians(orbit.sensor_tilt_deg),r=raw.ball.diameter/2,zc=raw.ballBottom+r;
      const distance=r+orbit.sensor_roof_gap_mm,half=orbit.sensor_aperture_length_mm/2+orbit.min_web_mm;
      const low=zc-(distance+orbit.sensor_holder_depth_mm)*Math.cos(a)-half*Math.sin(a);
      const high=zc-distance*Math.cos(a)+half*Math.sin(a),clearance=orbit.sensor_vertical_clearance_mm;
      if(low<orbit.sensor_case_floor_mm+clearance-1e-6||high>dims.height-clearance+1e-6)
        warnings.push("センサー保持部の上下離隔が不足");
    }
    if(dims.margin<=minimumMargin)warnings.push(`外周余白は${minimumMargin}mm超が必要`);
    if(dims.wall<boot.minimum_latch_wall-1e-6)warnings.push(`底板ラッチの受けには側壁厚 ${boot.minimum_latch_wall} mm 以上が必要`);
    if(dims.key<7)warnings.push("キーキャップ包絡がプレートに干渉");
  }
  let outlines=exact,innerOutlines,pcbOutlines,caseProfile;
  if(c4&&e&&electronics){
    const axis=boot.mirror_axis;
    const points=footprints(candidate.parts.filter(p=>p.side==="right")).concat(footprints(candidate.parts.filter(p=>p.side==="left")).map(([x,y])=>[axis-x,y]));
    const footprintHull=hull(points);
    const inset=n=>roundOffset(footprintHull,dims.margin-n);
    const base=inset(0);
    let right=base;
    let inner=dims.margin>minimumMargin?inset(wall):null;
    let pcb=inner?inset(minimumMargin):null;
    if(inner&&pcb){
      const margin=Math.max(0,boot.battery_lid_web-wall);
      const regions=storageRegions(electronics,e,margin,axis),pcbRegions=storageRegions(electronics,e,margin,axis,pcbGap).slice(1);
      // Leave room for the rounded rear wall without enlarging the PCB envelope.
      const rear=electronics.left_controller?regions[2].map(([x,y])=>[x,y-boot.left_bmp_preview.rear_allowance_mm]):[];
      regions.push(boot.case_power_switch);
      pcbRegions.push(boot.pcb_power_switch);
      const required=hull([...inner,...regions.flat(),...rear]);
      const pcbRequired=hull([...pcb,...pcbRegions.flat()]);
      let profile=supportProfile(required);
      if(manual.case){
        profile=manual.case;
        if(required.some(p=>!inside(p,profile)))warnings.push("手動筐体外形が部品包絡を含みません");
      }
      caseProfile=profile;
      pcb=manual.pcb??pcbRequired;
      const sharp=roundOffset(profile,wall);
      const width=boot.pcb_switch_support;
      const switchPoints=candidate.parts.filter(designer.keys).flatMap(p=>
        designer.corners({...p,width,height:width}).map(([x,y])=>[p.side==="right"?x:axis-x,y]));
      const supports=points=>[...switchPoints,...pcbRegions.flat()].every(p=>inside(p,points));
      const clears=(points,wallPoints)=>points.every(p=>wallPoints.every((a,i)=>{
        const v=sub(wallPoints[(i+1)%wallPoints.length],a);
        return cross(v,sub(p,a))/Math.hypot(...v)>=pcbGap*Math.cos(Math.PI/20)-1e-6;
      }));
      if(manual.pcb&&!supports(pcb))warnings.push("手動PCB外形がスイッチ・マイコンの必要包絡を含みません");
      if(manual.pcb&&!clears(pcb,profile))warnings.push("手動PCB外形と内壁の組立余裕が不足");
      const radius=manual.case?0:Math.max(0,(boot.outer_corner_radius??wall)-wall);
      const backsPockets=outer=>{
        const {x0,x1}=bounds(outer),spare=wall-boot.minimum_latch_wall,half=boot.latch_pocket_width/2;
        return boot.latch_pocket_y.every((y,i)=>
          [-half,half].every(dy=>inside([i?x1-spare:x0+spare,y+dy],outer)));
      };
      let designed=sharp;
      if(radius){
        const core=insetConvex(profile,profile,radius);
        if(core.length>=3){
          const rounded=roundOffset(core,radius),outer=roundOffset(core,radius+wall);
          const available=radius-pcbGap;
          const limit=available>=0?roundOffset(core,available):insetConvex(core,core,-available);
          const cut=manual.pcb?pcb:insetConvex(pcb,limit);
          if(backsPockets(outer)&&cut.length>=3&&supports(cut)&&clears(cut,rounded)&&
             [...footprintHull,...regions.flat(),...cut].every(p=>inside(p,rounded))){
            designed=outer;profile=rounded;pcb=cut;
          }
        }
      }
      if(designed===sharp&&wall>=boot.minimum_latch_wall-1e-6&&!backsPockets(sharp))
        warnings.push("底板ラッチの受けを覆う外壁の厚みが不足");
      const volume=boot.build_volume||[180,180,180];
      if(bounds(designed).width>volume[0]+1e-6||bounds(designed).depth>volume[1]+1e-6||
        base.some(p=>!inside(p,sharp))||pcb.some(p=>!inside(p,profile)))
        warnings.push("電池・マイコンの収容領域が許容外");
      right=designed;inner=profile;
    }
    // Match the nominal MX body check for the AA notch.
    const [bw,bl]=e.battery_opening_mm;
    for(const side of ["left","right"]){
      const p=electronics.battery,angle=side==="left"?-p.angle:p.angle;
      const notch={x:side==="left"?axis-p.x:p.x,y:p.y,angle,width:bw,height:bl};
      if(candidate.parts.some(k=>k.side===side&&designer.keys(k)&&designer.overlap(notch,{...k,width:e.mx_body_width_mm,height:e.mx_body_width_mm}))){
        warnings.push("電池用PCB切り欠きがMXスイッチと干渉");break;
      }
    }
    // A rejected draft must still depict the geometry the user entered.
    if(manual.case){inner=manual.case;right=roundOffset(inner,wall);}
    if(manual.pcb)pcb=manual.pcb;
    if(!inner||!pcb)warnings.push("内周・PCBの収容領域を計算できません");
    if(inner)innerOutlines={right:inner,left:inner.slice().reverse().map(([x,y])=>[axis-x,y])};
    if(pcb)pcbOutlines={right:pcb,left:pcb.slice().reverse().map(([x,y])=>[axis-x,y])};
    if(!exact)outlines={right,left:right.slice().reverse().map(([x,y])=>[axis-x,y])};
  }
  const model=layout(candidate.parts,dims,boot.mirror_axis,outlines);
  model.caseProfile=caseProfile;
  model.caseSizeKnown=Boolean(exact||caseProfile||manual.case);
  // The USB datum, not the choice of controls, identifies the known interference.
  if(boot.left_bmp_preview&&electronics){
    const trial=boot.left_bmp_preview.left_controller;
    const {controller:right,left_controller:left}=electronics;
    const atTrial=(x,y,a)=>Math.abs(x-trial.x)<1e-6&&Math.abs(y-trial.y)<1e-6&&
      Math.abs(designer.angle(a-trial.angle))<1e-6;
    if(atTrial(boot.mirror_axis-right.x,right.y,-right.angle)||left&&atTrial(left.x,left.y,left.angle))
      warnings.push("電池側のBMP基準配置は現行の電池蓋の受け・底板フックと干渉します。製造不可");
  }
  for(const h of model.halves){
    h.innerOutline=innerOutlines?.[h.side];h.pcbOutline=pcbOutlines?.[h.side];
    if(e&&electronics){
      const p=electronics.battery,[width,height]=e.battery_hatch_mm;
      const recess=2*(boot.battery_lid_recess??0);
      const pose=h.side==="right"?p:{...p,x:boot.mirror_axis-p.x,angle:-p.angle};
      const corners=designer.corners({...pose,width:width+recess,height:height+recess});
      if(corners.every(p=>inside(p,h.outline)))h.batteryHatch=corners;
    }
  }
  model.dpad=boot.dpad;
  const dpad=candidate.parts.find(p=>p.kind==="dpad");
  if(dpad&&boot.dpad&&e&&electronics&&electronicsBoxes(electronics,e,boot.electronics_floor,dims.height,boot.mirror_axis,"left").some(p=>p.name!=="hatch"&&designer.overlap(dpad,p)))warnings.push("十字キーと電子部品のXY包絡が重なります");
  model.warnings=warnings;model.electronicsFloor=boot.electronics_floor;
  model.plateThickness=boot.plate_thickness;
  if(model.ball&&orbit){
    const ball=model.ball,r=ballOpening(ball,orbit);
    const right=model.halves.find(h=>h.side==="right");
    // Only cut a hole and enable the section when both walls cross the ball plane.
    if(right.innerOutline&&circle(ball.x,ball.y,r).every(p=>inside(p,right.innerOutline)&&inside(p,right.outline)))
      model.ballOpeningRadius=r;
    else warnings.push("球の開口を筐体内に収められないため、球の断面を表示できません");
  }
  model.caseWall=wall;
  if(e){model.pcbThickness=e.pcb_thickness_mm;model.pcbTop=dims.height-e.pcb_top_below_plate_mm;}
  return model;
}

function rotatePoint(x,y,angle){
  const a=radians(angle),c=Math.cos(a),s=Math.sin(a);
  return [x*c-y*s,x*s+y*c];
}
function worldPoint(half,x,y){
  const [u,v]=rotatePoint(x,y,half.rotation);
  return [u+half.dx,v+half.dy];
}
function localVector(half,x,y){
  return rotatePoint(x,y,-half.rotation);
}

function layout(parts, raw, mirrorAxis, outlines = null) {
  const d = dimensions(raw);
  const halves = [];
  const left = parts.filter(part => part.side === "left");
  const right = parts.filter(part => part.side === "right");
  if(!left.length||!right.length)throw Error("左右の配列が必要です");
  let leftOutline, rightOutline;
  if (outlines) {
    ({ left: leftOutline, right: rightOutline } = outlines);
  } else {
    if (!Number.isFinite(mirrorAxis)) throw Error("mirror axis is required");
    // Use the same reflection as the 2D designer. Include both halves so
    // asymmetric keys or a larger holder can never be clipped by the case.
    const reflect = points => points.map(([x, y]) => [mirrorAxis - x, y]);
    leftOutline = roundOffset(hull([...footprints(left), ...reflect(footprints(right))]), d.margin);
    rightOutline = reflect(leftOutline).reverse(); // keep counterclockwise winding
  }
  let x = 0;
  for (const [side, members, outline] of [["left", left, leftOutline], ["right", right, rightOutline]]) {
    const outer = bounds(outline);
    const rotation=d[side+"_rotation"]%360;
    const turned=bounds(outline.map(([u,v])=>rotatePoint(u,v,rotation)));
    const [,cy]=rotatePoint((outer.x0+outer.x1)/2,(outer.y0+outer.y1)/2,rotation);
    const dx=x-turned.x0,dy=(outer.y0+outer.y1)/2-cy;
    halves.push({ side, members, ...outer, rotation, dx, dy });
    x += turned.width + clamp(d.gap,spec.gap[0],spec.gap[1]);
  }
  const ball = parts.find(part => part.kind === "ball");
  const exposure = ball ? d.exposure : 0;
  return {
    d, halves, ball, exposure,
    ballBottom: ball ? d.height + exposure - ball.diameter : null,
    ballAboveKeys: ball ? exposure - d.key : null,
  };
}

// The full sphere must pass vertically through the deck.
function ballOpening(ball, orbit) {
  return ball.diameter / 2 + orbit.ball_opening_radial_clearance_mm;
}

const api = { spec,
  clamp, radians, dimensions, worldPoint, localVector, manualOutlines, circle, dpadCross, roundedRect, mirrored, electronicsPlacement, electronicsBoxes, moveElectronics, turnElectronics, electronicsWarnings, postureWarnings, cadOutlines, previewModel, layout, ballOpening };
if (typeof module === "undefined") root.ShapeModel = api;
else module.exports = api;
})(globalThis);
