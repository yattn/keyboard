/* Compare the actual editor outline with the planar CAD calculation. */
const fs = require("node:fs");
const S = require("../scripts/shape-model.js");
const html = fs.readFileSync("generated/pages/index.html", "utf8");
const boot = JSON.parse(html.match(/<script id="design-data" type="application\/json">([^]*?)<\/script>/)[1]);
const standard = require("../design/keyboard-shape.json");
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
      "angle": 185
    },
    {},
    true
  ],
  [
    "controller reverse rotation",
    {
      "angle": 175
    },
    {},
    true
  ],
  [
    "battery rotation",
    {},
    {
      "angle": 95
    },
    true
  ],
  [
    "disconnected battery",
    {},
    {
      "x": -60
    },
    false
  ],
  [
    "disconnected battery further out",
    {},
    {
      "x": -61
    },
    false
  ],
  [
    "outside boundary",
    {},
    {
      "x": -65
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
      "y": 52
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
cases.push(["narrow margin", {}, {}, true, 3],
           ["wide margin", {}, {}, true, 7],
           ["edited PALM", {}, {}, true, null, 2]);
const results = cases.map(([name,controller,battery,valid,margin,palmShift]) => {
  const shape = structuredClone(standard);
  if (margin != null) for (const key of ["side","front","back"]) shape.dimensions[key] = margin;
  if (palmShift) for (const p of shape.candidate.parts) if (p.kind === "palm") p.y += palmShift;
  Object.assign(shape.electronics.controller, controller);
  Object.assign(shape.electronics.battery, battery);
  const model = S.previewModel({...boot,cad_outlines:null},shape.candidate,shape.dimensions,shape.electronics);
  return {name,valid,shape,warnings:model.warnings,halves:model.halves.map(h=>({
    side:h.side,outer:h.outline,inner:h.innerOutline
  }))};
});
process.stdout.write(JSON.stringify(results));
