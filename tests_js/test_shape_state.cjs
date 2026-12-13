const test=require("node:test");
const assert=require("node:assert/strict");
const P=require("../scripts/shape-state.js");
const c=require("../design/keyboard-shape.json");
const boot={mirror_axis:95.25,initial:c.candidate,default_dimensions:c.dimensions,default_electronics:c.electronics,
  previous_revision:"req-038-dpad-placement-v1",
  catalog:{keycaps:{"1U":[18,18],"1.5U":[27.525,18],"2.25U":[41.8125,18]}}};
const storage=()=>{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v)}};
test("current draft survives reload; unrelated data and newer edits are preserved",()=>{
 const mem=storage(),a=P.create(boot,mem),b=P.create(boot,mem);
 const draft=structuredClone(c);draft.dimensions.height=22;
 mem.setItem(a.key,JSON.stringify({draft,variants:{other:{x:42}}}));
 assert.deepEqual(a.open().draft,draft);
 assert.deepEqual(b.open().draft,draft);
 draft.candidate.name="edited";a.save(draft);
 assert.deepEqual(JSON.parse(mem.getItem(a.key)),{draft,variants:{other:{x:42}}});
 assert.throws(()=>b.save(c),/別の画面/);
 assert.deepEqual(P.create(boot,mem).open().draft,draft);
});

test("the public D-pad registration can export but never replace an earlier draft",()=>{
 const mem=storage(),previous=P.create(boot,mem);
 const draft=previous.open().draft;draft.dimensions.height=22;
 draft.electronics.left_controller=require("../design/left-bmp-preview.json").left_controller;
 previous.save(draft);
 const saved=mem.getItem(previous.key);
 const current=P.create({...boot,integrated_dpad:true},mem);
 assert.deepEqual(current.open().draft,c);
 assert.deepEqual(current.previousDraft(),draft);
 current.save(c);
 assert.equal(mem.getItem(previous.key),saved);
 mem.setItem(previous.key,"broken");
 assert.equal(current.previousDraft(),null);
 assert.deepEqual(current.open().draft,c);
 assert.equal(mem.getItem(previous.key),"broken");
});

test("HW-004: previous files and both browser drafts retain edits, not the old right cap",()=>{
 const mem=storage(),old=structuredClone(c),next=structuredClone(c);
 old.candidate.revision=boot.previous_revision;
 const right=old.candidate.parts.find(p=>p.id==="R_PALM");
 Object.assign(right,{cap:"1.5U",width:27.525,x:87.25});
 for(const integrated_dpad of [false,true]){
  const editor=P.create({...boot,integrated_dpad},mem),key="keyboard-project-v1:"+boot.previous_revision+(integrated_dpad?":c4-dpad":"");
  old.dimensions.height=next.dimensions.height=integrated_dpad?22:23;
  const stored=JSON.stringify({draft:old});mem.setItem(key,stored);
  if(integrated_dpad)assert.equal(editor.previousDraft().dimensions.height,23);
  assert.deepEqual(editor.open().draft,next);
  assert.deepEqual(editor.read(old),next);
  assert.equal(JSON.stringify({draft:old}),stored);
  editor.save(next);assert.equal(mem.getItem(key),stored);
  assert.equal(JSON.parse(mem.getItem(editor.key)).draft.candidate.revision,c.candidate.revision);
 }
 right.width++;assert.throws(()=>P.create(boot,mem).read(old),/PALM/);
});
test("current shape only, independent of the registered layout",()=>{
 const edited=structuredClone(c);
 edited.candidate.parts.find(p=>p.kind==="dpad").x++;
 const old=structuredClone(c);
 old.candidate.revision="a670b34849f9c9e6a808dd079719470113d7bc434e42de81a89e2bdcfcb3545f";
 old.candidate.parts=old.candidate.parts.filter(p=>p.kind!=="dpad");
 for(const initial of [c.candidate,edited.candidate]){
  const mem=storage(),p=P.create({...boot,initial},mem);
  const oldKey="keyboard-project-v1:"+old.candidate.revision;
  const raw=JSON.stringify({draft:old});mem.setItem(oldKey,raw);
  assert.deepEqual(p.open().draft.candidate,initial);
  assert.equal(mem.getItem(p.key),null);
  for(const invalid of [old,c.candidate,{...c,electronics:undefined},{...c,palm_caps:{}},
      {...c,dimensions:{...c.dimensions,wall:undefined}},{...c,dimensions:{...c.dimensions,height:99}},
      {...c,candidate:{...c.candidate,parts:old.candidate.parts}}])assert.throws(()=>p.read(invalid));
  assert.deepEqual(p.read(c),c);
  p.save(c);assert.equal(mem.getItem(oldKey),raw);
 }
});

test("electronics placement survives shared draft and rejects stale CAD",()=>{
 const S=require("../scripts/shape-model.js");
 const c4=require("../design/keyboard-shape.json");
 const b={...boot,initial:c4.candidate,default_dimensions:c4.dimensions,
  default_electronics:c4.electronics,
  cad_outlines:{left:[[0,0]],right:[[1,0]]}};
 // Use the actual catalog entries for this C4 candidate.
 b.catalog={...boot.catalog,keycaps:Object.fromEntries(c4.candidate.parts.filter(p=>p.cap).map(p=>[p.cap,[p.width,p.height]]))};
 const mem=storage(),a=P.create(b,mem);a.open();
 const next=a.read(c4);next.electronics.controller.angle=15;
 a.save(next);
 const opened=P.create(b,mem).open();
 assert.deepEqual(opened.draft.electronics,next.electronics);
 assert.equal(S.cadOutlines(b,c4.candidate,c4.dimensions,next.electronics),null);
 assert.equal(S.cadOutlines(b,c4.candidate,c4.dimensions,c4.electronics),b.cad_outlines);
 assert.equal(S.cadOutlines(b,c4.candidate,{...c4.dimensions,gap:50,left_rotation:-25,right_rotation:40},c4.electronics),b.cad_outlines);
 assert.equal(S.cadOutlines(b,c4.candidate,{...c4.dimensions,key:13},c4.electronics),null);
 assert.equal(S.cadOutlines(b,c4.candidate,{...c4.dimensions,wall:2.1},c4.electronics),null);
 assert.throws(()=>a.read({...c4,electronics:null}));
 assert.throws(()=>a.read({...c4,electronics:{...c4.electronics,controller:{...c4.electronics.controller,header_gap:"2.5"}}}));
});

test("independent left BMP uses local motion and survives save/reopen",()=>{
 const S=require("../scripts/shape-model.js"),trial=require("../design/left-bmp-preview.json");
 const mem=storage(),a=P.create(boot,mem),d=a.open().draft;
 d.electronics.left_controller=trial.left_controller;
 const moved=S.moveElectronics(d.electronics,"left_controller","left",1,2);
 d.electronics=S.turnElectronics(moved,"left_controller","left",[1,0],[0,1]);
 a.save(d);
 const e=P.create(boot,mem).open().draft.electronics;
 assert.deepEqual(e.controller,c.electronics.controller);
 assert.equal(e.left_controller.x,trial.left_controller.x+1);
 assert.equal(e.left_controller.y,trial.left_controller.y+2);
 assert.equal(Math.abs(e.left_controller.angle),180);
 assert.throws(()=>S.electronicsPlacement({...e,left_controller:{...e.left_controller,header_gap:null}}));
});

test("electronics movement mirrors both sides and box geometry follows rotation",()=>{
 const S=require("../scripts/shape-model.js"), c4=require("../design/keyboard-shape.json");
 // Small synthetic envelope dimensions: test transforms, not part datasheet.
 const spec={battery_cell_mm:[50,13],battery_insulation_space_mm:0.5,battery_hatch_mm:[50,13],battery_opening_mm:[52,15],bmp_board_mm:[18,34,1.6],
  pcb_top_below_plate_mm:5,pcb_thickness_mm:1.6,bmp_top_protrusion_mm:.5,bmp_bottom_protrusion_mm:3,
  usb_receptacle_overhang_mm:.08,bmp_header_row_mm:[7.62,16.52,2,31.75],usb_receptacle_mm:[9,6,3.2],usb_access_mm:[13,30,8]};
 const placement=S.moveElectronics(c4.electronics,"battery","left",2,3);
 assert.equal(placement.battery.x,c4.electronics.battery.x-2);
 assert.equal(placement.battery.y,c4.electronics.battery.y+3);
 placement.controller.angle=90;
 const right=S.electronicsBoxes(placement,spec,1.2,20,95.25,"right",1.5);
 const left=S.electronicsBoxes(placement,spec,1.2,20,95.25,"left",1.5);
 const access=right.find(p=>p.name==="hatch");
 assert.deepEqual([access.width,access.height,access.z0,access.z1],[52,15,0,1.2]);
 for(const p of right){
  // Mirroring exchanges the two identical header rows.
  assert.ok(left.some(q=>q.name===p.name&&Math.abs(q.x+p.x-95.25)<1e-8&&
    Math.abs(q.y-p.y)<1e-8&&q.angle===-p.angle));
 }
 assert.ok(Math.abs(right.find(p=>p.name==="board").x-(placement.controller.x-17))<1e-8);
 assert.ok(Math.abs(right.find(p=>p.name==="usb").x-(placement.controller.x+15))<1e-8);
 placement.controller.header_gap=8;
 assert.ok(S.electronicsWarnings(S.electronicsBoxes(placement,spec,1.2,20,95.25,"right",1.5),spec,1.2,20).length);
});

test("moving electronics grows the outline and disconnected placements warn",()=>{
 const S=require("../scripts/shape-model.js"), c=require("../design/keyboard-shape.json");
 const b={mirror_axis:95.25,pcb_power_switch:[],case_power_switch:[],pcb_edge_clearance:.5,battery_lid_web:2.25,
   min_web:1,fit_board_switch_clearance:16,battery_pcb_notch:[53,15.5],
   electronics_spec:{mx_body_width_mm:15.6,usb_receptacle_overhang_mm:.08,battery_hatch_mm:[57,17],battery_opening_mm:[53,15.5],bmp_board_mm:[17.78,33,1.6]},default_electronics:c.electronics};
 const area=poly=>Math.abs(poly.reduce((a,p,i)=>{const q=poly[(i+1)%poly.length];return a+p[0]*q[1]-p[1]*q[0]},0)/2);
 const model=x=>S.previewModel(b,c.candidate,c.dimensions,{...c.electronics,battery:{...c.electronics.battery,x}});
 const x=c.electronics.battery.x,base=model(x),moved=model(x-2);
 assert.ok(area(moved.halves[1].outline)>area(base.halves[1].outline));
 assert.ok(area(model(x+1).halves[1].outline)<=area(base.halves[1].outline)+1e-6);
 const outline=base.halves[1].outline;
 assert.ok(outline.length>4);
 assert.ok(outline.some((p,i)=>Math.abs(p[1]-outline[(i+1)%outline.length][1])<1e-6&&Math.abs(p[0]-outline[(i+1)%outline.length][0])>100));
 assert.ok(model(-1000).warnings.some(w=>w.includes("許容外")));
 assert.deepEqual(model(x).halves[1].outline,base.halves[1].outline);
 // The front is derived from actual parts, not a fixed mask.
 const changed=structuredClone(c.candidate);
 for(const p of changed.parts.filter(p=>p.kind==="palm"))p.y+=2;
 const edited=S.previewModel(b,changed,c.dimensions,c.electronics);
 assert.equal(edited.warnings.length,0);
 assert.notDeepEqual(edited.halves[1].outline,base.halves[1].outline);
 const old=S.previewModel(b,c.candidate,c.dimensions,{...c.electronics,battery:{x:75,y:68,angle:0}});
 assert.ok(old.warnings.some(w=>w.includes("MXスイッチ")));
 // The exchange opening stays the same when the terminal walls enlarge the notch.
 const at=(y,notch=b.battery_pcb_notch)=>S.previewModel({...b,battery_pcb_notch:notch},c.candidate,c.dimensions,
   {...c.electronics,battery:{...c.electronics.battery,y}}).warnings;
 assert.deepEqual(at(52),[]);
 assert.ok(at(57.7).some(w=>w.includes("肉厚")));
 const integrated=[63,19.7];
 assert.deepEqual(at(51.50,integrated),[]); // 1.011 mm of web
 assert.ok(at(51.52,integrated).some(w=>w.includes("肉厚"))); // 0.991 mm
 assert.ok(at(52,integrated).some(w=>w.includes("肉厚")));
 assert.ok(at(53,integrated).some(w=>w.includes("MXスイッチ")));
});

test("incompatible saved draft is preserved without overwrite",()=>{
 const mem=storage(),a=P.create(boot,mem),draft=structuredClone(c);draft.candidate.parts.pop();
 const raw=JSON.stringify({draft,variants:{}});mem.setItem(a.key,raw);
 const recovered=a.open();assert.ok(recovered.notice);assert.equal(recovered.draft.candidate.parts.length,45);
 assert.throws(()=>a.save(recovered.draft));assert.equal(mem.getItem(a.key),raw);
});

test("manual outline round trip preserves vertices and resets to automatic",()=>{
 const S=require("../scripts/shape-model.js"),mem=storage(),a=P.create(boot,mem);
 a.open();
 const edited={...c,outlines:{case:[[0,0],[100,0],[100,100],[0,100]]}};
 const draft=a.read(edited);
 a.save(draft);
 assert.deepEqual(P.create(boot,mem).open().draft.outlines,edited.outlines);
 assert.equal(a.read(c).outlines,undefined);
 for(const outlines of [{case:[[0,0],[100,100],[0,100],[100,0]]},{pcb:[[0,0],[1,0],[2,0]]},{case:[[0,0],[1,0],[0,null]]}])
   assert.throws(()=>a.read({...c,outlines}));
 const b={...boot,cad_outlines:{left:[[0,0]],right:[[1,0]]},default_outlines:edited.outlines};
 assert.equal(S.cadOutlines(b,c.candidate,c.dimensions,c.electronics,edited.outlines),b.cad_outlines);
 assert.equal(S.cadOutlines(b,c.candidate,c.dimensions,c.electronics,{}),null);
});

test("USB overlap is a posture warning, not a manufacturing dimension",()=>{
 const S=require("../scripts/shape-model.js");
 const model={d:{height:20},halves:[{side:"left",outline:[[0,0],[10,0],[10,10],[0,10]],rotation:0,dx:0,dy:0},{side:"right",outline:[[0,0],[10,0],[10,10],[0,10]],rotation:0,dx:15,dy:0}]};
 const access={side:"left",name:"usb",x:13,y:5,width:8,height:2,angle:0,z0:1,z1:3};
 assert.equal(S.postureWarnings(model,[access]).length,1);
 model.halves[1].dx=30;
 assert.equal(S.postureWarnings(model,[access]).length,0);
});

test("integrated D-pad draft does not replace the standard draft",()=>{
 const mem=storage(),standard=P.create(boot,mem),s=standard.open().draft;
 s.dimensions.height=22;standard.save(s);
 const b={...boot,integrated_dpad:true},trial=P.create(b,mem),t=trial.open().draft;
 assert.notEqual(trial.key,standard.key);
 assert.equal(t.dimensions.height,c.dimensions.height);
 t.dimensions.height=21;trial.save(t);
 assert.deepEqual(P.create(boot,mem).open().draft,s);
 assert.deepEqual(P.create(b,mem).open().draft,t);
 assert.deepEqual(P.create(boot,mem).read(t),t);
});
