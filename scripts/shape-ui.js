"use strict";

const $ = id => document.getElementById(id);
const boot = JSON.parse($("boot").textContent);
const S = ShapeModel;
const M = DesignerModel;
const views = ["iso", "top", "front", "right"];
const project = ShapeState.create(boot);
const loaded = project.open();
const variants = loaded.variants;
const defaultDimensions = S.dimensions(boot.default_dimensions);
const defaultPalm = S.readPalmPreset(boot.default_palm_caps);
const storageKey = project.key;
const canvas = $("scene");
const plan = $("plan");
const fields = new Map();
let source = "C", candidate = loaded.draft.candidate;
let palmPreset = S.readPalmPreset(loaded.draft.palm_caps), palmPressed = false;
let dims = loaded.draft.dimensions, electronics = loaded.draft.electronics, focus = "both", section = false, previousAxis;
let viewer, gpu = false, model, conflicts, saveTimer, drawFrame = 0;
let cadLoading, cadFailed = false, internals = false;

const note = text => { $("notice").textContent = text; };
const mm = n => n.toFixed(1);
const signed = n => (n > 0 ? "+" : "") + mm(n) + " mm";

function validate(data) {
  return M.upgradeRevision(data, boot.initial, boot.catalog, boot.compatible);
}

function readShape(data) {
  const next=project.read(data,output());
  return {candidate:next.candidate,dimensions:next.dimensions,electronics:next.electronics,palmPreset:S.readPalmPreset(next.palm_caps)};
}
function showImported(data) {
  const option=$("source").querySelector('[value="imported"]');
  option.hidden=false;
  option.textContent=data.name;
}
function restore() {
  for(const name of Object.keys(variants).sort())$("source").add(new Option("保存案: "+name,"v:"+name));
  if(JSON.stringify(loaded.draft)!==JSON.stringify(project.defaults)){
    source="imported";
    showImported(candidate);
  }
  $("source").value=source;
  if(loaded.notice)note(loaded.notice);
}
function output() {
  return project.shape(candidate,dims,palmPreset,electronics);
}
function persist() {
  clearTimeout(saveTimer);
  saveTimer=undefined;
  try{project.save(output(),variants);return true}
  catch(error){note(error.message);return false}
}

function makeField(id, label, min, max, read, write, target) {
  const field = document.createElement("div");
  field.className = "field";
  const title = document.createElement("label");
  title.htmlFor = "value-" + id;
  title.textContent = label;
  const box = document.createElement("div");
  box.className = "number";
  const number = document.createElement("input");
  number.type = "number";
  number.id = "value-" + id;
  number.inputMode = "decimal";
  const units = document.createElement("span");
  units.className = "units";
  units.textContent = "mm";
  box.append(number, units);
  const slider = document.createElement("input");
  slider.type = "range";
  slider.id = "dim-" + id;
  slider.setAttribute("aria-label", label + "（mm）");
  for (const input of [number, slider]) {
    input.min = min;
    input.max = max;
    input.step = .5;
    input.addEventListener("input", () => {
      const value = input.valueAsNumber;
      if (!Number.isFinite(value) || value < min || value > max) return;
      dims = S.dimensions(write(dims, value));
      syncFields(input === number ? number : null);
      requestModel();
      clearTimeout(saveTimer);
      saveTimer = setTimeout(persist, 180);
    });
  }
  number.addEventListener("blur", () => syncFields());
  number.addEventListener("keydown", event => {
    if (event.key === "Enter") {
      syncFields();
      persist();
    }
  });
  slider.addEventListener("change", persist);
  field.append(title, box, slider);
  $(target).append(field);
  fields.set(id, { number, slider, read });
}

function syncFields(except) {
  for (const { number, slider, read } of fields.values()) {
    const n = Number(read(dims).toFixed(4));
    if (number !== except) number.value = n;
    slider.value = n;
  }
}

function configureFields() {
  const direct = (id, target) => {
    const [min, max, , label] = S.spec[id];
    makeField(id, label, min, max, d => d[id], (d, n) => ({ ...d, [id]: n }), target);
  };
  direct("height", "fields");
  const [sideMin, sideMax] = S.spec.side;
  makeField("width", "幅の余白", 2 * sideMin, 2 * sideMax, d => 2 * d.side,
    (d, value) => ({ ...d, side: value / 2 }), "fields");
  const [endMin, endMax] = S.spec.front;
  makeField("depth", "奥行きの余白", 2 * endMin, 2 * endMax, d => d.front + d.back, S.setDepth, "fields");
  for (const key of ["front", "back", "key", "palm", "exposure", "gap"]) direct(key, "advanced");
  for (const [id, cap] of Object.entries(S.palmPresets)) {
    $("palm-cap").add(new Option(id + " · " + cap.label + " (" + cap.angle + "°)", id));
  }
  syncFields();
}

function resetDimensions() {
  dims = { ...defaultDimensions };
  palmPreset = defaultPalm;
  palmPressed = false;
  syncFields();
}

function updateStats() {
  for (const side of ["left", "right"]) {
    $(side + "-width").closest("tr").hidden = !model.halves.some(half => half.side === side);
  }
  for (const half of model.halves) {
    const measures = [
      ["width", half.width, dims.side !== defaultDimensions.side],
      ["depth", half.depth, dims.front !== defaultDimensions.front || dims.back !== defaultDimensions.back],
      ["height", dims.height, dims.height !== defaultDimensions.height],
    ];
    for (const [name, value, edited] of measures) {
      const cell = $(half.side + "-" + name);
      cell.textContent = mm(value);
      cell.dataset.edited = edited;
    }
  }
  const { ball, exposure, ballBottom, ballAboveKeys } = model;
  $("ball-metrics").hidden = !ball || internals;
  $("legend").hidden = internals;
  $("cad-legend").hidden = !internals;
  $("legend").classList.toggle("section-legend", section);
  $("ball-legend").hidden = !ball || (focus === "left" && !section);
  if (ball) {
    const diameter = "Ø" + ball.diameter + " mm";
    $("ball-diameter").textContent = diameter;
    $("ball-label").textContent = diameter + " 球";
    $("ball-exposure").textContent = mm(exposure) + " mm";
    $("ball-clearance").textContent = signed(ballBottom);
    $("ball-above").textContent = signed(ballAboveKeys);
  }
  const warnings = [];
  if (ball && dims.exposure > ball.diameter) warnings.push(["球の露出は球径までに制限されます"]);
  if (ball && ballBottom < 0) warnings.push(["球がケース底面より下に出ます", "error"]);
  else if (ball && ballBottom < 5) warnings.push(["球底とケース底の差が5 mm未満です"]);
  const lowPalms = [...model.palms].filter(([, surface]) => surface.frontHeight < 0).map(([id]) => id);
  if (lowPalms.length) warnings.push(["PALMの接触面がプレートより下に入ります（" + lowPalms.join("、") + "）", "error"]);
  for (const [id, { fit }] of model.palms) {
    const problems = [];
    if (!fit.stemCovered) problems.push("ステムの幅");
    if (fit.stemClearance < 0) problems.push("静止時のステムと上面肉厚");
    if (fit.housingClearance < 0) problems.push("底打ち時のハウジング");
    if (fit.plateClearance < 0) problems.push("底打ち時のプレート");
    if (Math.min(fit.pcbClearance, fit.pinClearance) < 0) problems.push("PCB・端子とケース底");
    if (problems.length) warnings.push([id + "：参考MX形状と寸法不足（" + problems.join("、") + "）", "error"]);
  }
  $("palm-metrics").hidden = !model.palms.size || internals;
  const fits = [...model.palms.values()].map(s => s.fit);
  if (fits.length) {
    const min = key => Math.min(...fits.map(f => f[key]));
    $("palm-stem").textContent = signed(min("stemClearance"));
    $("palm-housing").textContent = signed(min("housingClearance"));
    $("palm-plate").textContent = signed(min("plateClearance"));
    $("palm-floor").textContent = signed(Math.min(min("pcbClearance"), min("pinClearance")));
    $("palm-min").textContent = mm(Math.max(...fits.map(f => f.minimumHeight))) + " mm";
    $("palm-stroke").textContent = mm(model.palmTravel) + " / " + mm(S.mx.travel) + " mm";
  }
  const [maxW, maxD, maxH] = boot.build_volume;
  if (model.halves.some(half => half.width > maxW || half.depth > maxD || dims.height > maxH)) {
    warnings.push(["ケース外形が造形範囲 " + boot.build_volume.join(" × ") + " mm を超えます"]);
  }
  if (conflicts) warnings.push(["元の2D配列に部品の重なりがあります"]);
  const list = $("warning");
  if (list.textContent !== warnings.map(([message]) => message).join("")) {
    list.replaceChildren(...warnings.map(([message, level]) => {
      const line = document.createElement("li");
      if (level) line.className = level;
      line.textContent = message;
      return line;
    }));
  }
}

function paintPlan() {
  if (!model) return;
  const width = plan.clientWidth, height = plan.clientHeight;
  if (!width || !height) return;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  plan.width = Math.round(width * ratio);
  plan.height = Math.round(height * ratio);
  const ctx = plan.getContext("2d");
  ctx.scale(ratio, ratio);
  const halves = model.halves.filter(half => focus === "both" || half.side === focus);
  const x0 = Math.min(...halves.map(h => h.x0 + h.dx)), x1 = Math.max(...halves.map(h => h.x1 + h.dx));
  const y0 = Math.min(...halves.map(h => h.y0)), y1 = Math.max(...halves.map(h => h.y1));
  const scale = Math.min((width - 48) / (x1 - x0), (height - 112) / (y1 - y0));
  ctx.translate((width - scale * (x0 + x1)) / 2, (height - scale * (y0 + y1)) / 2 + 12);
  ctx.scale(scale, scale);
  const draw = (points, color) => {
    ctx.beginPath();
    ctx.moveTo(...points[0]);
    for (const point of points.slice(1)) ctx.lineTo(...point);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  };
  for (const half of halves) {
    ctx.save();
    ctx.translate(half.dx, 0);
    draw(half.outline, "#414141");
    for (const part of half.members) {
      const points = part.kind === "ball" ? S.circle(part.x, part.y, part.diameter / 2)
        : M.corners({ ...part, width: part.width * .95, height: part.height * .95 });
      draw(points, { ball: "#009dff", palm: "#00e87c", thumb: "#b866ef" }[part.kind] ?? "#bfc2c7");
    }
    ctx.restore();
  }
}

function updatePreset(view) {
  for (const name of views) $(name).setAttribute("aria-pressed", String(name === view));
}

function updateControls() {
  $("palm-controls").hidden = !model.palms.size || internals;
  $("palm-cap").value = palmPreset;
  $("palm-pressed").setAttribute("aria-pressed", String(palmPressed));
  $("palm-pressed").textContent = palmPressed ? "底打ち → 静止" : "静止 → 底打ち";
  const shown = section ? "right" : model.halves.length === 1 ? model.halves[0].side : focus;
  for (const button of $("focus").querySelectorAll("button")) {
    const side = button.dataset.half;
    const available = side === "both" ? model.halves.length === 2 : model.halves.some(half => half.side === side);
    button.setAttribute("aria-pressed", String(side === shown));
    button.disabled = section || !available;
  }
  $("section").disabled = !gpu || !model.ball;
  $("section").setAttribute("aria-pressed", String(section));
  for (const name of views) $(name).disabled = !gpu || (section && name !== "front");
  for (const name of ["measure", "zoomIn", "zoomOut", "fit"]) $(name).disabled = !gpu;
  if (!gpu) updatePreset("top");
}

function applyModel(fit = false) {
  cancelAnimationFrame(drawFrame);
  drawFrame = 0;
  const outlines = S.cadOutlines(boot, candidate, dims, electronics);
  if (gpu && outlines && !cadLoading && boot.cad_meshes) {
    cadLoading = viewer.loadCAD(boot.cad_meshes).catch(error => {
      cadFailed = true;
      console.warn("CAD rendering unavailable:", error);
    }).then(() => applyModel());
  }
  const exact = Boolean(gpu && outlines && viewer.cad);
  if (!exact || section) internals = false;
  $("cad-internals").hidden = !exact || section;
  $("cad-internals").setAttribute("aria-pressed", String(internals));
  const status = $("cad-status");
  status.hidden = !boot.cad_meshes;
  if (exact) status.textContent = "C4 収容確認CAD";
  else if (!outlines) status.textContent = "編集中の外形プレビュー";
  else if (!gpu) status.textContent = "C4 CADの上面外形";
  else if (cadFailed) status.textContent = "CAD読込失敗 · 外形プレビュー";
  else status.textContent = "生成CADを読み込み中…";
  model = S.layout(candidate.parts, dims, boot.mirror_axis, palmPreset, palmPressed,
    exact || !gpu ? outlines : null);
  if (!model.ball) section = false;
  if (focus !== "both" && !model.halves.some(half => half.side === focus)) focus = "both";
  updateStats();
  updateControls();
  if (gpu) {
    viewer.controls.enableRotate = !section;
    viewer.setModel(model, section ? "right" : focus, section, fit, exact, internals);
  } else {
    paintPlan();
  }
}

function requestModel() {
  if (!drawFrame) drawFrame = requestAnimationFrame(() => applyModel());
}

function updateCandidate(next, nextSource) {
  const leftSection = section && !next.parts.some(part => part.kind === "ball");
  candidate = next;
  source = nextSource;
  $("source").querySelector('[value="imported"]').hidden=source!=="imported";
  conflicts = M.conflicts(candidate.parts).length;
  $("source").value = source;
  applyModel(true);
  if (gpu && leftSection) viewer.fit(previousAxis);
  if (persist()) note(candidate.name);
}

function setGPU(available) {
  gpu = available;
  if (!gpu) section = false;
  if (viewer) viewer.controls.enabled = available;
  canvas.hidden = !available;
  plan.hidden = available;
  $("guides").hidden = !available;
  $("fallback").hidden = available;
  $("gestures").hidden = !available;
  if (gpu) viewer.resize();
  applyModel(true);
}

function setSection(active) {
  if (active) previousAxis = viewer.cameraDirection();
  section = active;
  applyModel(false);
  if (section) viewer.preset("front");
  else viewer.fit(previousAxis);
}

function bindControls() {
  $("source").addEventListener("change", event => {
    const value = event.target.value;
    try {
      if(value==="imported"){ $("source").value=source; return; }
      if(value.startsWith("v:")){
        const next=readShape(variants[value.slice(2)]);
        dims=next.dimensions;electronics=next.electronics;palmPreset=next.palmPreset;syncFields();
        showImported(next.candidate);updateCandidate(next.candidate,"imported");return;
      }
      const next=validate(boot.trials[value]);
      if(value==="C"){resetDimensions();electronics=project.defaults.electronics;}
      updateCandidate(next,value);
    } catch (error) {
      $("source").value = source;
      note(error.message);
    }
  });
  $("palm-cap").addEventListener("change", event => {
    palmPreset = event.target.value;
    applyModel();
    persist();
  });
  $("palm-pressed").addEventListener("click", () => {
    palmPressed = !palmPressed;
    applyModel();
  });
  $("reset").addEventListener("click", () => {
    resetDimensions();
    applyModel();
    if (persist()) note("寸法とPALMキャップを初期値に戻しました");
  });
  for (const view of views) $(view).addEventListener("click", () => viewer.preset(view));
  for (const button of $("focus").querySelectorAll("button")) {
    button.addEventListener("click", () => {
      focus = button.dataset.half;
      applyModel(true);
    });
  }
  $("section").addEventListener("click", () => setSection(!section));
  $("cad-internals").addEventListener("click", () => {
    internals = !internals;
    applyModel();
  });
  $("measure").addEventListener("click", event => {
    viewer.measures = !viewer.measures;
    event.currentTarget.setAttribute("aria-pressed", String(viewer.measures));
    viewer.requestFrame();
  });
  $("fit").addEventListener("click", () => viewer.fit());
  $("zoomIn").addEventListener("click", () => viewer.zoom(1.2));
  $("zoomOut").addEventListener("click", () => viewer.zoom(1 / 1.2));
  $("load").addEventListener("click", () => $("file").click());
  $("file").addEventListener("change", async event => {
    const input = event.currentTarget;
    const file = input.files[0];
    try {
      if (!file) return;
      if (file.size > 2_000_000) throw Error("JSONファイルが大きすぎます");
      const json = JSON.parse(await file.text());
      const state = readShape(json);
      dims = state.dimensions;
      electronics = state.electronics;
      palmPreset = state.palmPreset;
      showImported(state.candidate);
      syncFields();
      updateCandidate(state.candidate, "imported");
    } catch (error) {
      note("読込失敗（現在の案は変更していません）: "+error.message);
    } finally {
      input.value = "";
    }
  });
  $("save").addEventListener("click", () => {
    const contents = JSON.stringify(output(), null, 2) + "\n";
    const url = URL.createObjectURL(new Blob([contents], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "keyboard-shape.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  $("designer").addEventListener("click",event=>{if(!persist())event.preventDefault()});
  window.addEventListener("pagehide", () => { if (saveTimer) persist(); });
  window.addEventListener("storage",event=>{if(event.key===storageKey||event.key===null)note("別の画面で保存されました。再読み込みして最新の案を開いてください。")});
  canvas.addEventListener("webglcontextlost", () => setGPU(false));
  canvas.addEventListener("webglcontextrestored", () => setGPU(true));
  new ResizeObserver(() => gpu ? viewer.resize() : paintPlan()).observe($("stage"));
}

if (location.protocol === "file:") $("designer").href = boot.cad_meshes ? "index.html" : "calibration.html";
if (boot.cad_meshes) {
  $("cad-viewer").hidden = false;
  const registered = $("source").querySelector('[value="C"]');
  registered.textContent = "登録C4 · Orbit 40 mm";
  registered.title = boot.initial.name;
  for (const dot of $("cad-legend").querySelectorAll("[data-color]")) {
    dot.style.backgroundColor = boot.cad_meshes.right[dot.dataset.color].color;
  }
}
if (matchMedia("(pointer: coarse)").matches) {
  $("gestures").textContent = "1本指で回転 · 2本指で移動・拡大";
}
restore();
configureFields();
conflicts = M.conflicts(candidate.parts).length;
try {
  viewer = new ShapeView(canvas, $("guides"), boot.switch_cutout, updatePreset);
} catch (error) {
  console.warn("3D rendering unavailable:", error.message);
}
setGPU(Boolean(viewer));
bindControls();
