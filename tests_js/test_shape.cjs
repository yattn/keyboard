const test=require("node:test"),assert=require("node:assert/strict"),S=require("../scripts/shape-model.js");
const parts=require("../trials/orbit40-B.json").parts;
test("envelope dimensions preserve source layout",()=>{
 const before=JSON.stringify(parts),m=S.layout(parts,S.defaults);
 assert.equal(m.exposure,16);assert.equal(m.ballBottom,4);assert.equal(m.ballAboveKeys,4);
 const n=S.layout(parts,{...S.defaults,side:8,front:10});
 assert.equal(n.halves[0].width-m.halves[0].width,8);
 assert.equal(n.halves[0].depth-m.halves[0].depth,6);
 assert.equal(n.halves[1].x0+n.halves[1].dx-(n.halves[0].x1+n.halves[0].dx),35);
 assert.equal(JSON.stringify(parts),before);
});
test("ball exposure is bounded by diameter and bottom penetration is visible",()=>{
 assert.equal(S.layout(parts,{...S.defaults,exposure:55}).exposure,40);
 assert.equal(S.layout(parts,{...S.defaults,height:12,exposure:4}).ballBottom,-24);
 assert.throws(()=>S.dimensions({height:Infinity}));
});
test("mesh is finite and half mode works",()=>{
 const both=S.mesh(parts,S.defaults,"both"),left=S.mesh(parts,S.defaults,"left"),right=S.mesh(parts,S.defaults,"right");
 assert.equal(both.faces.length,left.faces.length+right.faces.length);
 assert(both.faces.every(f=>f.v.every(p=>p.every(Number.isFinite))));
});
