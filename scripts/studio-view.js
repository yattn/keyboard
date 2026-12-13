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
  let mode = "2d", side = "both", viewer, model, loading, failed = false, cadError = false, previousAxis, electronicDrag;
  const names = {
    upper: "上面一体シェル（右は球受け込み）", bottom: "底板", lid: "底面の電池蓋（試作）", "fit-board": "樹脂位置確認板", "ref-pcb": "PCB包絡",
    "ref-battery": "電池", "ref-bmp": "BMP Boost", "ref-sockets": "ソケット",
    "ref-usb-access": "USB挿入範囲", "ref-hatch": "底面の電池交換口",
    "ref-switches": "MX本体", "ref-caps": "キーキャップ・十字キー",
    "ref-top-pins": "端子", "ref-ball": "球",
    "ref-power-switch": "電源スイッチ（仮）", "ref-fpc-entry": "FPC接続余裕（仮）"
  };
  const layers = new Set(["upper", "bottom", "lid", "ref-caps", "ref-ball"]);
  let previousLayers;
  const layerInputs = new Map();
  const cadOnly = new Set(["lid","fit-board","ref-sockets","ref-switches","ref-top-pins","ref-power-switch","ref-fpc-entry"]);
  const dpadCAD = boot.integrated_dpad;
  if (dpadCAD) {
    names["ref-caps"] = "キーキャップ";
    names.bottom = "底板（単3電池ケース一体）";
    names.lid = "電池蓋（差し込み式）";
    names["ref-top-pins"] = "BMP上面ピン";
    names["dpad-cap"] = "十字キー円盤（組立姿勢）";
    names["dpad-face"] = "十字型操作面（組立姿勢）";
    names["dpad-actuator"] = "十字キー押圧部（組立姿勢）";
    names["ref-membrane"] = "交換ラバーの参考包絡";
    layers.add("dpad-cap");
    layers.add("dpad-face");
    cadOnly.add("dpad-cap");
    cadOnly.add("dpad-face");
    cadOnly.add("dpad-actuator");
    cadOnly.add("ref-membrane");
  }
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

  function dimensionEdit(key,value) {
    return {...edit.read().dimensions,[key]:value};
  }
  for (const [key, [lo, hi, label]] of Object.entries(S.spec)) {
    const input = document.createElement("input");
    const freeAngle=key.endsWith("_rotation");
    input.type = "number"; input.step = ".1";
    if(!freeAngle){input.min=lo;input.max=hi}
    input.dataset.studioDimension = key;
    input.addEventListener("change", () => {
      const n = input.valueAsNumber;
      if (Number.isFinite(n) && (freeAngle||n >= lo && n <= hi))
        edit.dimensions(dimensionEdit(key,n));
      refresh();
    });
    const unit=key.endsWith("_rotation")?" °":" mm";
    labelInput($("studio-dimensions"), label + unit, input);
    const slider=document.createElement("input");
    slider.type="range";slider.min=lo;slider.max=hi;slider.step=".1";
    slider.setAttribute("aria-label",label+unit);
    let before;
    slider.addEventListener("input",()=>{
      before??=edit.read();
      edit.previewDimensions(dimensionEdit(key,slider.valueAsNumber));refresh();
    });
    function commit(){if(before){const saved=before;before=null;edit.commitPreview(saved)}}
    slider.addEventListener("change",commit);
    slider.addEventListener("blur",commit);
    input.parentElement.append(slider);
    inputs.set(key, {input,slider});
  }
  $("studio-reset-dimensions").addEventListener("click",()=>{edit.resetDimensions();refresh(true)});

  const electronicsFields = $("electronics-fields");
  for (const [key,lo,hi,label] of [
    ["x",-1000,1000,"X mm"],["y",-1000,1000,"Y mm"],
    ["angle",-360,360,"角度 °"]
  ]) {
    const input=document.createElement("input");
    input.type="number";input.min=lo;input.max=hi;input.step=".01";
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
    stopElectronicDrag(true);
    if(electronicsVisible()){
      previousLayers=new Set(layers);
      for(const name of electronicLayers)layers.add(name);
      layers.delete("upper");layers.delete("lid");layers.delete("ref-caps");layers.delete("dpad-cap");layers.delete("dpad-face");
    }else if(previousLayers){layers.clear();for(const name of previousLayers)layers.add(name);previousLayers=null;}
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
    for (const [label, url] of Object.entries(boot.cad_downloads)) download(label, url);
    $("studio-download-panel").hidden = false;
  }

  function ensureViewer() {
    if (viewer || failed) return;
    try {
      viewer = new ShapeView(canvas, $("studio-guides"), boot.switch_cutout, view=>{
        for(const b of stage.querySelectorAll("[data-studio-camera]"))
          b.setAttribute("aria-pressed",String(b.dataset.studioCamera===view));
      });
    } catch (error) {
      failed = true;
      console.warn("Studio WebGL unavailable", error);
    }
  }

  function updateMetrics(draft,boxes,groups=[]) {
    const rows=[], warnings=[...(model.warnings||[]),...S.postureWarnings(model,boxes??[])], mm=n=>n.toFixed(2)+" mm";
    if(!model.caseSizeKnown)rows.push("ケース外寸: 算出不能（参考外形）");
    else for(const half of model.halves)rows.push((half.side==="left"?"左":"右")+"ケース外寸: "+
      [half.width,half.depth,draft.dimensions.height].map(n=>n.toFixed(2)).join(" × ")+" mm");
    if(model.dpad)rows.push("十字キー円盤: Ø"+mm(model.dpad.cap_diameter_mm),model.integratedDpad
      ? "十字キー：筐体に組み込んだ機構試案（無通電・接点未検証）"
      : "十字キー：配置確認用（保持機構・接点・PCB未統合）");
    if(draft.electronics?.left_controller){
      if(!draft.outlines?.case)rows.push("個別配置の自動外形: 左BMP後方に角丸用の余白 "+mm(boot.left_bmp_preview.rear_allowance_mm)+"（連動配置では追加なし）");
      warnings.push("BMPの個別配置は検討用です。製造CADには未対応です");
    }
    if(model.ball){
      rows.push("球の露出: "+mm(model.exposure),"球底とケース底の差: "+mm(model.ballBottom),
        "球頂とキートップの差: "+mm(model.ballAboveKeys));
      if(model.ballBottom<0)warnings.push("球がケース底面より下に出ます");
      else if(model.ballBottom<=model.electronicsFloor)warnings.push("球が底板に干渉");
    }
    if(boxes)for(const side of new Set(boxes.map(p=>p.side)))for(const msg of
      S.electronicsWarnings(boxes.filter(p=>p.side===side),boot.electronics_spec,boot.electronics_floor,draft.dimensions.height,boot.plate_thickness))
      if(!warnings.includes(msg))warnings.push(msg);
    if(model.caseSizeKnown){
      const sizes=[Math.max(...model.halves.map(p=>p.width)),Math.max(...model.halves.map(p=>p.depth)),draft.dimensions.height];
      const over=sizes.map((n,i)=>n-boot.build_volume[i]);
      const excess=over.map((n,i)=>n>1e-6?["幅","奥行","高さ"][i]+" "+mm(n):"").filter(Boolean);
      if(excess.length)warnings.push("プリンターの造形範囲を超過: "+excess.join("、"));
    }
    if(DesignerModel.conflicts(draft.candidate.parts,boot.dpad.surface_envelope_mm).length)warnings.push("配列に部品の重なりがあります");
    for(const [i,group] of groups.entries()){
      const box=new Shape3D.Box3().setFromObject(group,true);
      if(box.isEmpty())continue;
      const {x,y,z}=box.getSize(new Shape3D.Vector3());
      const side=viewer.halves[i].side==="left"?"左":"右";
      rows.push(side+"表示部品の外寸: "+[x,z,y].map(n=>n.toFixed(2)).join(" × ")+" mm");
    }
    $("studio-metrics").replaceChildren(...rows.map(text=>{const p=document.createElement("div");p.textContent=text;return p}));
    $("studio-warning").textContent=warnings.join(" / ");
  }

  function refresh(fit = false) {
    const draft = edit.read();
    for (const [key, {input,slider}] of inputs) input.value=slider.value=draft.dimensions[key];
    electronicsFields.hidden=!electronicsVisible();
    for(const [name,input] of layerInputs){
      input.checked=visibleLayer(name);
      input.disabled=mode!=="cad"&&(cadOnly.has(name)||
        (electronicLayers.includes(name)&&!boot.electronics_spec));
    }
    if(draft.electronics){
      $("electronics-kind").querySelector('[value="left_controller"]').hidden=!draft.electronics.left_controller;
      if(!draft.electronics[electronicKind()])$("electronics-kind").value="controller";
      for(const [key,input] of electronicsInputs){
        const value=draft.electronics[electronicKind()][key];
        input.closest("label").hidden=value===undefined;
        if(value!==undefined)input.value=value;
      }
    }
    const boxes=boot.electronics_spec&&draft.electronics
      ? ["left","right"].filter(side=>draft.candidate.parts.some(p=>p.side===side)).flatMap(side=>S.electronicsBoxes(draft.electronics,boot.electronics_spec,
          boot.electronics_floor,draft.dimensions.height,boot.mirror_axis,side)) : null;
    $("studio-layers").hidden=false;
    $("studio-preview-controls").hidden=mode!=="3d";
    $("studio-info").textContent=mode==="2d"&&!draft.electronics?.left_controller?"2D・3Dは同じ筐体外周を表示します。編集中の案は近似プレビューです。精密な干渉確認にはCADを再生成してください。":"";
    const outlines = S.cadOutlines(boot, draft.candidate, draft.dimensions, draft.electronics,draft.outlines??{});
    const cadMatches = Boolean(outlines && boot.cad_meshes);
    model = {...edit.preview(), integratedDpad: dpadCAD && cadMatches};
    const showBoxes=Boolean(boxes&&(electronicsVisible()||electronicLayers.some(visibleLayer)));
    const sectionInput=$("studio-section");
    sectionInput.disabled=showBoxes||!visibleLayer("ref-ball")||!model.ballOpeningRadius;
    if(sectionInput.disabled)sectionInput.checked=false;
    $("studio-download-panel").hidden=!cadMatches||cadError;
    updateMetrics(draft,boxes);
    if (mode === "2d") return;

    $("studio-info").textContent = draft.electronics?.left_controller ? "" : mode === "cad"
      ? "登録CADは読取専用。設計変更後は再生成が必要です。"
      : "編集中の近似外形。球受け・締結部などの詳細は生成CADで確認してください。";
    ensureViewer();
    if (!viewer) {
      canvas.hidden = true;
      $("studio-guides").hidden = true;
      status.textContent = "WebGL 2が利用できません。2D上面図で編集・寸法確認できます。";
      for(const button of stage.querySelectorAll("button"))button.disabled=true;
      return;
    }
    if (mode === "cad" && !cadMatches) {
      canvas.hidden = true;
      $("studio-guides").hidden = true;
      status.textContent = draft.electronics?.left_controller ? "BMPの個別配置は2D・3Dでの検討用です。生成CADには未対応です。" :
        dpadCAD ? "登録CADと配置・寸法が異なります。JSONを保存し、ローカルで --dpad を付けて再生成してください。" :
        "編集中の設計に一致する生成CADがありません。JSONを保存し、Actionsで再生成してください。";
      return;
    }
    if (mode === "cad" && !viewer.cad) {
      canvas.hidden = true;
      $("studio-guides").hidden = true;
      if (!loading && !cadError) loading = viewer.loadCAD(boot.cad_meshes).then(() => refresh(true)).catch(error => {
        console.warn("Studio CAD load failed", error);
        cadError = true;
        refresh();
      });
      status.textContent = cadError ? "生成CADの読み込みに失敗しました。ページを再読み込みしてください。" : "生成CADを読み込み中…";
      return;
    }
    canvas.hidden = false;
    if(mode==="3d"&&showBoxes)model.electronicsBoxes=boxes.filter(b=>visibleLayer(boxLayer(b.name)));
    const section = mode === "3d" && sectionInput.checked;
    if(side!=="both"&&!model.halves.some(h=>h.side===side))side="both";
    const focus = section ? "right" : side;
    for(const b of stage.querySelectorAll("[data-studio-camera]"))b.disabled=section&&b.dataset.studioCamera!=="front";
    for(const b of stage.querySelectorAll("[data-studio-side]")){
      b.disabled=section||(b.dataset.studioSide!=="both"&&!model.halves.some(h=>h.side===b.dataset.studioSide));
      b.setAttribute("aria-pressed",String(b.dataset.studioSide===focus));
    }
    viewer.measures = mode === "3d" && $("studio-measures").checked;
    $("studio-guides").hidden = !viewer.measures;
    viewer.controls.enableRotate = !section;
    viewer.setModel(model, focus, section, fit, mode === "cad", layers);
    viewer.resize();
    if(mode==="cad")updateMetrics(draft,boxes,viewer.assembly.children);
    status.textContent = mode === "cad"
      ? (viewer.bounds.isEmpty() ? "表示する部品を選択してください。" : "生成CAD · 寸法包絡（製造用ではありません）")
      : viewer.bounds.isEmpty()?"表示する部品を選択してください。":showBoxes?"編集中 · 電子部品の寸法包絡":"編集中 · 外形プレビュー";
  }

  function stopElectronicDrag(cancel=false) {
    if(!electronicDrag)return;
    const drag=electronicDrag;electronicDrag=null;
    viewer.controls.enabled=true;
    if(canvas.hasPointerCapture(drag.id))canvas.releasePointerCapture(drag.id);
    if(cancel)edit.cancelPreview(drag.before);else edit.commitPreview(drag.before);
    refresh(true);
  }
  canvas.addEventListener("pointerdown",event=>{
    if(mode!=="3d"||!electronicsVisible()||!viewer||event.button!==0)return;
    if(electronicDrag){stopElectronicDrag(true);return}
    const hit=viewer.pickElectronics(event);if(!hit)return;
    const {kind,side}=hit.object.userData,before=edit.read(),height=hit.point.y;
    const start=viewer.planePoint(event,height);
    if(!start){
      event.preventDefault();event.stopImmediatePropagation();
      status.textContent="この視点では部品をドラッグできません。上面か斜めから操作してください。";
      return;
    }
    const pose=before.electronics[kind],half=model.halves.find(h=>h.side===side);
    const [originX,originY]=S.worldPoint(half,S.mirrored(kind,side)?boot.mirror_axis-pose.x:pose.x,pose.y);
    electronicDrag={id:event.pointerId,before,kind,side,height,start,rotate:event.shiftKey||$("electronics-turn").checked,half,originX,originY};
    $("electronics-kind").value=kind;
    viewer.controls.enabled=false;
    event.preventDefault();event.stopImmediatePropagation();
    canvas.setPointerCapture(event.pointerId);
    refresh();
  },true);
  canvas.addEventListener("pointermove",event=>{
    const d=electronicDrag;if(!d||event.pointerId!==d.id)return;
    const p=viewer.planePoint(event,d.height);if(!p)return;
    event.preventDefault();event.stopImmediatePropagation();
    let next;
    if(d.rotate){
      next=S.turnElectronics(d.before.electronics,d.kind,d.side,
        [d.start.x-d.originX,d.start.z-d.originY],[p.x-d.originX,p.z-d.originY]);
    }else{
      const [u,v]=S.localVector(d.half,p.x-d.start.x,p.z-d.start.z);
      next=S.moveElectronics(d.before.electronics,d.kind,d.side,DesignerModel.round(u),DesignerModel.round(v));
    }
    edit.previewElectronics(next);refresh();
  },true);
  for(const type of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(type,event=>{
    if(electronicDrag?.id!==event.pointerId)return;
    event.stopImmediatePropagation();stopElectronicDrag(type!=="pointerup");
  },true);
  document.addEventListener("keydown",event=>{
    if(event.key==="Escape"&&electronicDrag){event.preventDefault();stopElectronicDrag(true)}
  });
  function select(next) {
    stopElectronicDrag(true);
    mode = next;
    for (const button of tabs.querySelectorAll("[data-studio-view]"))
      button.setAttribute("aria-pressed", String(button.dataset.studioView === mode));
    $("stage").hidden = mode !== "2d";
    stage.hidden = mode === "2d";
    $("edit-hints").hidden = mode !== "2d";
    $("view-hint").hidden = mode === "2d";
    $("view-hint").textContent = mode === "cad" ? "ドラッグで回転 · 登録CADは読取専用" : "近似表示 · 上縁の丸みは生成CADで確認";
    edit.viewChanged(mode!=="2d");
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
    if($("studio-section").checked)previousAxis=viewer?.cameraDirection();
    refresh(true);
    if ($("studio-section").checked) viewer?.preset("front");
    else if(previousAxis)viewer?.fit(previousAxis);
  });
  $("studio-measures").addEventListener("change", () => refresh());
  $("studio-fit").addEventListener("click", () => viewer?.fit());
  $("studio-zoom-in").addEventListener("click", () => viewer?.zoom(1.2));
  $("studio-zoom-out").addEventListener("click", () => viewer?.zoom(1/1.2));
  new ResizeObserver(() => { if (mode !== "2d" && !canvas.hidden) viewer?.resize(); }).observe(stage);
  tabs.hidden = false;
  $("studio-controls").hidden = false;
  tabs.querySelector('[data-studio-view="cad"]').disabled = !boot.cad_meshes;
  refresh();
  return { refresh, select, electronicsVisible, electronicKind, selectElectronic, visibleLayer, boxLayer,
    get model(){return model}, get viewer(){return viewer} };
}
