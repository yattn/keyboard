const test = require("node:test");
const assert = require("node:assert/strict");
const S = require("../scripts/shape-model.js");
const Designer = require("../scripts/designer-model.js");
const { parts } = require("../trials/orbit40-B.json");

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, a + " ≠ " + b);

test("rounded outlines keep the part footprints and the requested outside dimensions", () => {
  const before = JSON.stringify(parts);
  const model = S.layout(parts, S.defaults);
  const expanded = S.layout(parts, { ...S.defaults, side: 8, front: 10 });
  for (const [i, half] of model.halves.entries()) {
    const vertices = half.members.flatMap(p => p.kind === "ball"
      ? S.circle(p.x, p.y, p.width / 2) : Designer.corners(p));
    assert.ok(half.outline.length > 4);
    for (const [j, [x, y]] of half.outline.entries()) {
      const [u, v] = half.outline[(j + 1) % half.outline.length];
      assert.ok(vertices.every(([a, b]) => (u - x) * (b - y) - (v - y) * (a - x) >= -1e-8));
    }
    close(expanded.halves[i].width - half.width, 8);
    close(expanded.halves[i].depth - half.depth, 6);
    close(expanded.halves[i].y0, half.y0);
  }
  const [left, right] = expanded.halves;
  close(right.x0 + right.dx - (left.x1 + left.dx), 35);
  assert.equal(JSON.stringify(parts), before);
});

test("combined depth keeps the imported front/back offset when possible", () => {
  const before = { ...S.defaults, front: 8, back: 4 };
  const deeper = S.setDepth(before, 18);
  assert.deepEqual([deeper.front, deeper.back], [11, 7]);
  const shallower = S.setDepth(before, 3);
  assert.deepEqual([shallower.front, shallower.back], [2, 1]);
  assert.deepEqual([before.front, before.back], [8, 4]);
  assert.throws(() => S.dimensions({ height: Infinity }));
  assert.throws(() => S.dimensions({ height: "28" }));
});

test("ball clearance and the opening through the plate use the full sphere", () => {
  const m = S.layout(parts, S.defaults);
  assert.equal(m.exposure, 16);
  assert.equal(m.ballBottom, 4);
  assert.equal(m.ballAboveKeys, 4);
  const r = m.ball.diameter / 2;
  const center = m.ballBottom + r;
  close(S.ballOpening(m, m.d.height - 1.6, m.d.height),
    Math.sqrt(r ** 2 - (m.d.height - 1.6 - center) ** 2) + .45);
  assert.equal(S.layout(parts, { ...S.defaults, exposure: 55 }).exposure, 40);
  assert.equal(S.layout(parts, { ...S.defaults, height: 12, exposure: 4 }).ballBottom, -24);
  assert.equal(S.layout(parts.filter(p => p.kind !== "ball"), S.defaults).ballBottom, null);
});

test("a one-sided layout fits from its own outline", () => {
  const rightOnly = parts.filter(part => part.side === "right");
  const model = S.layout(rightOnly, S.defaults);
  assert.equal(model.halves.length, 1);
  assert.equal(model.halves[0].side, "right");
  assert.equal(model.halves[0].x0 + model.halves[0].dx, 0);
  assert.equal(model.ballBottom, 4);
});


test("balanced C preview uses the agreed geometry and dimensions", () => {
  const c = require("../trials/balanced-C.json");
  const m = S.layout(c.candidate.parts, c.dimensions);
  assert.equal(m.d.height, 20);
  assert.equal(m.exposure, 25);
  assert.equal(m.ballBottom, 5);
  assert.equal(m.ballAboveKeys, 13);
  assert.equal(m.ball.x, 27.35);
  assert.equal(m.ball.y, 89.4);
  assert.equal(Designer.conflicts(c.candidate.parts).length, 0);
});
