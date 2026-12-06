"use strict";

const statusMessage = document.querySelector("#status");

async function showModels() {
  const T = window.Shape3D;
  const canvas = document.querySelector("#model");
  let renderer;
  try {
    renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch (error) {
    statusMessage.textContent = "3D表示には WebGL 2 が必要です。各部品のSTLは保存できます。";
    console.warn(error);
    return;
  }

  const scene = new T.Scene();
  const light = new T.DirectionalLight(0xfff1dc, 2);
  light.position.set(-1, -2, 4);
  const fill = new T.DirectionalLight(0xdceaff, 1);
  fill.position.set(2, 1, 1);
  const grid = new T.GridHelper(1000, 100, 0x424242, 0x333333);
  grid.rotation.x = Math.PI / 2;
  grid.position.z = -0.2;
  grid.material.transparent = true;
  grid.material.opacity = 0.55;
  grid.material.depthWrite = false;
  scene.add(new T.HemisphereLight(0xeef3ff, 0x77757a, 1.5), light, fill, grid);
  renderer.toneMapping = T.ACESFilmicToneMapping;

  const loader = new T.STLLoader();
  const outline = new T.LineBasicMaterial({ color: 0x080808, transparent: true, opacity: 0.6 });
  const parts = await Promise.all([...document.querySelectorAll("[data-part]")].map(async row => {
    const url = row.querySelector("a").href;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${response.status}: ${url}`);
    const geometry = loader.parse(await response.arrayBuffer());
    geometry.computeBoundingBox();
    const bounds = geometry.boundingBox;
    if (bounds.isEmpty() || !Number.isFinite(bounds.getSize(new T.Vector3()).length())) {
      throw new Error(`Invalid STL: ${url}`);
    }
    const color = row.style.getPropertyValue("--part-color").trim();
    const material = new T.MeshStandardMaterial({
      color, roughness: 0.8, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
    });
    const mesh = new T.Mesh(geometry, material);
    mesh.add(new T.LineSegments(new T.EdgesGeometry(geometry, 32), outline));
    return { mesh, bounds, side: row.dataset.part, reference: row.hasAttribute("data-reference"), input: row.querySelector("input") };
  }));

  function sideBounds(visible) {
    const result = { left: new T.Box3(), right: new T.Box3() };
    for (const part of visible) result[part.side].union(part.bounds);
    return result;
  }

  // The plates and bottoms share the CAD coordinates within each half.
  // Move the halves apart for viewing and measure the original geometry.
  const original = sideBounds(parts.filter(part => !part.reference));
  const shift = Math.max(0, original.left.max.x - original.right.min.x + 18) / 2;
  const offsets = { left: -shift, right: shift };
  for (const part of parts) {
    part.mesh.position.x = offsets[part.side];
    scene.add(part.mesh);
  }

  const directions = {
    iso: new T.Vector3(0.75, -1.35, 1.35),
    top: new T.Vector3(0, -0.000001, 1),
    front: new T.Vector3(0, -1, 0),
    bottom: new T.Vector3(0, -0.000001, -1),
  };
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.1, 2000);
  camera.up.set(0, 0, 1);
  camera.position.copy(directions.iso);
  const controls = new T.OrbitControls(camera, canvas);
  controls.minZoom = 0.4;
  controls.maxZoom = 8;
  controls.listenToKeyEvents(canvas);

  const bounds = new T.Box3();
  let fitWidth = 1;
  let fitHeight = 1;
  let frame = 0;
  function draw() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      renderer.render(scene, camera);
    });
  }
  controls.addEventListener("change", draw);

  function updateFrustum() {
    const aspect = canvas.clientWidth / canvas.clientHeight;
    const halfHeight = Math.max(fitHeight, fitWidth / aspect);
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.left = -halfHeight * aspect;
    camera.right = halfHeight * aspect;
    camera.updateProjectionMatrix();
    draw();
  }

  function fit(direction = camera.position.clone().sub(controls.target)) {
    if (bounds.isEmpty()) return;
    const center = bounds.getCenter(new T.Vector3());
    const distance = bounds.getSize(new T.Vector3()).length() + 100;
    controls.target.copy(center);
    camera.position.copy(center).addScaledVector(direction.clone().normalize(), distance);
    camera.zoom = 1;
    controls.update();
    camera.updateMatrixWorld();
    const { min, max } = bounds;
    const corners = [min.x, max.x].flatMap(x => [min.y, max.y].flatMap(y =>
      [min.z, max.z].map(z => new T.Vector3(x, y, z).applyMatrix4(camera.matrixWorldInverse))));
    fitWidth = Math.max(...corners.map(point => Math.abs(point.x))) * 1.13;
    fitHeight = Math.max(...corners.map(point => Math.abs(point.y))) * 1.42;
    updateFrustum();
  }

  const presets = [...document.querySelectorAll("[data-side]")];
  const dimensions = {
    left: document.querySelectorAll("#left-size td"),
    right: document.querySelectorAll("#right-size td"),
  };
  const inPreset = (preset, part) => !part.reference && (preset === "both" || preset === part.side);
  function updateParts() {
    for (const part of parts) part.mesh.visible = part.input.checked;
    const visible = sideBounds(parts.filter(part => part.mesh.visible));
    bounds.makeEmpty();
    for (const [side, box] of Object.entries(visible)) {
      const size = box.isEmpty() ? null : box.getSize(new T.Vector3()).toArray();
      dimensions[side].forEach((cell, index) => {
        cell.textContent = size ? size[index].toFixed(1) : "—";
      });
      bounds.union(box.clone().translate(new T.Vector3(offsets[side], 0, 0)));
    }
    for (const button of presets) {
      const active = parts.every(part => part.input.checked === inPreset(button.dataset.side, part));
      button.setAttribute("aria-pressed", String(active));
    }
    statusMessage.hidden = !bounds.isEmpty();
    statusMessage.textContent = "表示する部品を選んでください。";
    draw();
  }

  function zoom(factor) {
    camera.zoom = Math.max(controls.minZoom, Math.min(controls.maxZoom, camera.zoom * factor));
    camera.updateProjectionMatrix();
    draw();
  }

  for (const part of parts) part.input.addEventListener("change", updateParts);
  for (const button of presets) button.addEventListener("click", () => {
    for (const part of parts) part.input.checked = inPreset(button.dataset.side, part);
    updateParts();
    fit();
  });
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => fit(directions[button.dataset.view]));
  }
  document.querySelector("#fit").addEventListener("click", () => fit());
  document.querySelector("#zoom-in").addEventListener("click", () => zoom(1.25));
  document.querySelector("#zoom-out").addEventListener("click", () => zoom(1 / 1.25));
  for (const input of document.querySelectorAll("button, input")) input.disabled = false;
  if (matchMedia("(pointer: coarse)").matches) {
    document.querySelector("#gestures").textContent = "1本指で回転 · 2本指で移動・拡大";
  }
  new ResizeObserver(() => {
    if (!canvas.clientWidth || !canvas.clientHeight) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    updateFrustum();
  }).observe(document.querySelector("#stage"));
  updateParts();
  fit();
}

showModels().catch(error => {
  statusMessage.textContent = "STLを読み込めませんでした。ページを再読み込みしてください。";
  console.error(error);
});
