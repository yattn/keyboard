const test=require("node:test"),assert=require("node:assert/strict");
const M=require("../scripts/designer-model.js");
const cat={keycaps:{"1U":[18,18],"1.5U":[27.525,18],"2U":[37.05,18]},ball_diameters_mm:[19,34]};
test("paired addition, mirror, rotation and removal",()=>{
 const ps=[],p=M.add(ps,"left","key",10,20,cat,true,95.25);
 const q=M.counterpart(ps,p);assert.equal(q.x,85.25);
 M.move(ps,[p.id],5,3);p.angle=20;M.sync(ps,[p.id],95.25,"left");
 assert.deepEqual([q.x,q.y,q.angle],[80.25,23,-20]);
 assert.equal(M.remove(ps,[p.id],true).length,0);
 assert.equal(M.remove(ps,[p.id],false)[0].pair,null);
});
test("ball stays unpaired and catalog default",()=>{
 const ps=[],p=M.add(ps,"right","ball",0,0,cat,true,95.25);
 assert.equal(ps.length,1);assert.equal(p.diameter,19);
 assert.throws(()=>M.add(ps,"right","ball",0,0,cat,true,95.25));
});
test("geometry and rotated group",()=>{
 const ps=[],a=M.add(ps,"left","key",0,0,cat,false,95.25),b=M.add(ps,"left","key",17,0,cat,false,95.25);
 assert.equal(M.conflicts(ps).length,1);b.x=20;
 assert.equal(M.conflicts(ps).length,0);
 M.rotate(ps,[a.id,b.id],90);
 assert.deepEqual([a.x,a.y,b.x,b.y],[10,-10,10,10]);
 M.stretch(ps,[a.id,b.id],1,2);assert.equal(b.y-a.y,40);
 M.distribute(ps,[a.id,b.id],"y",19.05);assert.equal(b.y-a.y,19.05);
});
test("mirror of both selected uses active side",()=>{
 const ps=[],a=M.add(ps,"left","thumb",5,7,cat,true,95.25),b=M.counterpart(ps,a);
 a.x=20;b.x=4;M.sync(ps,[a.id,b.id],95.25,"left");assert.equal(b.x,75.25);
});
test("candidate structural validation",()=>{
 const ps=[];M.add(ps,"left","key",0,0,cat,true,95.25);
 const d={version:2,revision:"r",name:"test",parts:ps,guides:[],view:{px_per_mm:3.78,zoom:1}};
 assert.equal(M.shapeCheck(d,d,cat),d);d.parts[0].width=19;
 assert.throws(()=>M.shapeCheck(d,d,cat));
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

test("ball holder follows diameter both ways and honors explicit width",()=>{
 const catalog={ball_diameters_mm:[19,25,34,36,55]};
 const p={diameter:19,width:24,height:24};
 Object.assign(p,M.ballDimensions(p,{diameter:55},catalog));
 assert.deepEqual(p,{diameter:55,width:60,height:60});
 Object.assign(p,M.ballDimensions(p,{diameter:19},catalog));
 assert.deepEqual(p,{diameter:19,width:24,height:24});
 Object.assign(p,M.ballDimensions(p,{width:28},catalog));
 assert.equal(M.ballDimensions(p,{diameter:34},catalog).width,43);
 assert.deepEqual(M.ballDimensions(p,{diameter:34,width:40},catalog),{diameter:34,width:40,height:40});
 assert.throws(()=>M.ballDimensions(p,{diameter:34,width:20},catalog));
 assert.throws(()=>M.ballDimensions(p,{diameter:19.5},catalog));
 assert.deepEqual(M.ballDimensions(p,{x:10},catalog),p);
});

test("additive catalog revision migration preserves geometry",()=>{
 const ps=[];M.add(ps,"left","key",0,0,cat,true,95.25);
 const old={version:2,revision:"old",name:"test",parts:ps,guides:[],view:{px_per_mm:3.78,zoom:1}};
 const base={revision:"new"};
 old.view.gap=65;old.parts.forEach(p=>Object.assign(p,{radius:0,direction:0}));
 const out=M.upgradeRevision(old,base,cat,["old"]);
 assert.equal(out.revision,"new");assert.equal(old.revision,"old");
 assert.deepEqual(out.parts,old.parts.map(({radius,direction,...p})=>p));
 assert.ok(!Object.hasOwn(out.view,"gap"));
 assert.throws(()=>M.upgradeRevision(old,base,cat,[]));
});

test("PALM addition is a standard fixed 1.5U MX key",()=>{
 const parts=[],p=M.add(parts,"left","palm",8,83.5,cat,true,95.25);
 for(const q of parts)assert.deepEqual([q.cap,q.width,q.height],["1.5U",27.525,18]);
 assert.ok(M.keys(p));
 const d={version:2,revision:"r",name:"test",parts,guides:[],view:{px_per_mm:3.78,zoom:1}};
 M.shapeCheck(d,d,cat);
 p.cap="1U";p.width=18;
 assert.throws(()=>M.shapeCheck(d,d,cat),/1.5U/);
});
