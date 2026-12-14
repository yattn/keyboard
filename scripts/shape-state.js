/* Shared file format and same-origin draft storage for both editors. */
(function(root){
"use strict";
const M=typeof module==="undefined"?root.DesignerModel:require("./designer-model.js");
const S=typeof module==="undefined"?root.ShapeModel:require("./shape-model.js");
function create(boot, storage = {getItem:key=>localStorage.getItem(key),setItem:(key,value)=>localStorage.setItem(key,value)}) {
  const base=boot.initial, baseKey="keyboard-project-v1:"+base.revision;
  const key=baseKey+":c4-dpad";
  const oldKey=k=>k.replace(base.revision,boot.previous_revision);
  function shape(candidate, dimensions, electronics, manual={}) {
    const result={version:1,candidate,dimensions,electronics:S.electronicsPlacement(electronics)};
    const outlines=S.manualOutlines(manual);
    if(Object.keys(outlines).length)result.outlines=outlines;
    return result;
  }
  const defaults=shape(M.clone(base),S.dimensions(boot.default_dimensions),boot.default_electronics,boot.default_outlines);
  function read(raw) {
    if(raw?.version!==1||Object.keys(raw).some(k=>!["version","candidate","dimensions","electronics","outlines"].includes(k)))
      throw Error("現行の keyboard-shape.json を使用してください");
    const candidate=structuredClone(raw.candidate);
    if(boot.previous_revision&&candidate.revision===boot.previous_revision){
      const right=candidate.parts.find(p=>p.id==="R_PALM");
      const left=base.parts.find(p=>p.id==="L_PALM"),current=base.parts.find(p=>p.id==="R_PALM");
      const fields=["cap","width","height"];
      if(!right||!Number.isFinite(right.x)||fields.some(k=>right[k]!==left[k]))throw Error("旧PALMの寸法が不正です");
      right.x-=(current.width-right.width)/2;
      for(const k of fields)right[k]=current[k];
      candidate.revision=base.revision;
    }
    M.shapeCheck(candidate,base,boot.catalog,boot.mirror_axis);
    return shape(candidate,S.dimensions(raw.dimensions),raw.electronics,raw.outlines);
  }
  let seen=null, blocked=false;
  function open() {
    try {
      seen=storage.getItem(key);
      const raw=seen??storage.getItem(oldKey(key));
      return {draft:raw===null?M.clone(defaults):read(JSON.parse(raw).draft)};
    } catch(error) {
      blocked=true;
      return {draft:M.clone(defaults),notice:"ブラウザ保存を利用できません。元のデータは変更していません。JSON保存を使用してください。"};
    }
  }
  function save(draft) {
    if(blocked)throw Error("ブラウザ保存を利用できません。JSON保存を使用してください。");
    if(storage.getItem(key)!==seen)
      throw Error("別の画面で保存状態が変わりました。JSONを保存するか、再読み込みしてください。");
    // Only replace the current draft, leaving any other saved data untouched.
    const raw=JSON.stringify({...JSON.parse(seen),draft:read(draft)});
    storage.setItem(key,raw);
    seen=raw;
  }
  // The public editor changed registration. Never apply or overwrite the previous draft.
  function previousDraft() {
    try {
      const raw=storage.getItem(baseKey)??storage.getItem(oldKey(baseKey));
      if(raw===null)return null;
      const draft=JSON.parse(raw).draft;
      read(draft); // Validate, but export the original file without upgrading it.
      return draft;
    } catch { return null; }
  }
  return {key,defaults,read,shape,open,save,previousDraft};
}
const api={create};
if(typeof module==="undefined")root.ShapeState=api;else module.exports=api;
})(globalThis);
