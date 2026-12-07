/* Shared file format and same-origin draft storage for both editors. */
(function(root){
"use strict";
const M=typeof module==="undefined"?root.DesignerModel:require("./designer-model.js");
const S=typeof module==="undefined"?root.ShapeModel:require("./shape-model.js");
function create(boot, storage = {getItem:key=>localStorage.getItem(key),setItem:(key,value)=>localStorage.setItem(key,value)}) {
  const base=boot.initial, cat=boot.catalog, compatible=boot.compatible_revisions||boot.compatible||[];
  const key="keyboard-project-v1:"+base.revision;
  function shape(candidate, dimensions, electronics=boot.default_electronics) {
    const result={version:1,candidate,dimensions};
    if(electronics!==undefined)result.electronics=S.electronicsPlacement(electronics);
    return result;
  }
  const defaults=shape(M.clone(base),S.dimensions(boot.default_dimensions));
  function read(raw, fallback=defaults) {
    const full=raw?.version===1;
    if(full&&(!raw.candidate||!raw.dimensions||typeof raw.dimensions!=="object"||Array.isArray(raw.dimensions)))
      throw Error("寸法JSONの形式が違います");
    if(full&&Object.keys(S.spec).some(k=>!Object.hasOwn(raw.dimensions,k)||raw.dimensions[k]===null))throw Error("寸法項目が不足しています");
    const candidate=M.upgradeRevision(M.clone(full?raw.candidate:raw),base,cat,compatible);
    M.repairLegacyThumbPairs(candidate.parts);
    return shape(candidate,full?S.dimensions(raw.dimensions):{...fallback.dimensions},
      full?(Object.hasOwn(raw,"electronics")?raw.electronics:(boot.standard_shape?.electronics??defaults.electronics)):fallback.electronics);
  }
  function readVariants(raw, fallback, strict=false) {
    const result=Object.create(null);
    for(const [name,value] of Object.entries(raw||{})) {
      try {result[name]=read(value,fallback)} catch(error) { if(strict)throw error; /* old invalid variants remain in their original storage */ }
    }
    return result;
  }
  let seen=null, blocked=false, unreadable=Object.create(null);
  function parse(raw) {
    const saved=JSON.parse(raw);
    const draft=read(saved.draft);
    const variants=readVariants(saved.variants,draft);
    unreadable=Object.fromEntries(Object.entries(saved.variants||{}).filter(([name])=>!Object.hasOwn(variants,name)));
    const skipped=Object.keys(unreadable).length;
    return {draft,variants,notice:skipped?"読めない保存案を"+skipped+"件そのまま保護しています。正常な案は編集・保存できます。":""};
  }
  function save(draft,variants) {
    if(blocked||storage.getItem(key)!==seen)
      throw Error("別の画面で保存状態が変わりました。JSONを保存するか、再読み込みしてください。");
    if(Object.keys(unreadable).some(name=>Object.hasOwn(variants,name)))throw Error("読めない保存案と同名です。別の名前を使用してください。");
    const raw=JSON.stringify({draft:read(draft),variants:{...unreadable,...variants}});
    storage.setItem(key,raw);
    seen=raw;
  }
  function open() {
    const result={draft:M.clone(defaults),variants:Object.create(null),notice:""};
    try {
      seen=storage.getItem(key);
      if(seen!==null)return parse(seen);
      for(const revision of compatible) {
        const old=storage.getItem("keyboard-project-v1:"+revision);
        if(old!==null){const next=parse(old);if(!blocked)save(next.draft,next.variants);return next}
      }
      function legacy(prefix,decode) {
        for(const revision of [base.revision,...compatible]){
          const raw=storage.getItem(prefix+revision);
          if(raw!==null)try{return decode(JSON.parse(raw))}catch{}
        }
        return null;
      }
      const three=legacy("keyboard-shape-v1:",raw=>read(raw));
      const two=legacy("keyboard-designer-v2:",raw=>({draft:read(raw.draft,three||defaults),variants:readVariants(raw.variants,three||defaults)}));
      if(two)result.variants=two.variants;
      if(three||two) {
        result.draft=three||two.draft;
        if(three&&two&&JSON.stringify(three)!==JSON.stringify(two.draft)){
          function backup(label,value){let name=label,i=2;while(Object.hasOwn(result.variants,name))name=label+" "+i++;result.variants[name]=value}
          backup("移行前の2D案",two.draft);
          backup("移行前の3D案",three);
          result.notice="旧2D・3D案が異なるため両方を保存案に残し、3D案を開きました。保存案から選べます。";
        }else result.notice="旧保存案を共通形式に移行しました。";
        save(result.draft,result.variants);
      }
      return result;
    } catch(error) {
      blocked=true;
      result.notice="ブラウザ保存を利用できません。元のデータは変更していません。JSON保存を使用してください。";
      return result;
    }
  }
  return {key,defaults,read,shape,open,save};
}
const api={create};
if(typeof module==="undefined")root.ShapeState=api;else module.exports=api;
})(globalThis);
