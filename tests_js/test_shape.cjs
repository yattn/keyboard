const test = require("node:test");
const assert = require("node:assert/strict");
const S = require("../scripts/shape-model.js");
const Designer = require("../scripts/designer-model.js");
const { parts } = require("../trials/orbit40-B.json");
const axis = 95.25; // same mirror coordinate as the trial fixtures
const layout = (parts, dims) => S.layout(parts, dims, axis);

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, a + " ≠ " + b);

test("rounded outlines keep the part footprints and the requested outside dimensions", () => {
  const before = JSON.stringify(parts);
  const model = layout(parts, S.defaults);
  const expanded = layout(parts, { ...S.defaults, side: 8, front: 10 });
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
  const m = layout(parts, S.defaults);
  assert.equal(m.exposure, 16);
  assert.equal(m.ballBottom, 4);
  assert.equal(m.ballAboveKeys, 4);
  const r = m.ball.diameter / 2;
  const center = m.ballBottom + r;
  close(S.ballOpening(m, m.d.height - 1.6, m.d.height),
    Math.sqrt(r ** 2 - (m.d.height - 1.6 - center) ** 2) + .45);
  assert.equal(layout(parts, { ...S.defaults, exposure: 55 }).exposure, 40);
  assert.equal(layout(parts, { ...S.defaults, height: 12, exposure: 4 }).ballBottom, -24);
  assert.equal(layout(parts.filter(p => p.kind !== "ball"), S.defaults).ballBottom, null);
});

test("a one-sided layout fits from its own outline", () => {
  const rightOnly = parts.filter(part => part.side === "right");
  const model = layout(rightOnly, S.defaults);
  assert.equal(model.halves.length, 1);
  assert.equal(model.halves[0].side, "right");
  assert.equal(model.halves[0].x0 + model.halves[0].dx, 0);
  assert.equal(model.ballBottom, 4);
});


test("balanced C preview uses the agreed geometry and dimensions", () => {
  const c = require("../trials/balanced-C.json");
  const m = layout(c.candidate.parts, c.dimensions);
  assert.equal(m.d.height, 20);
  assert.equal(m.exposure, 25);
  assert.equal(m.ballBottom, 5);
  assert.equal(m.ballAboveKeys, 13);
  assert.equal(m.ball.x, 27.35);
  assert.equal(m.ball.y, 89.4);
  assert.equal(Designer.conflicts(c.candidate.parts).length, 0);
});


test("case outlines are exact mirrors even for asymmetric part placement", () => {
  const c = require("../trials/balanced-C.json");
  // Deliberately extend the left-only key and right ball in different directions.
  const asymmetric = c.candidate.parts.map(p => p.id === "L_T0"
    ? { ...p, y: p.y + 35 } : p.id === "R_BALL"
    ? { ...p, x: p.x + 5, width: 55, height: 55 } : p);
  const before = JSON.stringify(asymmetric);
  for (const members of [c.candidate.parts, asymmetric]) {
    for (const d of [c.dimensions, { ...c.dimensions, side: 7, front: 9, back: 2 }]) {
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

test("PALM presets change the contact plane around its center in local coordinates", () => {
  const c = require("../trials/balanced-C.json");
  const flat = S.layout(c.candidate.parts, c.dimensions, axis, "A");
  const defaultModel = layout(c.candidate.parts, c.dimensions);
  for (const [preset, angle] of [["A", 0], ["B", 5], ["C", 10], ["D", 15]]) {
    const model = S.layout(c.candidate.parts, c.dimensions, axis, preset);
    assert.deepEqual(model.halves, flat.halves);
    assert.equal(model.ball, flat.ball);
    const [left, right] = model.halves;
    const l = left.members.find(part => part.kind === "palm");
    const r = right.members.find(part => part.kind === "palm");
    const center = (left.x1 + left.dx + right.x0 + right.dx) / 2;
    const [ll, rr] = [l, r].map(p => model.palms.get(p.id));
    const depth = l.height * ll.scale;
    close(ll.heightAt(0), c.dimensions.palm);
    close(Math.atan2(ll.heightAt(-depth / 2) - ll.frontHeight, depth), S.radians(angle));
    if (preset === "D") close(defaultModel.palms.get(l.id).frontHeight, ll.frontHeight);
    const toScene = (part, half, x, y) => {
      const a = S.radians(part.angle);
      return [half.dx + part.x + x * Math.cos(a) - y * Math.sin(a),
        part.y + x * Math.sin(a) + y * Math.cos(a)];
    };
    const [lx, ly] = toScene(l, left, 6, -depth / 2);
    const [rx, ry] = toScene(r, right, -6, -depth / 2);
    close(lx + rx, 2 * center);
    close(ly, ry);
    close(ll.heightAt(-depth / 2), rr.heightAt(-depth / 2));
  }
});

test("a low PALM surface crosses the plate on a one-sided layout", () => {
  const left = parts.filter(part => part.side === "left");
  const flat = S.layout(left, { palm: 0 }, axis, "A");
  const steep = S.layout(left, { palm: 0 }, axis, "D");
  assert.equal(flat.palms.size, 1);
  assert.equal(flat.palms.get("L_PALM").frontHeight, 0);
  assert.ok(steep.palms.get("L_PALM").frontHeight < 0);
  assert.deepEqual(flat.halves, steep.halves);
});

test("PALM preset storage accepts the legacy default and rejects ambiguous values", () => {
  assert.equal(S.readPalmPreset(), "A");
  for (const id of ["A", "B", "C", "D"]) assert.equal(S.readPalmPreset({ left: id, right: id }), id);
  for (const bad of [null, [], "D", { left: "C" }, { left: "B", right: "D" },
    { left: "E", right: "E" }, { left: "toString", right: "toString" }]) {
    assert.throws(() => S.readPalmPreset(bad), /PALM/);
  }
});

test("D36 screens the reference MX envelope through the full stroke", () => {
  const c = require("../trials/balanced-C.json");
  const rest = S.layout(c.candidate.parts, c.dimensions, axis, "D");
  const pressed = S.layout(c.candidate.parts, c.dimensions, axis, "D", true);
  const s = rest.palms.get("L_PALM");
  assert.equal(rest.palmTravel, 0);
  assert.equal(pressed.palmTravel, 4);
  assert.deepEqual(rest.halves, pressed.halves);
  assert.deepEqual(s.fit, pressed.palms.get("L_PALM").fit);
  assert.deepEqual(s.fit, rest.palms.get("R_PALM").fit);
  assert.ok(s.fit.stemClearance < 0 && s.fit.housingClearance < 0 && s.fit.plateClearance < 0);
  close(s.fit.plateClearance, 7 - 18.5 * .955 / 2 * Math.tan(S.radians(15)) - 1.5 - 4);
  assert.ok(s.fit.minimumHeight > 14 && s.fit.minimumHeight < 15);
  const raised = S.layout(c.candidate.parts, { ...c.dimensions, palm: 15 }, axis, "D");
  assert.ok(raised.palms.get("L_PALM").fit.housingClearance > 0);
  close(raised.palms.get("L_PALM").fit.minimumHeight, s.fit.minimumHeight);
  const flush = S.layout(c.candidate.parts, { ...c.dimensions, palm: 0 }, axis, "D");
  close(flush.palms.get("L_PALM").fit.minimumHeight, s.fit.minimumHeight);
  const shallow = S.layout(c.candidate.parts, { ...c.dimensions, height: 12 }, axis, "D");
  close(shallow.palms.get("L_PALM").fit.pinClearance, 1.2);
});

 test("C4 PALM clears the reference roof through the full stroke", () => {
  const c = require("../trials/fan-C4.json");
  const rest = S.layout(c.candidate.parts, c.dimensions, axis, c.palm_caps.left);
  const pressed = S.layout(c.candidate.parts, c.dimensions, axis, c.palm_caps.left, true);
  assert.equal(Designer.conflicts(c.candidate.parts).length, 0);
  assert.equal(rest.ballBottom, 5);
  for (const id of ["L_PALM", "R_PALM"]) {
    const fit = rest.palms.get(id).fit;
    assert.deepEqual(fit, pressed.palms.get(id).fit);
    close(fit.housingClearance, 14.5 - 1.5 - 4 - 6.6 - 7.8 * Math.tan(S.radians(10)));
    assert.ok(fit.stemClearance > 2 && fit.housingClearance > 1 && fit.plateClearance > 0);
  }
 });
