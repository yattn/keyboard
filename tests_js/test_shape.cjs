const test = require("node:test");
const assert = require("node:assert/strict");
const S = require("../scripts/shape-model.js");
const Designer = require("../scripts/designer-model.js");
const { candidate: { parts }, dimensions } = require("../design/keyboard-shape.json");
const axis = 95.25; // same mirror coordinate as the standard design
const layout = (parts, dims) => S.layout(parts, dims, axis);

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, a + " ≠ " + b);

test("rounded outlines keep the part footprints and the requested outside dimensions", () => {
  const before = JSON.stringify(parts);
  const model = layout(parts, dimensions);
  const expanded = layout(parts, { ...dimensions, margin: dimensions.margin+4 });
  for (const [i, half] of model.halves.entries()) {
    const vertices = half.members.flatMap(p => p.kind === "ball"
      ? S.circle(p.x, p.y, p.width / 2) : Designer.corners(p));
    assert.ok(half.outline.length > 4);
    for (const [j, [x, y]] of half.outline.entries()) {
      const [u, v] = half.outline[(j + 1) % half.outline.length];
      assert.ok(vertices.every(([a, b]) => (u - x) * (b - y) - (v - y) * (a - x) >= -1e-8));
    }
    close(expanded.halves[i].width - half.width, 8);
    close(expanded.halves[i].depth - half.depth, 8);
    close(expanded.halves[i].y0, half.y0-4);
  }
  const [left, right] = expanded.halves;
  close(right.x0 + right.dx - (left.x1 + left.dx), dimensions.gap);
  assert.equal(JSON.stringify(parts), before);
});

test("dimension validation rejects invalid numbers", () => {
  assert.throws(() => S.dimensions({ ...dimensions, height: Infinity }));
  assert.throws(() => S.dimensions({ ...dimensions, height: "28" }));
  const { exposure, ...incomplete } = dimensions;
  assert.throws(() => S.dimensions(incomplete));
  assert.throws(() => S.dimensions({ ...dimensions, exposure: null }));
  assert.throws(() => S.dimensions({ ...dimensions, side:dimensions.margin,front: dimensions.margin+1,back:dimensions.margin }));
  assert.throws(() => S.dimensions({ ...dimensions, exposure: 41 }));
  const {margin,...legacy}=dimensions;
  assert.deepEqual(S.dimensions({...legacy,side:margin,front:margin,back:margin}),S.dimensions(dimensions));
});

test("ball clearance and the opening through the plate use the full sphere", () => {
  const m = layout(parts, { ...dimensions, height: 28, exposure: 16 });
  assert.equal(m.exposure, 16);
  assert.equal(m.ballBottom, 4);
  assert.equal(m.ballAboveKeys, 4);
  const r = m.ball.diameter / 2;
  const center = m.ballBottom + r;
  close(S.ballOpening(m, m.d.height - 1.6, m.d.height),
    Math.sqrt(r ** 2 - (m.d.height - 1.6 - center) ** 2) + .45);
  assert.throws(() => layout(parts, { ...dimensions, exposure: 55 }));
  assert.equal(layout(parts, { ...dimensions, height: 12, exposure: 4 }).ballBottom, -24);
  assert.equal(layout(parts.filter(p => p.kind !== "ball"), dimensions).ballBottom, null);
});

test("desktop posture outside UI range does not reject manufacture or overflow the preview",()=>{
  const out={...dimensions,gap:Number.MAX_VALUE,right_rotation:450};
  assert.deepEqual(S.dimensions(out),out);
  const [left,right]=layout(parts,out).halves;
  const xs=h=>h.outline.map(p=>S.worldPoint(h,...p)[0]);
  close(Math.min(...xs(right))-Math.max(...xs(left)),S.spec.gap[1]);
  assert.equal(right.rotation,90);
});
test("incomplete split layout is rejected",()=>assert.throws(()=>layout(parts.filter(p=>p.side==="right"),dimensions)));

test("standard design preview uses the agreed geometry and dimensions", () => {
  const c = require("../design/keyboard-shape.json");
  const m = layout(c.candidate.parts, c.dimensions);
  assert.equal(m.d.height, dimensions.height);
  assert.equal(m.exposure, dimensions.exposure);
  close(m.ballBottom, c.dimensions.height + c.dimensions.exposure - m.ball.diameter);
  assert.equal(m.ballAboveKeys, dimensions.exposure-dimensions.key);
  assert.deepEqual(m.ball,c.candidate.parts.find(p=>p.kind==="ball"));
  assert.equal(Designer.conflicts(c.candidate.parts).length, 0);
});


test("case outlines are exact mirrors even for asymmetric part placement", () => {
  const c = require("../design/keyboard-shape.json");
  // Deliberately extend the left-only key and right ball in different directions.
  const asymmetric = c.candidate.parts.map(p => p.id === "L_T0"
    ? { ...p, y: p.y + 35 } : p.id === "R_BALL"
    ? { ...p, x: p.x + 5, width: 55, height: 55 } : p);
  const before = JSON.stringify(asymmetric);
  for (const members of [c.candidate.parts, asymmetric]) {
    for (const d of [c.dimensions, { ...c.dimensions, margin: 7 }]) {
      const [l, r] = layout(members, d).halves;
      close(l.width, r.width);
      close(l.depth, r.depth);
      close(l.y0, r.y0);
      close(l.y1, r.y1);
      assert.deepEqual(r.outline, l.outline.slice().reverse().map(([x,y]) => [axis-x,y]));
      const center = (l.x1 + l.dx + r.x0 + r.dx) / 2;
      for (const [i, [x,y]] of l.outline.entries()) {
        const [rx,ry] = r.outline[r.outline.length - i - 1];
        close(x + l.dx + rx + r.dx, 2 * center);
        close(y, ry);
      }
      for (const half of [l,r]) {
        for (const p of half.members) {
          const points = p.kind === "ball" ? S.circle(p.x,p.y,p.width/2) : Designer.corners(p);
          for (const [i,[x,y]] of half.outline.entries()) {
            const [u,v] = half.outline[(i+1)%half.outline.length];
            assert.ok(points.every(([a,b]) => (u-x)*(b-y)-(v-y)*(a-x) >= -1e-8));
          }
        }
      }
      assert.equal(l.members.filter(p => p.kind === "ball").length, 0);
      assert.equal(r.members.filter(p => p.kind === "ball").length, 1);
    }
  }
  assert.equal(JSON.stringify(asymmetric), before);
});

test("C4 PALM uses the common keytop and catalog 1.5U footprint", () => {
  const c = require("../design/keyboard-shape.json");
  const m = layout(c.candidate.parts, c.dimensions);
  assert.equal(m.d.key, c.dimensions.key);
  close(m.ballBottom, c.dimensions.height + c.dimensions.exposure - m.ball.diameter);
  assert.equal(Designer.conflicts(c.candidate.parts).length, 0);
  for (const p of c.candidate.parts.filter(p=>p.kind==="palm")) {
    assert.deepEqual([p.cap,p.width,p.height],["1.5U",27.525,18]);
    assert.ok(Designer.keys(p));
  }
  assert.ok(!Object.hasOwn(m.d,"palm")&&!Object.hasOwn(c,"palm_caps"));
});

test("posture transforms preserve manufacturing dimensions and horizontal separation",()=>{
 const before=JSON.stringify(parts),a=layout(parts,dimensions),b=layout(parts,{...dimensions,left_rotation:-25,right_rotation:40});
 for(const [i,h] of b.halves.entries()){
   assert.deepEqual(h.outline,a.halves[i].outline);
   assert.equal(h.width,a.halves[i].width);assert.equal(h.depth,a.halves[i].depth);
   const [x,y]=S.worldPoint(h,10,20),[u,v]=S.localVector(h,x-h.dx,y-h.dy);
   close(u,10);close(v,20);
 }
 const ranges=b.halves.map(h=>h.outline.map(([x,y])=>S.worldPoint(h,x,y)[0]));
 close(Math.min(...ranges[1])-Math.max(...ranges[0]),dimensions.gap);
 assert.equal(JSON.stringify(parts),before);
});
