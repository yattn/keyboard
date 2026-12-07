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
  palm: [0, 15, 4, "PALM高さ"],
  exposure: [4, 55, 16, "ボール露出"],
  gap: [5, 200, 35, "左右ケースの間隔"],
};
const defaults = Object.fromEntries(Object.entries(spec).map(([key, [, , value]]) => [key, value]));
const palmPresets = {
  A: { label: "Flat", angle: 0 },
  B: { label: "Low Tilt", angle: 5 },
  C: { label: "Mid Tilt", angle: 10 },
  D: { label: "High Tilt", angle: 15 },
};
const defaultPalmPreset = "D";
// Reference envelopes, not measured parts. All heights are relative to the plate top.
// Cherry MX Series drawing (15.6, 11.6, 5.0, 3.6, 3.3 mm); MX2A Black travel 4 mm.
// Stem width, roof thickness, PCB thickness and floor are provisional screening values.
const mx = Object.freeze({ housing: 15.6, housingTop: 6.6, stem: 4.1, stemTop: 10.2,
  travel: 4, pcbDepth: 5, pcbThickness: 1.6, pinDepth: 8.3, floor: 2.5, roof: 1.5 });
const clamp = (n, min, max) => Math.min(max, Math.max(min, n));
const radians = degrees => degrees * Math.PI / 180;

function readPalmPreset(saved) {
  if (saved === undefined) return "A";
  if (!saved || typeof saved !== "object" || Array.isArray(saved) || Object.keys(saved).length !== 2 ||
      !Object.hasOwn(saved, "left") || !Object.hasOwn(saved, "right") ||
      typeof saved.left !== "string" || !Object.hasOwn(palmPresets, saved.left) || saved.right !== saved.left) {
    throw Error("PALMキャップは左右同じ A〜D を指定してください");
  }
  return saved.left;
}

function palmSurface(part, height, slope) {
  const scale = 1 - Math.min(.045, height * .025);
  // Local depth increases toward the user. Rotation around the vertical axis
  // mirrors the surface on paired PALMs without tilting the mount.
  const heightAt = depth => height - slope * depth;
  return { scale, heightAt, frontHeight: heightAt(part.height * scale / 2) };
}

// A conservative rectangular housing envelope; the real housing tapers.
// Screen the reference roof, not an invented cross socket or finished cap.
function palmFit(part, surface, caseHeight) {
  const depth = part.height * surface.scale, width = part.width * surface.scale;
  const stemClearance = surface.heightAt(Math.min(depth, mx.stem) / 2) - mx.roof - mx.stemTop;
  const housingClearance = surface.heightAt(Math.min(depth, mx.housing) / 2) - mx.roof - mx.travel - mx.housingTop;
  const plateClearance = surface.frontHeight - mx.roof - mx.travel;
  // Any feasible height exceeds the point at which the cap scale saturates.
  // Calculate the lower bound independently of the currently displayed height.
  const slope = surface.heightAt(0) - surface.heightAt(1);
  const fitDepth = part.height * .955;
  const minimumHeight = Math.max(
    mx.stemTop + mx.roof + slope * Math.min(fitDepth, mx.stem) / 2,
    mx.housingTop + mx.travel + mx.roof + slope * Math.min(fitDepth, mx.housing) / 2,
    mx.travel + mx.roof + slope * fitDepth / 2);
  const pcbClearance = caseHeight - mx.pcbDepth - mx.pcbThickness - mx.floor;
  const pinClearance = caseHeight - mx.pinDepth - mx.floor;
  return { stemClearance, housingClearance, plateClearance, pcbClearance, pinClearance,
    stemCovered: Math.min(depth, width) >= mx.stem,
    minimumHeight };
}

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
  const margin = roundedRect(-d.side, -d.back, d.side, d.front, 4);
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
  const [bw,bl]=spec.battery_opening_mm;
  add("battery",bw,-bl/2,bl/2,wall+.25);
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

function electronicsWarnings(boxes, spec, floor, height) {
  const solid=boxes.filter(p=>p.name!=="hatch"&&p.name!=="usb");
  const pcb=height-spec.pcb_top_below_plate_mm-spec.pcb_thickness_mm;
  const warnings=[];
  if (solid.some(p=>p.z0<floor-1e-7||p.z1>pcb+1e-7))
    warnings.push("底面またはPCBの高さ範囲を超えています");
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
function previewOutlines(boot, candidate, dims) {
  return cadOutlines(boot, candidate, dims, boot.default_electronics);
}

function layout(parts, raw, mirrorAxis, palmPreset = defaultPalmPreset, pressed = false, outlines = null) {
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
  const slope = Math.tan(radians(palmPresets[palmPreset].angle));
  const palms = new Map(parts.filter(part => part.kind === "palm").map(part => {
    const surface = palmSurface(part, d.palm, slope);
    return [part.id, { ...surface, fit: palmFit(part, surface, d.height) }];
  }));
  return {
    d, halves, ball, exposure, palms, palmTravel: pressed ? mx.travel : 0,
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

const api = { spec, defaults, palmPresets, defaultPalmPreset, readPalmPreset, mx, palmFit,
  clamp, radians, dimensions, setDepth, circle, roundedRect, electronicsPlacement, electronicsBoxes, expansionGuides, moveElectronics, electronicsWarnings, cadOutlines, previewOutlines, layout, ballOpening };
if (typeof module === "undefined") root.ShapeModel = api;
else module.exports = api;
})(globalThis);
