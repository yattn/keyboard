/* Compare the actual editor outline with the planar CAD calculation. */
const fs = require("node:fs");
const S = require("../scripts/shape-model.js");
const html = fs.readFileSync("generated/pages/index.html", "utf8");
const boot = JSON.parse(html.match(/<script id="design-data" type="application\/json">([^]*?)<\/script>/)[1]);
const standard = boot.standard_shape;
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
      "x": -46.5
    },
    true
  ],
  [
    "outward",
    {},
    {
      "x": -49.5
    },
    true
  ],
  [
    "controller rotation",
    {
      "angle": 5
    },
    {},
    true
  ],
  [
    "controller reverse rotation",
    {
      "angle": -5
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
    "inside boundary",
    {},
    {
      "x": -60
    },
    true
  ],
  [
    "near printer limit",
    {},
    {
      "x": -61
    },
    true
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
      "y": 90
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
const results = cases.map(([name,controller,battery,valid]) => {
  const shape = structuredClone(standard);
  Object.assign(shape.electronics.controller, controller);
  Object.assign(shape.electronics.battery, battery);
  const model = S.previewModel({...boot,cad_outlines:null},shape.candidate,shape.dimensions,shape.electronics);
  return {name,valid,shape,warnings:model.warnings,halves:model.halves.map(h=>({
    side:h.side,outer:h.outline,inner:h.innerOutline
  }))};
});
process.stdout.write(JSON.stringify(results));
