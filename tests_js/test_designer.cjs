const test=require("node:test"),assert=require("node:assert/strict");
const M=require("../scripts/designer-model.js");
const base=require("../design/keyboard-shape.json").candidate,axis=95.25;
const cat={keycaps:{"1U":[18,18],"1.5U":[27.525,18],"2U":[37.05,18]}};
const check=d=>M.shapeCheck(d,base,cat,axis);
test("paired movement and rotation preserve the fixed layout",()=>{
 const d=M.clone(base),p=d.parts[0],q=M.counterpart(d.parts,p);
 M.move(d.parts,[p.id],5,3);p.angle=20;M.sync(d.parts,[p.id],axis,p.side);
 assert.equal(q.x,M.round(axis-p.x));assert.equal(q.y,p.y);assert.equal(q.angle,-20);
 check(d);
});
test("geometry and rotated group",()=>{
 const a={id:"a",kind:"key",x:0,y:0,width:18,height:18,angle:0,side:"left"};
 const b={...a,id:"b",x:17},ps=[a,b];
 assert.equal(M.conflicts(ps).length,1);b.x=20;assert.equal(M.conflicts(ps).length,0);
 M.rotate(ps,[a.id,b.id],90);assert.deepEqual([a.x,a.y,b.x,b.y],[10,-10,10,10]);
 M.stretch(ps,[a.id,b.id],1,2);assert.equal(b.y-a.y,40);
 M.distribute(ps,[a.id,b.id],"y",19.05);assert.equal(b.y-a.y,19.05);
});
test("mirror of both selected uses active side",()=>{
 const d=M.clone(base),a=d.parts[0],b=M.counterpart(d.parts,a);
 a.x=20;b.x=4;M.sync(d.parts,[a.id,b.id],axis,a.side);assert.equal(b.x,75.25);
 check(d);
});
test("fixed layout rejects topology and mirror violations",()=>{
 check(M.clone(base));
 for(const edit of [
 d=>d.parts.pop(),
 d=>d.parts.push({...d.parts[0],id:"extra"}),
 d=>d.parts[0].pair=null,
 d=>d.parts[0].row=99,
 d=>d.parts[0].width=19,
 d=>d.parts[0].y+=.1,
 d=>d.parts.find(p=>p.kind==="ball").diameter=34,
 d=>d.parts.find(p=>p.kind==="ball").x=-100,
 d=>{const p=d.parts.find(p=>p.kind==="palm");p.cap="1U";p.width=18}
 ]){const d=M.clone(base);edit(d);assert.throws(()=>check(d));}
});
test("legacy thumb pairs repair without moving parts",()=>{
 const old={L_T0:"_T0",L_T1:"_T1",L_T2:null,R_T0:"_T0",R_T1:"_T1"};
 const ps=Object.entries(old).map(([id,pair],i)=>({id,pair,kind:"thumb",x:i*20,y:92}));
 const xy=ps.map(p=>[p.x,p.y]);
 assert.equal(M.repairLegacyThumbPairs(ps),true);
 assert.equal(ps[0].pair,null);
 assert.equal(M.counterpart(ps,ps[2]).id,"R_T0");
 assert.deepEqual(ps.map(p=>[p.x,p.y]),xy);
 assert.equal(M.repairLegacyThumbPairs(ps),false);
 const custom=Object.entries(old).map(([id,pair])=>({id,pair,kind:"thumb"}));
 custom[0].pair=custom[3].pair="custom";
 const before=M.clone(custom);
 assert.equal(M.repairLegacyThumbPairs(custom),false);
 assert.deepEqual(custom,before);
});


test("catalog revision migration preserves geometry",()=>{
 const old=M.clone(base);old.revision="old";
 old.view.gap=65;old.parts.forEach(p=>Object.assign(p,{radius:0,direction:0}));
 const out=M.upgradeRevision(old,base,cat,["old"],axis);
 assert.equal(out.revision,base.revision);assert.equal(old.revision,"old");
 assert.deepEqual(out.parts,old.parts.map(({radius,direction,...p})=>p));
 assert.ok(!Object.hasOwn(out.view,"gap"));
 assert.throws(()=>M.upgradeRevision(old,base,cat,[],axis));
});

test("fixed topology is enforced even with a corrupted baseline",()=>{
 const d=M.clone(base);const pair=d.parts[0].pair;d.parts=d.parts.filter(p=>p.pair!==pair);
 assert.throws(()=>M.shapeCheck(d,d,cat,axis));
});

test("same-side grid completeness cannot hide mismatched mirror rows",()=>{
 const d=M.clone(base),a=d.parts.find(p=>p.id==="R_C0_R1"),b=d.parts.find(p=>p.id==="R_C0_R2");
 [a.row,b.row]=[b.row,a.row];
 assert.throws(()=>M.shapeCheck(d,d,cat,axis));
});

test("D-pad moves independently and migrates legacy layouts",()=>{
 const d=M.clone(base),p=d.parts.find(p=>p.kind==="dpad");
 assert.equal(p.side,"left");assert.equal(M.counterpart(d.parts,p),undefined);
 M.move(d.parts,[p.id],1,0);M.rotate(d.parts,[p.id],15);check(d);
 assert.equal(M.conflicts(d.parts).length,0);
 p.width++;assert.throws(()=>check(d));
 const old=M.clone(base);old.revision="old";old.parts=old.parts.filter(p=>p.kind!=="dpad");
 assert.deepEqual(M.upgradeRevision(old,base,cat,["old"],axis).parts,base.parts);
});
