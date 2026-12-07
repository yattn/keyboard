/* One design owner (designer-ui); this module only owns view state. */
"use strict";

function createStudioView(boot, edit) {
  const $ = id => document.getElementById(id);
  const S = ShapeModel;
  const tabs = $("studio-tabs");
  const stage = $("studio-stage");
  const canvas = $("studio-canvas");
  const status = $("studio-status");
  const inputs = new Map();
  let mode = "2d", side = "both", viewer, loading, failed = false;
  const names = {
    plate: "プレート", bottom: "底ケース", "ref-pcb": "PCB",
    "ref-battery": "電池", "ref-bmp": "BMP Boost", "ref-sockets": "ソケット",
    "ref-usb-access": "USB挿入範囲", "ref-hatch": "電池蓋",
    "ref-switches": "MX本体", "ref-caps": "キーキャップ",
    "ref-top-pins": "端子", "ref-ball": "球"
  };
  const layers = new Set(["plate", "bottom", "ref-caps", "ref-ball"]);
  const layerInputs = new Map();
  const cadOnly = new Set(["ref-pcb","ref-sockets","ref-switches","ref-top-pins"]);
  const electronicLayers = ["ref-battery","ref-bmp","ref-usb-access","ref-hatch"];
  const visibleLayer = name => layers.has(name);
  const boxLayer = name => name==="battery"?"ref-battery":name==="hatch"?"ref-hatch":
    name==="usb"?"ref-usb-access":"ref-bmp";
  const electronicsInputs = new Map();
  const electronicsVisible = () => $("electronics-visible").checked;
  const electronicKind = () => $("electronics-kind").value;

  function labelInput(parent, label, input, className = "field") {
    const row = document.createElement("label");
    row.className = className;
    row.append(label, input);
    parent.append(row);
  }

  for (const [key, [lo, hi, , label]] of Object.entries(S.spec)) {
    const input = document.createElement("input");
    input.type = "number"; input.min = lo; input.max = hi; input.step = ".1";
    input.dataset.studioDimension = key;
    input.addEventListener("change", () => {
      const n = input.valueAsNumber;
      if (Number.isFinite(n) && n >= lo && n <= hi)
        edit.dimensions({ ...edit.read().dimensions, [key]: n });
      refresh();
    });
    labelInput($("studio-dimensions"), label + " mm", input);
    inputs.set(key, input);
  }
  const palm = document.createElement("select");
  for (const [key, value] of Object.entries(S.palmPresets))
    palm.add(new Option(key + " " + value.angle + "°", key));
  palm.addEventListener("change", () => edit.palm(palm.value));
  labelInput($("studio-dimensions"), "PALM", palm);

  const electronicsFields = $("electronics-fields");
  for (const [key,lo,hi,label] of [
    ["x",-1000,1000,"右 X mm"],["y",-1000,1000,"右 Y mm"],
    ["angle",-360,360,"角度 °"],["header_gap",.5,8,"コンスルー mm"]
  ]) {
    const input=document.createElement("input");
    input.type="number";input.min=lo;input.max=hi;input.step=".1";
    input.dataset.electronicsField=key;
    input.addEventListener("change",()=>{
      const value=input.valueAsNumber, draft=edit.read(), kind=electronicKind();
      if(Number.isFinite(value)&&value>=lo&&value<=hi&&Object.hasOwn(draft.electronics[kind],key)){
        draft.electronics[kind][key]=value;
        edit.electronics(draft.electronics);
      }
      refresh();
    });
    labelInput($("electronics-numbers"),label,input);
    electronicsInputs.set(key,input);
  }
  $("electronics-controls").hidden=!boot.electronics_spec;
  function selectElectronic(kind){
    $("electronics-kind").value=kind;
    refresh();
    edit.redraw2D();
  }
  $("electronics-kind").addEventListener("change",()=>selectElectronic(electronicKind()));
  $("electronics-visible").addEventListener("change",()=>{
    if(electronicsVisible()){
      for(const name of electronicLayers)layers.add(name);
      layers.delete("plate");layers.delete("ref-caps");
    }
    edit.redraw2D();refresh(true);
  });
  $("electronics-reset").addEventListener("click",()=>edit.electronics(boot.default_electronics));

  function download(label, url) {
    const link = document.createElement("a");
    link.textContent = label; link.href = url; link.download = "";
    $("studio-downloads").append(link);
  }
  {
    for (const [name, label] of Object.entries(names)) {
      const input = document.createElement("input");
      input.type = "checkbox"; input.checked = layers.has(name);
      input.dataset.layer = name;
      input.addEventListener("change", () => {
        if (input.checked) layers.add(name); else layers.delete(name);
        edit.redraw2D();
        refresh(true);
      });
      labelInput($("studio-layers"), label+(cadOnly.has(name)?"（CADのみ）":""), input, "check");
      layerInputs.set(name, input);
      for (const [half, parts] of Object.entries(boot.cad_meshes||{}))
        if (parts[name]) download((half === "left" ? "左 " : "右 ") + label + " STL", parts[name].url);
    }
  }
  if (boot.cad_meshes) {
    download("登録組立STEP", "cad-models/c4-clearance-assembly.step");
    download("登録設計JSON", "cad-models/keyboard-shape.json");
    download("登録検証結果", "cad-models/integration-report.json");
    $("studio-download-panel").hidden = false;
  }

  function ensureViewer() {
    if (viewer || failed) return;
    try {
      viewer = new ShapeView(canvas, $("studio-guides"), boot.switch_cutout, () => {});
    } catch (error) {
      failed = true;
      console.warn("Studio WebGL unavailable", error);
    }
  }

  function refresh(fit = false) {
    const draft = edit.read();
    for (const [key, input] of inputs) input.value = draft.dimensions[key];
    palm.value = S.readPalmPreset(draft.palm_caps);
    electronicsFields.hidden=!electronicsVisible();
    for(const [name,input] of layerInputs){
      input.checked=visibleLayer(name);
      input.disabled=mode!=="cad"&&(cadOnly.has(name)||
        (electronicLayers.includes(name)&&!boot.electronics_spec));
    }
    if(draft.electronics){
      for(const [key,input] of electronicsInputs){
        const value=draft.electronics[electronicKind()][key];
        input.closest("label").hidden=value===undefined;
        if(value!==undefined)input.value=value;
      }
    }
    const boxes=(electronicsVisible()||electronicLayers.some(visibleLayer))&&boot.electronics_spec
      ? ["left","right"].flatMap(side=>S.electronicsBoxes(draft.electronics,boot.electronics_spec,
          boot.electronics_floor,draft.dimensions.height,boot.mirror_axis,side)) : null;
    $("electronics-warning").textContent=boxes?S.electronicsWarnings(boxes.filter(p=>p.side==="right"),
      boot.electronics_spec,boot.electronics_floor,draft.dimensions.height).join(" / "):"";
    $("studio-layers").hidden=false;
    $("studio-preview-controls").hidden=mode!=="3d";
    $("studio-info").textContent=mode==="2d"?"2Dの筐体は共通外周線。橙の破線は必要収容領域の候補（実際の追加形状はCAD生成時に確定）。印刷は従来どおり全キーを出力します。":"";
    if (mode === "2d") return;
    const outlines = S.cadOutlines(boot, draft.candidate, draft.dimensions, draft.electronics);
    const matching = Boolean(outlines);
    const cadMatches = matching && Object.keys(S.spec).every(key=>draft.dimensions[key]===boot.default_dimensions[key])
      && palm.value===S.readPalmPreset(boot.default_palm_caps);

    $("studio-info").textContent = mode === "cad"
      ? "登録CADは読取専用。設計変更後は再生成が必要です。"
      : "編集中の外形プレビュー。電子部品に応じた筐体の自動拡張はCAD再生成で確定します。製造可能性は保証しません。";
    ensureViewer();
    if (!viewer) {
      canvas.hidden = true;
      status.textContent = "WebGL 2が利用できません。2Dに戻って編集できます。";
      return;
    }
    if (mode === "cad" && !cadMatches) {
      canvas.hidden = true;
      $("studio-guides").hidden = true;
      status.textContent = "現在の案に一致する生成CADがありません。JSONを保存し、Actionsで再生成してください。";
      return;
    }
    if (mode === "cad" && !viewer.cad) {
      canvas.hidden = true;
      $("studio-guides").hidden = true;
      if (!loading) loading = viewer.loadCAD(boot.cad_meshes).then(() => refresh(true)).catch(error => {
        console.warn("Studio CAD load failed", error);
        status.textContent = "生成CADの読み込みに失敗しました。再読み込みしてください。";
      });
      status.textContent = "生成CADを読み込み中…";
      return;
    }
    canvas.hidden = false;
    $("studio-guides").hidden = false;
    const model = S.layout(draft.candidate.parts, draft.dimensions, boot.mirror_axis,
      palm.value, false, matching ? outlines : (boxes && mode==="3d"?
        S.cadOutlines(boot,draft.candidate,draft.dimensions,boot.default_electronics):null));
    if(mode==="3d"&&boxes){model.electronicsBoxes=boxes.filter(b=>visibleLayer(boxLayer(b.name)));
      model.electronicsFloor=boot.electronics_floor;}
    const section = mode === "3d" && !boxes && visibleLayer("ref-ball") && $("studio-section").checked && Boolean(model.ball);
    $("studio-section").disabled=Boolean(boxes)||!visibleLayer("ref-ball");
    const focus = section ? "right" : side;
    viewer.measures = mode === "3d" && $("studio-measures").checked;
    viewer.controls.enableRotate = !section;
    viewer.setModel(model, focus, section, fit, mode === "cad", false,
      layers);
    viewer.resize();
    status.textContent = mode === "cad"
      ? (viewer.bounds.isEmpty() ? "表示する部品を選択してください。" : "生成CAD · 寸法包絡（製造用ではありません）")
      : viewer.bounds.isEmpty()?"表示する部品を選択してください。":boxes?"編集中 · 電子部品の寸法包絡":"編集中 · 外形プレビュー";
  }

  function select(next) {
    mode = next;
    for (const button of tabs.querySelectorAll("[data-studio-view]"))
      button.setAttribute("aria-pressed", String(button.dataset.studioView === mode));
    $("stage").hidden = mode !== "2d";
    stage.hidden = mode === "2d";
    if (mode === "2d") {
      canvas.hidden = true;
      edit.resize2D();
    } else refresh(true);
  }

  for (const button of tabs.querySelectorAll("[data-studio-view]"))
    button.addEventListener("click", () => select(button.dataset.studioView));
  for (const button of stage.querySelectorAll("[data-studio-camera]"))
    button.addEventListener("click", () => viewer?.preset(button.dataset.studioCamera));
  for (const button of stage.querySelectorAll("[data-studio-side]"))
    button.addEventListener("click", () => {
      side = button.dataset.studioSide;
      for (const b of stage.querySelectorAll("[data-studio-side]"))
        b.setAttribute("aria-pressed", String(b === button));
      refresh(true);
    });
  $("studio-section").addEventListener("change", () => {
    refresh(true);
    if ($("studio-section").checked) viewer?.preset("front");
  });
  $("studio-measures").addEventListener("change", () => refresh());
  $("studio-fit").addEventListener("click", () => viewer?.fit());
  $("studio-zoom-in").addEventListener("click", () => viewer?.zoom(1.2));
  $("studio-zoom-out").addEventListener("click", () => viewer?.zoom(1/1.2));
  new ResizeObserver(() => { if (mode !== "2d" && !canvas.hidden) viewer?.resize(); }).observe(stage);
  $("open3d").hidden = true;
  tabs.hidden = false;
  $("studio-controls").hidden = false;
  tabs.querySelector('[data-studio-view="cad"]').disabled = !boot.cad_meshes;
  refresh();
  return { refresh, in3D: () => mode !== "2d", electronicsVisible, electronicKind, selectElectronic, visibleLayer, boxLayer };
}
