/* Compare the actual editor outline with the planar CAD calculation. */
const fs = require("node:fs");
const S = require("../scripts/shape-model.js");
const M = require("../scripts/designer-model.js");
const html = fs.readFileSync("generated/pages/index.html", "utf8");
const boot = JSON.parse(html.match(/<script id="design-data" type="application\/json">([^]*?)<\/script>/)[1]);
const standard = require("../design/keyboard-shape.json");
const state = require("../scripts/shape-state.js").create(boot);
const cases = [
  [
    "standard",
    {},
    {},
    true
  ],
  [
    "inward",
    {},
    {
      "x": -30.5
    },
    true
  ],
  [
    "outward",
    {},
    {
      "x": -33.5
    },
    true
  ],
  [
    "controller rotation",
    {
      "angle": -85
    },
    {},
    true
  ],
  [
    "controller reverse rotation",
    {
      "angle": -92
    },
    {},
    true
  ],
  [
    "battery rotation",
    {},
    {
      "angle": 92
    },
    true
  ],
  [
    "expanded battery inside print bed",
    {},
    {
      "x": -61
    },
    true
  ],
  [
    "expanded battery near print edge",
    {},
    {
      "x": -62
    },
    true
  ],
  [
    "outside boundary",
    {},
    {
      "x": -63
    },
    false
  ],
  [
    "front",
    {
      "x": -32,
      "y": 70
    },
    {},
    true
  ],
  [
    "battery front",
    {},
    {
      "y": 51.5
    },
    true
  ],
  [
    "disconnected",
    {
      "x": -1000
    },
    {},
    false
  ]
];
// Also exercise the shared margin calculation and current key-derived front.
cases.push(["controller -80 degrees", {angle:-80}, {}, true],
           ["fixed hook web", {}, {}, true, 3.91],
           ["narrow margin", {}, {}, true, 3],
           ["wide margin", {}, {}, true, 7],
           ["edited PALM", {}, {}, true, null, 2],
           ["wall change", {}, {}, true, null, null, 2.1]);
const low=S.previewModel(boot,standard.candidate,{...standard.dimensions,height:18},standard.electronics,{});
if(!low.warnings.some(w=>w.includes("センサー保持部")))throw Error("sensor height warning missing");
for(const height of [18.05,18.06]){
 const preview=S.previewModel(boot,standard.candidate,{...standard.dimensions,height},standard.electronics,{});
 if(preview.warnings.some(w=>w.includes("単3端子"))!==(height===18.05))throw Error("AA fold clearance boundary");
}
const conflict=(controller,battery)=>S.previewModel(boot,standard.candidate,standard.dimensions,{
 ...standard.electronics,controller:{...standard.electronics.controller,...controller},
 battery:{...standard.electronics.battery,...battery}},{}).warnings;
if(!conflict({y:9},{}).some(w=>w.includes("底板フック")))throw Error("USB and fixed hook overlap missed");
for(const battery of [{angle:95},{y:52}])
 if(!conflict({},battery).some(w=>w.includes("仮基板")))throw Error("integral AA notch web warning missing");
const results = cases.map(([name,controller,battery,valid,margin,palmShift,wall]) => {
  const shape = structuredClone(standard);
  if (wall != null) shape.dimensions.wall=wall;
  if (margin != null) shape.dimensions.margin=margin;
  if (palmShift) for (const p of shape.candidate.parts) if (p.kind === "palm") p.y += palmShift;
  Object.assign(shape.electronics.controller, controller);
  Object.assign(shape.electronics.battery, battery);
  const model = S.previewModel({...boot,cad_outlines:null},shape.candidate,shape.dimensions,shape.electronics,{});
  return {name,valid,shape,warnings:model.warnings,halves:model.halves.map(h=>({
    side:h.side,outer:h.outline,inner:h.innerOutline,pcb:h.pcbOutline
  }))};
});
// Manual case profile is derived from the automatic inner profile and
// adjusted by a small expansion, retaining all required envelopes.
for(const [name,valid] of [["manual case",true],["manual tilted hook",false],["manual PCB",true],["manual PCB reduced",true],["manual PCB loses locator",false],["manual case too small",false],["manual PCB too small",false],["manual PCB clearance",false]]){
 const shape=structuredClone(standard);
 if(name==="manual PCB reduced"){
   shape.electronics.controller.x+=.2;shape.dimensions.gap+=5;shape.dimensions.key+=1;
 }
 const initial=S.previewModel({...boot,cad_outlines:null},shape.candidate,shape.dimensions,shape.electronics,{});
 const h=initial.halves.find(h=>h.side==="right");
 const key=name.includes("PCB")?"pcb":"case",poly=key==="case"?initial.caseProfile:h.pcbOutline;
 const scale=name==="manual PCB loses locator"?.999:name==="manual PCB"?1:name==="manual PCB clearance"?1.1:valid?1.001:.5;
 const resize=(points,s)=>{const x=points.reduce((n,p)=>n+p[0],0)/points.length,y=points.reduce((n,p)=>n+p[1],0)/points.length;return points.map(([u,v])=>[x+(u-x)*s,y+(v-y)*s])};
 // Tilt one side of the manual case without losing the part envelopes.
 let edited=resize(poly,scale);
 // Keep the rear BMP support tangent fixed when bringing the front edge inward.
 if(name==="manual PCB reduced"){
   const rear=Math.min(...poly.map(([,y])=>y));
   edited=poly.map(([x,y])=>[x,rear+(y-rear)*.999]);
 }
 if(name==="manual tilted hook"){
   const minX=Math.min(...poly.map(([x])=>x));
   const frontY=Math.max(...poly.filter(([x])=>x<=minX+1e-6).map(([,y])=>y));
   edited=poly.map(([x,y])=>[x<=minX+1e-6&&y===frontY?x-.2:x,y]);
 }
 shape.outlines=S.manualOutlines({[key]:edited,...(name==="manual PCB reduced"?{case:resize(initial.caseProfile,1.001)}:{})});
 const model=S.previewModel({...boot,cad_outlines:null},shape.candidate,shape.dimensions,shape.electronics,shape.outlines);
 if(name==="manual tilted hook"&&!model.warnings.some(w=>w.includes("受けを覆う外壁")))throw Error("manual hook web warning missing");
 if(key==="case"&&JSON.stringify(model.halves.find(h=>h.side==="right").innerOutline)!==JSON.stringify(shape.outlines.case))throw Error("manual case not shown");
 results.push({name,valid,shape,warnings:model.warnings,halves:model.halves.map(h=>({side:h.side,outer:h.outline,inner:h.innerOutline,pcb:h.pcbOutline}))});
}
// Keep the original PCB while moving the D-pad across its sloping front edge.
const pcb=results.find(r=>r.name==="manual PCB").shape.outlines.pcb;
for(const y of [95.3,95.4]){
 const shape=structuredClone(standard);
 shape.candidate.parts.find(p=>p.kind==="dpad").y=y;
 const model=S.previewModel(boot,shape.candidate,shape.dimensions,shape.electronics,{pcb});
 if(model.warnings.some(w=>w.includes("接点支持面"))!==(y===95.4))throw Error("D-pad PCB landing at y="+y);
}
// Draft input and manufacturing gate are separate: overlaps may be saved,
// but both languages must agree whether the layout can enter CAD generation.
for (const [name, edit, draftValid, cadValid] of [
  ["standard input", () => {}, true, true],
  ["extended desktop posture", s=>Object.assign(s.dimensions,{gap:201,left_rotation:90.1}), true,true],
  ["old revision", s=>s.candidate.revision="a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f", false, false],
  ["missing electronics", s=>delete s.electronics, false, false],
  ["missing part", s => s.candidate.parts.pop(), false, false],
  ["wrong ball diameter", s => s.candidate.parts.find(p=>p.kind==="ball").diameter=34, false, false],
  ["broken mirror", s => s.candidate.parts[0].y+=.1, false, false],
  ["wrong right PALM", s=>Object.assign(s.candidate.parts.find(k=>k.id==="R_PALM"),{cap:"1.5U",width:27.525}), false, false],
  ["shifted right PALM alone", s=>s.candidate.parts.find(k=>k.id==="R_PALM").x-=.25, false, false],
  ["wrong keycap type", s => {const p=s.candidate.parts.find(p=>p.cap==="1U");p.cap=["1U"];}, false, false],
  ["invalid row", s => s.candidate.parts[0].row=99, false, false],
  ["unequal margins", s => Object.assign(s.dimensions,{side:s.dimensions.margin,front:s.dimensions.margin+1,back:s.dimensions.margin}), false, false],
  ["exposure exceeds ball", s => s.dimensions.exposure=41, false, false],
  ["invalid electronics", s => s.electronics.controller.header_gap=0, false, false],
  ["self crossing outline", s => s.outlines={case:[[0,0],[10,10],[0,10],[10,0]]}, false, false],
  ["invalid outline coordinate", s => s.outlines={pcb:[[0,0],[10,0],[0,null]]}, false, false],
  ...["two physical rows","unstaggered grid"].map((name,mode)=>[name,s=>{
    for(const p of s.candidate.parts.filter(p=>p.side==="right"&&p.kind==="key")){
      const i=(p.row-1)*6+p.column;
      p.x=94-(mode?p.column*20.5:18.5*(i%9));p.y=10+(mode?(p.row-1)*19.3:21*Math.floor(i/9));p.angle=0;
      M.sync(s.candidate.parts,[p.id],boot.mirror_axis,"right");
    }
  },false,false]),
  ["old D-pad center", s=>Object.assign(s.candidate.parts.find(p=>p.kind==="dpad"),{x:54,y:85}),true,false],
  ["overlapping draft", s => {
    const a=s.candidate.parts[0],b=s.candidate.parts[1];
    a.x=b.x;a.y=b.y-.1;
    M.sync(s.candidate.parts,[a.id],boot.mirror_axis,a.side);
  }, true, false],
]) {
  const shape=structuredClone(standard);
  edit(shape);
  let draft=true;
  try {
    state.read(shape);
  } catch { draft=false; }
  const cad=draft&&!M.conflicts(shape.candidate.parts,boot.dpad.surface_envelope_mm).length;
  if(draft!==draftValid||cad!==cadValid)throw Error(name+": unexpected browser validation");
  results.push({name,shape,input:true,valid:cad});
}
process.stdout.write(JSON.stringify(results));
