/* Shared file format and same-origin draft storage for both editors. */
(function(root){
"use strict";
const M=typeof module==="undefined"?root.DesignerModel:require("./designer-model.js");
const S=typeof module==="undefined"?root.ShapeModel:require("./shape-model.js");
function create(boot, storage = {getItem:key=>localStorage.getItem(key),setItem:(key,value)=>localStorage.setItem(key,value)}) {
  const base=boot.initial, cat=boot.catalog, compatible=boot.compatible_revisions||[];
  const key="keyboard-project-v1:"+base.revision;
  function shape(candidate, dimensions, electronics=boot.default_electronics, manual=boot.default_outlines??{}) {
    const result={version:1,candidate,dimensions};
    if(electronics!==undefined)result.electronics=S.electronicsPlacement(electronics);
    const outlines=S.manualOutlines(manual);
    if(Object.keys(outlines).length)result.outlines=outlines;
    return result;
  }
  const defaults=shape(M.clone(base),S.dimensions(boot.default_dimensions));
  function read(raw, fallback=defaults) {
    const full=raw?.version===1;
    if(full&&(!raw.candidate||!raw.dimensions||typeof raw.dimensions!=="object"||Array.isArray(raw.dimensions)))
      throw Error("寸法JSONの形式が違います");
    const candidate=M.upgradeRevision(M.clone(full?raw.candidate:raw),base,cat,compatible,boot.mirror_axis);
    return shape(candidate,full?S.dimensions(raw.dimensions):{...fallback.dimensions},
      full?(Object.hasOwn(raw,"electronics")?raw.electronics:(boot.standard_electronics??defaults.electronics)):fallback.electronics,
      full?(Object.hasOwn(raw,"outlines")?raw.outlines:{}):(fallback.outlines??{}));
  }
  function readVariants(raw, fallback) {
    const result=Object.create(null);
    for(const [name,value] of Object.entries(raw||{})) {
      try {result[name]=read(value,fallback)} catch { unreadable[name]=value; legacyUnreadable=true; }
    }
    return result;
  }
  let seen=null, blocked=false, unreadable=Object.create(null),legacyUnreadable=false;
  function backup(){
    const result=Object.create(null);
    for(const revision of [base.revision,...compatible])
      for(const prefix of ["keyboard-project-v1:","keyboard-shape-v1:","keyboard-designer-v2:"]){
        const key=prefix+revision,value=storage.getItem(key);
        if(value!==null)result[key]=value;
      }
    return result;
  }
  function parse(saved, fallback=defaults) {
    if(!saved||typeof saved!=="object"||!Object.hasOwn(saved,"draft")||
      (saved.variants!=null&&(typeof saved.variants!=="object"||Array.isArray(saved.variants))))
      throw Error("保存データの形式が違います");
    let draft,reason;
    try {draft=read(saved.draft,fallback)} catch(error) {reason=error.message}
    const variants=readVariants(saved.variants,draft??fallback);
    if(!draft){
      const label="読み込めない編集中の案";
      let name=label, i=2;
      while(Object.hasOwn(variants,name)||Object.hasOwn(unreadable,name))name=label+" "+i++;
      unreadable[name]=saved.draft;
      // When nothing can be recovered, never overwrite the original storage.
      blocked=!Object.keys(variants).length;
      draft=M.clone(fallback);
    }
    const skipped=Object.keys(unreadable).length;
    const notice=(reason?"編集中の案を開けません: "+reason+"。 ":"")+
      (skipped?"読めない保存案を"+skipped+"件保護しています。元のJSONを退避できます。":"");
    return {draft,variants,notice};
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
      if(seen!==null)return parse(JSON.parse(seen));
      for(const revision of compatible) {
        const old=storage.getItem("keyboard-project-v1:"+revision);
        if(old!==null){const next=parse(JSON.parse(old));if(!blocked)save(next.draft,next.variants);return next}
      }
      function legacy(prefix,decode) {
        for(const revision of [base.revision,...compatible]){
          const raw=storage.getItem(prefix+revision);
          if(raw!==null)try{return decode(JSON.parse(raw))}catch{legacyUnreadable=true}
        }
        return null;
      }
      const three=legacy("keyboard-shape-v1:",raw=>read(raw));
      const two=legacy("keyboard-designer-v2:",raw=>parse(raw,three||defaults));
      if(two)result.variants=two.variants;
      if(three||two) {
        result.draft=three||two.draft;
        if(three&&two&&JSON.stringify(three)!==JSON.stringify(two.draft)){
          function backup(label,value){let name=label,i=2;while(Object.hasOwn(result.variants,name))name=label+" "+i++;result.variants[name]=value}
          backup("移行前の2D案",two.draft);
          backup("移行前の3D案",three);
          result.notice="旧2D・3D案が異なるため両方を保存案に残し、3D案を開きました。保存案から選べます。";
        }else result.notice="旧保存案を共通形式に移行しました。";
        if(!blocked)save(result.draft,result.variants);
      }
      if(legacyUnreadable)result.notice+=(result.notice?" ":"")+"読めない旧保存案は変更せず保持しています。";
      return result;
    } catch(error) {
      blocked=true;
      result.notice="ブラウザ保存を利用できません。元のデータは変更していません。JSON保存を使用してください。";
      return result;
    }
  }
  function needsBackup(){
    if(blocked||legacyUnreadable||Object.keys(unreadable).length)return true;
    // Old storage remains available for export after the first migration/reload.
    try{return Object.keys(backup()).some(k=>k!==key)}catch{return false}
  }
  return {key,defaults,read,shape,open,save,backup,needsBackup,unreadable};
}
const api={create};
if(typeof module==="undefined")root.ShapeState=api;else module.exports=api;
})(globalThis);
