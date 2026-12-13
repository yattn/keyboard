const test=require("node:test");
const assert=require("node:assert/strict");
const P=require("../scripts/shape-state.js");
const c=require("../design/keyboard-shape.json");
const boot={mirror_axis:95.25,initial:c.candidate,default_dimensions:c.dimensions,default_electronics:c.electronics,
  catalog:{keycaps:{"1U":[18,18],"1.5U":[27.525,18]}},compatible_revisions:[]};
const storage=()=>{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v)}};
test("common shape preserves settings, old layout and stale writes",()=>{
 const mem=storage(),a=P.create(boot,mem);
 const initial=a.open(),draft=a.read({...c,dimensions:{...c.dimensions,height:22}});
 const layout=structuredClone(c.candidate);layout.name="Edited";
 const next=a.read(layout,draft);
 assert.equal(next.dimensions.height,22);assert.ok(!Object.hasOwn(next,"palm_caps"));
 a.save(next,{edited:next});const b=P.create(boot,mem);
 assert.deepEqual(b.open().draft,next);
 b.save({...next,dimensions:{...next.dimensions,height:23}},{edited:next});
 assert.throws(()=>a.save(next,{}),/別の画面/);
 assert.equal(P.create(boot,mem).open().draft.dimensions.height,23);
 assert.throws(()=>a.read({...next,dimensions:{...next.dimensions,height:99}}));
});
test("divergent old states are preserved as named backups",()=>{
 const mem=storage(),old=structuredClone(c.candidate);old.name="old 2D";
 mem.setItem("keyboard-designer-v2:"+old.revision,JSON.stringify({draft:old,variants:{previous:old}}));
 mem.setItem("keyboard-shape-v1:"+old.revision,JSON.stringify(c));
 const a=P.create(boot,mem).open();
 assert.equal(a.draft.candidate.name,c.candidate.name);
 assert.equal(a.variants["移行前の2D案"].candidate.name,"old 2D");
 assert.equal(a.variants["移行前の3D案"].candidate.name,c.candidate.name);
 assert.equal(a.variants.previous.dimensions.height,c.dimensions.height);
 assert.ok(mem.getItem("keyboard-designer-v2:"+old.revision));
});

test("legacy flat shape, invalid draft and revision migration",()=>{
 const legacy=structuredClone(c);legacy.palm_caps={left:"D",right:"D"};legacy.dimensions.palm=7;
 const old=structuredClone(c.candidate);old.revision="old";
 const mem=storage(),a=P.create({...boot,compatible_revisions:["old"]},mem);
 a.open();
 assert.ok(!Object.hasOwn(a.read(legacy),"palm_caps")&&!Object.hasOwn(a.read(legacy).dimensions,"palm"));
 assert.equal(a.read(old).candidate.revision,c.candidate.revision);
 assert.throws(()=>a.read({...c,dimensions:{...c.dimensions,height:99}}));
 assert.throws(()=>a.read({...c,dimensions:{height:20}}));
 a.save(a.read(c),{});
 const raw=mem.getItem(a.key);
 const invalid=JSON.stringify({draft:JSON.parse(raw).draft,variants:{bad:{}}});
 mem.setItem(a.key,invalid);
 const b=P.create(boot,mem);
 const recovered=b.open();assert.ok(recovered.notice);assert.deepEqual(recovered.draft,JSON.parse(raw).draft);
 const edited=b.read(c);edited.candidate.name="recovered";b.save(edited,{});
 assert.deepEqual(JSON.parse(mem.getItem(a.key)).variants.bad,{});
 assert.equal(P.create(boot,mem).open().draft.candidate.name,"recovered");
 assert.throws(()=>b.save(edited,{bad:edited}),/同名/);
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
 a.save(next,{edited:next});
 const opened=P.create(b,mem).open();
 assert.deepEqual(opened.draft.electronics,next.electronics);
 assert.deepEqual(opened.variants.edited.electronics,next.electronics);
 assert.equal(S.cadOutlines(b,c4.candidate,c4.dimensions,next.electronics),null);
 assert.equal(S.cadOutlines(b,c4.candidate,c4.dimensions,c4.electronics),b.cad_outlines);
 assert.equal(S.cadOutlines(b,c4.candidate,{...c4.dimensions,gap:50,left_rotation:-25,right_rotation:40},c4.electronics),b.cad_outlines);
 assert.equal(S.cadOutlines(b,c4.candidate,{...c4.dimensions,key:13},c4.electronics),null);
 assert.equal(S.cadOutlines(b,c4.candidate,{...c4.dimensions,wall:2.1},c4.electronics),null);
 const legacyWall=structuredClone(c4);delete legacyWall.dimensions.wall;delete legacyWall.dimensions.left_rotation;delete legacyWall.dimensions.right_rotation;
 assert.equal(a.read(legacyWall).dimensions.wall,c4.dimensions.wall);
 assert.equal(a.read(legacyWall).dimensions.left_rotation,0);assert.equal(a.read(legacyWall).dimensions.right_rotation,0);
 assert.deepEqual(a.read(c4.candidate,next).electronics,next.electronics);
 assert.throws(()=>a.read({...c4,electronics:null}));
 assert.throws(()=>a.read({...c4,electronics:{...c4.electronics,controller:{...c4.electronics.controller,header_gap:"2.5"}}}));
});

test("legacy shape without electronics uses the standard placement even on edited CAD pages",()=>{
 const edited=structuredClone(c.electronics);edited.controller.x-=2;
 const a=P.create({...boot,default_electronics:edited,standard_electronics:c.electronics},storage());
 const legacy=structuredClone(c);delete legacy.electronics;
 assert.deepEqual(a.open().draft.electronics,edited);
 assert.deepEqual(a.read(legacy).electronics,c.electronics);
 assert.deepEqual(a.read(legacy.candidate).electronics,edited);
});

test("independent left BMP uses local motion and survives save/reopen",()=>{
 const S=require("../scripts/shape-model.js"),trial=require("../design/left-bmp-preview.json");
 const mem=storage(),a=P.create(boot,mem),d=a.open().draft;
 d.electronics.left_controller=trial.left_controller;
 const moved=S.moveElectronics(d.electronics,"left_controller","left",1,2);
 d.electronics=S.turnElectronics(moved,"left_controller","left",[1,0],[0,1]);
 a.save(d,{});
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

test("legacy PALM migration preserves coordinates and drops obsolete cap settings",()=>{
 const old=structuredClone(c), b={...boot,compatible_revisions:["old"]};
 old.candidate.revision="old";old.palm_caps={left:"D",right:"D"};old.dimensions.palm=7;
 for(const p of old.candidate.parts.filter(p=>p.kind==="palm"))Object.assign(p,{cap:null,width:36,height:18.5});
 const mem=storage(),p=P.create(b,mem);const restored=p.read(old);
 for(const q of restored.candidate.parts.filter(p=>p.kind==="palm")){
  const prev=old.candidate.parts.find(p=>p.id===q.id);
  assert.deepEqual([q.x,q.y,q.angle],[prev.x,prev.y,prev.angle]);
  assert.deepEqual([q.cap,q.width,q.height],["1.5U",27.525,18]);
 }
 assert.ok(!Object.hasOwn(restored,"palm_caps")&&!Object.hasOwn(restored.dimensions,"palm"));
});

test("moving electronics grows the outline and disconnected placements warn",()=>{
 const S=require("../scripts/shape-model.js"), c=require("../design/keyboard-shape.json");
 const b={mirror_axis:95.25,pcb_edge_clearance:.5,battery_lid_web:2.25,electronics_spec:{mx_body_width_mm:15.6,usb_receptacle_overhang_mm:.08,battery_hatch_mm:[57,17],battery_opening_mm:[53,15.5],bmp_board_mm:[17.78,33,1.6]},default_electronics:c.electronics};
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
});

test("incompatible saved draft is preserved without overwrite",()=>{
 const mem=storage(),a=P.create(boot,mem),draft=structuredClone(c);draft.candidate.parts.pop();
 const raw=JSON.stringify({draft,variants:{}});mem.setItem(a.key,raw);
 const recovered=a.open();assert.ok(recovered.notice);assert.equal(recovered.draft.candidate.parts.length,45);
 assert.throws(()=>a.save(recovered.draft,{}));assert.equal(mem.getItem(a.key),raw);
 assert.ok(a.needsBackup());assert.equal(a.backup()[a.key],raw);
});

test("manual outline round trip preserves vertices and resets to automatic",()=>{
 const S=require("../scripts/shape-model.js"),mem=storage(),a=P.create(boot,mem);
 a.open();
 const edited={...c,outlines:{case:[[0,0],[100,0],[100,100],[0,100]]}};
 const draft=a.read(edited);
 a.save(draft,{});
 assert.deepEqual(P.create(boot,mem).open().draft.outlines,edited.outlines);
 assert.equal(a.read(c).outlines,undefined);
 for(const outlines of [{case:[[0,0],[100,100],[0,100],[100,0]]},{pcb:[[0,0],[1,0],[2,0]]},{case:[[0,0],[1,0],[0,null]]}])
   assert.throws(()=>a.read({...c,outlines}));
 const b={...boot,cad_outlines:{left:[[0,0]],right:[[1,0]]},default_outlines:edited.outlines};
 assert.equal(S.cadOutlines(b,c.candidate,c.dimensions,c.electronics,edited.outlines),b.cad_outlines);
 assert.equal(S.cadOutlines(b,c.candidate,c.dimensions,c.electronics,{}),null);
});

test("invalid legacy browser state can be exported unchanged",()=>{
 const mem=storage(),key="keyboard-shape-v1:"+c.candidate.revision;
 mem.setItem(key,"not json");const a=P.create(boot,mem),opened=a.open();
 assert.ok(opened.notice);assert.ok(a.needsBackup());assert.equal(a.backup()[key],"not json");
});

test("USB overlap is a posture warning, not a manufacturing dimension",()=>{
 const S=require("../scripts/shape-model.js");
 const model={d:{height:20},halves:[{side:"left",outline:[[0,0],[10,0],[10,10],[0,10]],rotation:0,dx:0,dy:0},{side:"right",outline:[[0,0],[10,0],[10,10],[0,10]],rotation:0,dx:15,dy:0}]};
 const access={side:"left",name:"usb",x:13,y:5,width:8,height:2,angle:0,z0:1,z1:3};
 assert.equal(S.postureWarnings(model,[access]).length,1);
 model.halves[1].dx=30;
 assert.equal(S.postureWarnings(model,[access]).length,0);
});

test("obsolete guide/group fields are consumed only at import",()=>{
 const a=P.create(boot,storage()),old=structuredClone(c);
 old.candidate.guides=[{side:"left",kind:"home",name:"old",x:0,y:0,radius:5}];
 old.candidate.parts[0].group="old";
 const {margin,...dims}=old.dimensions;
 old.dimensions={...dims,side:margin,front:margin,back:margin};
 assert.deepEqual(a.read(old),a.read(c));
});

test("unreadable legacy variants remain exportable after migration and reload",()=>{
 const mem=storage(),key="keyboard-designer-v2:"+c.candidate.revision;
 const raw=JSON.stringify({draft:c.candidate,variants:{invalid:{version:999}}});
 mem.setItem(key,raw);
 const a=P.create(boot,mem),opened=a.open();
 assert.ok(opened.notice.includes("読めない"));assert.ok(a.needsBackup());assert.equal(a.backup()[key],raw);
 const b=P.create(boot,mem);b.open();assert.ok(b.needsBackup());assert.equal(b.backup()[key],raw);
});

test("asymmetric active draft never hides or overwrites a healthy sibling",()=>{
 const mem=storage(),p=P.create(boot,mem),bad=structuredClone(c),good=structuredClone(c);
 delete bad.dimensions.margin;Object.assign(bad.dimensions,{side:4,front:5,back:4});
 good.candidate.name="usable";
 mem.setItem(p.key,JSON.stringify({draft:bad,variants:{ok:good,bad}}));
 const opened=p.open();assert.deepEqual(opened.variants.ok,good);assert.match(opened.notice,/外周余白/);
 assert.equal(Object.values(p.unreadable).length,2);
 assert.ok(Object.values(p.unreadable).every(v=>JSON.stringify(v)===JSON.stringify(bad)));
 p.save(good,opened.variants);const next=P.create(boot,mem);
 assert.deepEqual(next.open().draft,good);assert.deepEqual(next.unreadable,p.unreadable);
});
