/* Render the layout in Three.js world coordinates (X right, Y up, Z toward the user). */
"use strict";

const ShapeView = (() => {
  const T = Shape3D;
  const S = ShapeModel;
  const directions = {
    iso: [.43, .92, 1],
    top: [0, 1, .00001],
    front: [0, 0, 1],
    right: [1, 0, 0],
  };
  const direction = view => new T.Vector3(...directions[view]).normalize();
  const color = {
    floor: 0x24252a, case: 0x35383e, deck: 0x454950, mount: 0x202024,
    light: 0xd4d6dc, dark: 0xb0b4bd, thumb: 0xaf59f0, palm: 0x00d76d,
    bezel: 0x343940, ball: 0x009dff, mxStem: 0xff9a00, mxHousing: 0x555861, mxPcb: 0x28654a,
  };

  function materials() {
    const result = Object.fromEntries(Object.entries(color).map(([name, value]) => {
      const roughness = ["light", "dark", "thumb", "palm"].includes(name) ? .46 : .6;
      return [name, new T.MeshStandardMaterial({ color: value, roughness })];
    }));
    result.ball.dispose();
    result.ball = new T.MeshPhysicalMaterial({
      color: color.ball, roughness: .25, metalness: .08, clearcoat: .75, clearcoatRoughness: .18,
    });
    // A flat cap at 0 mm sits on the plate. Bias its depth to keep it visible.
    result.palm.polygonOffset = true;
    result.palm.polygonOffsetFactor = -1;
    result.palm.polygonOffsetUnits = -1;
    result.section = new T.MeshBasicMaterial({ color: 0x126191, toneMapped: false });
    result.sectionEdge = new T.MeshBasicMaterial({ color: 0x53c8ff, toneMapped: false });
    result.cut = new T.MeshBasicMaterial({ color: 0x70777e, toneMapped: false });
    return result;
  }

  function makeMesh(geometry, material) {
    const mesh = new T.Mesh(geometry, material);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }

  function profile(rings) {
    const n = rings[0].points.length;
    const positions = rings.flatMap(({ points, height }) => {
      const heightAt = typeof height === "function" ? height : () => height;
      return points.flatMap(([x, y]) => [x, heightAt(y), y]);
    });
    const triangles = [];
    for (let level = 0; level < rings.length - 1; level++) {
      for (let i = 0; i < n; i++) {
        const a = level * n + i;
        const b = level * n + (i + 1) % n;
        triangles.push(a, a + n, b + n, a, b + n, b);
      }
    }
    const top = (rings.length - 1) * n;
    for (let i = 1; i < n - 1; i++) {
      triangles.push(0, i, i + 1, top, top + i + 1, top + i);
    }
    const geometry = new T.BufferGeometry();
    geometry.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
    geometry.setIndex(triangles);
    geometry.computeVertexNormals();
    return geometry;
  }

  function trace(path, points) {
    const [[x, y], ...rest] = points;
    path.moveTo(x, -y);
    for (const [u, v] of rest) path.lineTo(u, -v);
    path.closePath();
    return path;
  }

  function extrude(outline, height, base, material, hole) {
    const shape = trace(new T.Shape(), outline);
    if (hole) shape.holes.push(trace(new T.Path(), hole));
    const geometry = new T.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false });
    geometry.rotateX(-Math.PI / 2);
    const mesh = makeMesh(geometry, material);
    mesh.position.y = base;
    return mesh;
  }

  function sectionSpan(outline, y) {
    const xs = [];
    for (const [[ax, ay], [bx, by]] of outline.map((p, i) => [p, outline[(i + 1) % outline.length]])) {
      if ((ay > y) !== (by > y)) xs.push(ax + (bx - ax) * (y - ay) / (by - ay));
    }
    return [Math.min(...xs), Math.max(...xs)];
  }

  function body(group, half, model, mat, section, electronics = false, layers = null) {
    const show=name=>!layers||layers.has(name);
    const { d } = model;
    const x = (half.x0 + half.x1) / 2;
    const y = (half.y0 + half.y1) / 2;
    const border = inset => half.outline.map(([u, v]) => [
      u + (x - u) * 2 * inset / half.width,
      v + (y - v) * 2 * inset / half.depth,
    ]);
    const plateBase = d.height - 1.6;
    if (electronics && show("bottom")) {
      const floor=model.electronicsFloor;
      group.add(extrude(half.outline,floor,0,mat.floor));
      group.add(extrude(half.outline,plateBase-floor,floor,mat.case,border(2)));
    } else if (!electronics && show("bottom")) {
    const footRings = [
      { points: border(.95), height: 0 },
      { points: half.outline, height: 1 },
      { points: half.outline, height: 2.05 },
      { points: border(.35), height: 2.5 },
    ];
    group.add(makeMesh(profile(footRings), mat.floor));
    group.add(extrude(border(.35), plateBase - 2.5, 2.5, mat.case, border(2.1)));
    }

    const ball = half.members.find(part => part.kind === "ball");
    const holeRadius = ball && S.ballOpening(model, plateBase, d.height);
    const hole = ball && S.circle(ball.x, ball.y, holeRadius);
    if(show("plate"))group.add(extrude(half.outline, 1.6, plateBase, mat.deck, hole));

    if (ball) {
      const bezelTop = d.height + 1.3;
      const opening = S.ballOpening(model, d.height, bezelTop);
      if (show("plate") && ball.width / 2 - opening > .25) {
        group.add(extrude(S.circle(ball.x, ball.y, ball.width / 2), 1.3, d.height, mat.bezel,
          S.circle(ball.x, ball.y, opening)));
      }
      if (section) {
        const strip = (left, right, bottom, top) => {
          const plane = new T.Mesh(new T.PlaneGeometry(right - left, top - bottom), mat.cut);
          plane.position.set((left + right) / 2, (top + bottom) / 2, ball.y - .08);
          group.add(plane);
        };
        const span = points => sectionSpan(points, ball.y);
        const [baseL, baseR] = span(border(.95));
        if(show("bottom"))strip(baseL, baseR, 0, 2.5);
        const [wallL, wallR] = span(border(.35));
        const [innerL, innerR] = span(border(2.1));
        if(show("bottom")){
          strip(wallL, innerL, 2.5, plateBase);
          strip(innerR, wallR, 2.5, plateBase);
        }
        const [deckL, deckR] = span(half.outline);
        if(show("plate")){
          strip(deckL, ball.x - holeRadius, plateBase, d.height);
          strip(ball.x + holeRadius, deckR, plateBase, d.height);
        }
        if (show("plate") && ball.width / 2 - opening > .25) {
          strip(ball.x - ball.width / 2, ball.x - opening, d.height, bezelTop);
          strip(ball.x + opening, ball.x + ball.width / 2, d.height, bezelTop);
        }
      }
    }
  }

  function keycap(part, model, mat, cutout) {
    const { d } = model;
    const group = new T.Group();
    group.position.set(part.x, d.height, part.y);
    group.rotation.y = -S.radians(part.angle);
    const base = Math.max(.8, d.key - 7.1);
    const mount = makeMesh(new T.BoxGeometry(cutout, base, cutout), mat.mount);
    mount.position.y = base / 2;
    group.add(mount);

    const outline = (width, depth, radius) => S.roundedRect(-width / 2, -depth / 2, width / 2, depth / 2, radius);
    const w = part.width - .45, h = part.height - .45;
    const cap = profile([
      { points: outline(w - .9, h - .9, 1.3), height: base },
      { points: outline(w, h, 1.65), height: base + 1 },
      { points: outline(w * .85, h * .82, 1.65), height: d.key - .75 },
      { points: outline(w * .79, h * .77, 1.60), height: d.key },
      { points: outline(w * .68, h * .66, 1.45), height: d.key - .28 },
    ]);
    group.add(makeMesh(cap, part.kind === "thumb" ? mat.thumb : part.row % 2 ? mat.light : mat.dark));
    return group;
  }

  function palmPad(part, model, mat) {
    const { scale, heightAt } = model.palms.get(part.id);
    const radius = Math.max(.06, part.radius);
    const points = S.roundedRect(-part.width / 2, -part.height / 2, part.width / 2, part.height / 2, radius)
      .map(([x, y]) => [x * scale, y * scale]);
    const top = y => heightAt(y) - model.palmTravel;
    // Only the reference roof is modeled; no measured stem socket or skirt yet.
    const cap = profile([
      { points, height: y => top(y) - S.mx.roof },
      { points, height: y => top(y) - S.mx.roof / 2 },
      { points, height: top },
    ]);
    const pad = makeMesh(cap, mat.palm);
    pad.position.set(part.x, model.d.height, part.y);
    pad.rotation.y = -S.radians(part.angle);
    return pad;
  }

  function addPalmSwitch(group, part, model, mat) {
    const m = S.mx;
    const mount = new T.Group();
    mount.position.set(part.x, model.d.height, part.y);
    mount.rotation.y = -S.radians(part.angle);
    const box = (width, bottom, top, depth, material) => {
      const mesh = makeMesh(new T.BoxGeometry(width, top - bottom, depth), material);
      mesh.position.y = (top + bottom) / 2;
      mount.add(mesh);
    };
    box(m.housing, -m.pcbDepth, m.housingTop, m.housing, mat.mxHousing);
    box(m.stem, 0, m.stemTop - model.palmTravel, m.stem, mat.mxStem);
    box(m.housing, -m.pcbDepth - m.pcbThickness, -m.pcbDepth, m.housing, mat.mxPcb);
    group.add(mount);
  }

  function addBall(group, part, model, mat, section) {
    const radius = part.diameter / 2;
    const center = model.d.height + model.exposure - radius;
    const sphere = makeMesh(new T.SphereGeometry(radius, 56, 36), mat.ball);
    sphere.position.set(part.x, center, part.y);
    group.add(sphere);
    if (section) {
      for (const [r, material, shift] of [[radius, mat.sectionEdge, -.04], [radius - .55, mat.section, -.025]]) {
        const disk = new T.Mesh(new T.CircleGeometry(r, 64), material);
        disk.position.set(part.x, center, part.y + shift);
        group.add(disk);
      }
    }
  }

  class View {
    constructor(canvas, guideCanvas, cutout, onView) {
      this.canvas = canvas;
      this.guideCanvas = guideCanvas;
      this.pen = guideCanvas.getContext("2d");
      this.cutout = cutout;
      this.onView = onView;
      this.renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true });
      this.renderer.toneMapping = T.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.08;
      this.renderer.shadowMap.enabled = true;
      this.renderer.shadowMap.type = T.PCFSoftShadowMap;
      this.renderer.shadowMap.autoUpdate = false;
      this.scene = new T.Scene();
      this.addLighting();
      this.materials = materials();
      for (const [name,color] of Object.entries({battery:0xffe500,controller:0x009dff,receptacle:0xbcbfca,
        usb:0x40dcff,hatch:0xff9a00})) {
        const translucent = name==="usb" || name==="hatch";
        this.materials[name]=new T.MeshStandardMaterial({color,roughness:.65,
          transparent:translucent,opacity:translucent?.28:1,depthWrite:!translucent});
      }
      this.transparentBottom = new T.MeshStandardMaterial({
        color: 0x878996, roughness: .6, transparent: true, opacity: .36, depthWrite: false,
      });
      this.assembly = new T.Group();
      this.scene.add(this.assembly);

      this.camera = new T.OrthographicCamera(-1, 1, 1, -1, .1, 6000);
      this.camera.position.copy(direction("iso"));
      this.controls = new T.OrbitControls(this.camera, canvas);
      this.controls.minZoom = .3;
      this.controls.maxZoom = 8;
      this.controls.enableDamping = false;
      this.controls.listenToKeyEvents(canvas);
      this.controls.addEventListener("change", () => this.requestFrame());
      this.width = this.height = 1;
      this.ratio = 1;
      this.measures = true;
      this.frame = 0;
    }

    addLighting() {
      this.scene.add(new T.HemisphereLight(0xeef3ff, 0x555258, 1.6));
      this.light = new T.DirectionalLight(0xfff3e0, 2.15);
      this.light.castShadow = true;
      this.light.shadow.mapSize.set(1536, 1536);
      this.light.shadow.normalBias = .3;
      this.light.shadow.bias = -.00015;
      this.fill = new T.DirectionalLight(0xbfd8ff, 1.1);
      this.scene.add(this.light, this.light.target, this.fill, this.fill.target);

      this.grid = new T.GridHelper(1800, 180, 0x2e2e30, 0x2b2b2c);
      this.grid.material.transparent = true;
      this.grid.material.opacity = .39;
      this.grid.material.depthWrite = false;
      this.grid.position.y = -.21;
      this.scene.add(this.grid);
      this.ground = new T.Mesh(new T.PlaneGeometry(6000, 6000), new T.ShadowMaterial({ opacity: .42 }));
      this.ground.rotation.x = -Math.PI / 2;
      this.ground.position.y = -.22;
      this.ground.receiveShadow = true;
      this.scene.add(this.ground);
    }

    resize() {
      if (!this.canvas.clientWidth || !this.canvas.clientHeight) return;
      this.width = this.canvas.clientWidth;
      this.height = this.canvas.clientHeight;
      this.ratio = Math.min(window.devicePixelRatio || 1, 2);
      this.renderer.setPixelRatio(this.ratio);
      this.renderer.setSize(this.width, this.height, false);
      this.guideCanvas.width = Math.round(this.width * this.ratio);
      this.guideCanvas.height = Math.round(this.height * this.ratio);
      this.updateFrustum();
      this.requestFrame();
    }

    async loadCAD(meshes) {
      const loader = new T.STLLoader();
      const names = Object.entries(meshes).flatMap(([side, parts]) =>
        Object.entries(parts).map(([name, asset]) => ({ side, name, ...asset })));
      const loaded = await Promise.all(names.map(async ({ side, name, url, color }) => {
        const geometry = await loader.loadAsync(url);
        // CAD Z points up and CAD Y points away from the user.
        geometry.rotateX(-Math.PI / 2);
        const translucent = ["ref-pcb", "ref-usb-access"].includes(name);
        const material = new T.MeshStandardMaterial({
          color, roughness: .72, transparent: translucent, opacity: translucent ? .36 : 1,
          depthWrite: !translucent,
        });
        return [side + "/" + name, { geometry, material }];
      }));
      this.cad = new Map(loaded);
    }

    addCAD(group, side, name, material) {
      const part = this.cad.get(side + "/" + name);
      if (!part) return;
      const mesh = makeMesh(part.geometry, material ?? part.material);
      mesh.castShadow = !mesh.material.transparent;
      mesh.userData.cad = name;
      group.add(mesh);
    }

    setModel(model, focus, section, fit, exact, internals, layers = null) {
      this.model = model;
      this.section = section;
      this.halves = model.halves.filter(half => focus === "both" || half.side === focus);
      this.assembly.traverse(node => {
        if (!node.userData.cad) node.geometry?.dispose();
      });
      this.assembly.clear();

      for (const half of this.halves) {
        const group = new T.Group();
        group.position.x = half.dx;
        if (exact && layers) {
          for (const name of layers) this.addCAD(group, half.side, name);
          this.assembly.add(group);
          continue;
        }
        if (exact) {
          const add = (name, material) => this.addCAD(group, half.side, name, material);
          add("bottom", internals ? this.transparentBottom : this.materials.floor);
          if (internals) {
            for (const name of ["pcb", "battery", "bmp", "sockets", "usb-access", "top-pins"]) {
              add("ref-" + name);
            }
          } else {
            add("plate", this.materials.deck);
            if (!section) add("ref-ball", this.materials.ball);
          }
        } else {
          body(group, half, model, this.materials, section, Boolean(model.electronicsBoxes), layers);
          if (model.electronicsBoxes) {
            for (const b of model.electronicsBoxes.filter(p=>p.side===half.side)) {
              if (b.z1<=b.z0) continue;
              const material=this.materials[["usb","hatch","receptacle"].includes(b.name)?b.name:b.kind];
              const mesh=makeMesh(new T.BoxGeometry(b.width,b.z1-b.z0,b.height),material);
              mesh.position.set(b.x,(b.z0+b.z1)/2,b.y);
              mesh.rotation.y=-S.radians(b.angle);
              mesh.userData.electronic=b.name;
              group.add(mesh);
            }
          }
        }
        for (const part of half.members) {
          if (internals || (layers&&!layers.has(part.kind==="ball"?"ref-ball":"ref-caps"))) continue;
          if (part.kind === "ball") {
            if (!exact || section) addBall(group, part, model, this.materials, section);
          } else if (section) continue;
          else if (part.kind === "palm") {
            addPalmSwitch(group, part, model, this.materials);
            group.add(palmPad(part, model, this.materials));
          }
          else group.add(keycap(part, model, this.materials, this.cutout));
        }
        this.assembly.add(group);
      }
      this.renderer.clippingPlanes = section ? [new T.Plane(new T.Vector3(0, 0, -1), model.ball.y)] : [];
      this.grid.visible = this.ground.visible = !section;
      this.bounds = new T.Box3().setFromObject(this.assembly);
      if (this.bounds.isEmpty()) {
        this.requestFrame();
        return;
      }
      if (section) this.bounds.max.z = model.ball.y;
      const center = this.bounds.getCenter(new T.Vector3());
      const span = this.bounds.getSize(new T.Vector3()).length() / 2;
      this.light.target.position.copy(center);
      this.light.position.copy(center).addScaledVector(new T.Vector3(-.7, 1.5, .65), span);
      this.fill.target.position.copy(center);
      this.fill.position.copy(center).addScaledVector(new T.Vector3(.85, .5, -1), span);
      this.grid.position.x = Math.round(center.x / 10) * 10;
      this.grid.position.z = Math.round(center.z / 10) * 10;
      const shadow = this.light.shadow.camera;
      shadow.left = shadow.bottom = -span;
      shadow.right = shadow.top = span;
      shadow.far = 4 * span;
      shadow.updateProjectionMatrix();
      this.renderer.shadowMap.needsUpdate = true;
      if (fit) this.fit();
      this.requestFrame();
    }

    cameraDirection() {
      return this.camera.position.clone().sub(this.controls.target).normalize();
    }

    preset(view) {
      this.fit(direction(view));
    }

    fit(axis = this.cameraDirection()) {
      if (!this.bounds || this.bounds.isEmpty()) return;
      const center = this.bounds.getCenter(new T.Vector3());
      const distance = this.bounds.getSize(new T.Vector3()).length() + 120;
      this.controls.target.copy(center);
      this.camera.position.copy(center).addScaledVector(axis, distance);
      this.camera.zoom = 1;
      this.camera.lookAt(center);
      this.camera.updateMatrixWorld();
      const inverse = this.camera.matrixWorldInverse;
      const { min, max } = this.bounds;
      const points = [min.x, max.x].flatMap(x => [min.y, max.y].flatMap(y =>
        [min.z, max.z].map(z => new T.Vector3(x, y, z).applyMatrix4(inverse))));
      this.fitWidth = Math.max(...points.map(p => Math.abs(p.x))) * 1.18;
      this.fitHeight = Math.max(...points.map(p => Math.abs(p.y))) * 1.34;
      this.updateFrustum();
      this.controls.update();
      this.requestFrame();
    }

    updateFrustum() {
      if (!this.fitWidth) return;
      const aspect = this.width / this.height;
      const halfHeight = Math.max(this.fitHeight, this.fitWidth / aspect);
      this.camera.top = halfHeight;
      this.camera.bottom = -halfHeight;
      this.camera.left = -halfHeight * aspect;
      this.camera.right = halfHeight * aspect;
      this.camera.updateProjectionMatrix();
    }

    zoom(factor) {
      this.camera.zoom = S.clamp(this.camera.zoom * factor, this.controls.minZoom, this.controls.maxZoom);
      this.camera.updateProjectionMatrix();
      this.requestFrame();
    }

    requestFrame() {
      if (this.frame) return;
      this.frame = requestAnimationFrame(() => {
        this.frame = 0;
        if (this.canvas.hidden) return;
        this.draw();
      });
    }

    draw() {
      this.renderer.render(this.scene, this.camera);
      const axis = this.cameraDirection();
      const view = Object.keys(directions).find(name => axis.dot(direction(name)) > .9999999);
      this.onView(view);
      this.paintMeasures(view);
    }

    measure(start, end, offset, label, ink = "#ffb66c") {
      const screen = point => {
        const p = new T.Vector3(...point).project(this.camera);
        return [this.width * (p.x + 1) / 2, this.height * (1 - p.y) / 2];
      };
      const ctx = this.pen;
      const a = screen(start), b = screen(end);
      const aa = a.map((v, i) => v + offset[i]), bb = b.map((v, i) => v + offset[i]);
      const [u, v] = offset;
      const mx = (aa[0] + bb[0]) / 2, my = (aa[1] + bb[1]) / 2;
      const width = ctx.measureText(label).width + 13;
      const x = S.clamp(mx, width / 2 + 4, this.width - width / 2 - 4);
      const y = S.clamp(my, 12, this.height - 12);
      ctx.beginPath();
      for (const [start, end] of [[a, aa], [b, bb], [aa, bb]]) {
        ctx.moveTo(...start);
        ctx.lineTo(...end);
      }
      const norm = Math.hypot(u, v) || 1;
      for (const p of [aa, bb]) {
        ctx.moveTo(p[0] - 3 * u / norm, p[1] - 3 * v / norm);
        ctx.lineTo(p[0] + 3 * u / norm, p[1] + 3 * v / norm);
      }
      ctx.strokeStyle = ink;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = "#171717";
      ctx.fillRect(x - width / 2, y - 9, width, 18);
      ctx.fillStyle = ink;
      ctx.fillText(label, x, y);
    }

    paintMeasures(view) {
      const ctx = this.pen;
      ctx.setTransform(this.ratio, 0, 0, this.ratio, 0, 0);
      ctx.clearRect(0, 0, this.width, this.height);
      if (!this.measures || !this.model) return;
      ctx.font = "500 11px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      const mm = n => n.toFixed(1) + " mm";
      const { d, ball, ballBottom } = this.model;
      if (view === "front" && this.section) {
        const x = ball.x + this.halves[0].dx, z = ball.y;
        const radius = ball.diameter / 2;
        const px = this.width * this.camera.zoom / (this.camera.right - this.camera.left);
        this.measure([x, 0, z], [x, ballBottom, z], [radius * px + 16, 0],
          "球底 " + (ballBottom > 0 ? "+" : "") + mm(ballBottom), ballBottom < 0 ? "#ff6b67" : "#ffb66c");
        const keyTop = d.height + d.key;
        const [start, end] = [x - radius, x - 2 * radius].map(u => new T.Vector3(u, keyTop, z).project(this.camera));
        const labelX = S.clamp((end.x + 1) * this.width / 2, 45, this.width - 45);
        const y = (1 - start.y) * this.height / 2;
        ctx.strokeStyle = "#8a8a8a";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo((start.x + 1) * this.width / 2, y);
        ctx.lineTo(labelX, y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = "#c2c2c2";
        ctx.fillText("キートップ", labelX, y - 10);
      } else if (view === "top") {
        for (const half of this.halves) {
          const x0 = half.x0 + half.dx, x1 = half.x1 + half.dx;
          const side = half.side === "left" ? -1 : 1;
          const x = side === -1 ? x0 : x1;
          this.measure([x0, d.height, half.y1], [x1, d.height, half.y1], [0, 17], mm(half.width));
          this.measure([x, d.height, half.y0], [x, d.height, half.y1], [side * 23, 0], mm(half.depth));
        }
      } else if (view === "front" || view === "right") {
        const half = this.halves[0];
        const x = half.x0 + half.dx, z = half.y1;
        this.measure([x, 0, z], [x, d.height, z], [-26, 0], mm(d.height));
        if (view === "right" && this.halves.length === 1) {
          this.measure([x, 0, half.y0], [x, 0, half.y1], [0, 17], mm(half.depth));
        }
      }
    }
  }

  return View;
})();
