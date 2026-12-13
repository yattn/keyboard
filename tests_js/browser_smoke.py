"""Exercise the generated standalone HTML using a headless browser."""
from pathlib import Path
import subprocess
import tempfile

source = Path("generated/calibration.html").read_text(encoding="utf-8")
test = r"""
<script>
try {
  function check(ok, name) { if (!ok) throw Error(name); }
  check(document.querySelectorAll("#parts button").length === 45, "initial parts");
  check($("props").hidden && !$("selectionHint").hidden, "empty inspector");
  check(base.name==="キーボード設計"&&part("R_BALL").diameter===40,"default C");
  check(M.counterpart(data.parts,part("L_T2")).id==="R_T0","inner thumb pair");
  check(M.counterpart(data.parts,part("L_T1")).id==="R_T1","middle thumb pair");
  check(!M.counterpart(data.parts,part("L_T0"))&&!M.counterpart(data.parts,part("R_BALL")),"independent thumb and ball");
  const dp=part("L_DPAD"),dpStart=JSON.stringify(data.parts);
  const dpadIcon=drawing.querySelector('[data-id="L_DPAD"]');
  check(dpadIcon.querySelector("path")&&[...dpadIcon.querySelectorAll("circle")].some(c=>Number(c.getAttribute("r"))===boot.dpad.cap_diameter_mm/2),"D-pad top view");
  select("L_DPAD");render();
  for(const [key,value] of [["x",dp.x+1],["angle",15]]){
    const input=document.querySelector('[data-prop="'+key+'"]');
    input.value=value;input.dispatchEvent(new Event("input"));
  }
  $("applyProps").click();
  check(part("L_DPAD").x===JSON.parse(dpStart).find(p=>p.id==="L_DPAD").x+1&&part("L_DPAD").angle===15,"D-pad placement edit");
  const moved=snapshot();importShape(moved);
  check(part("L_DPAD").angle===15,"D-pad import");
  importShape({...snapshot(),candidate:{...data,parts:JSON.parse(dpStart)}});
  check(JSON.stringify(data.parts)===dpStart,"D-pad placement restored");
  select("L_T2");render();
  check(!$("props").hidden && $("selectionHint").hidden, "selected inspector");
  const thumbX=part("L_T2").x, independentX=part("L_T0").x, ballX=part("R_BALL").x;
  const tx=document.querySelector('[data-prop="x"]');
  tx.value=thumbX+2;tx.dispatchEvent(new Event("input"));$("applyProps").click();
  check(part("R_T0").x===M.round(axis-thumbX-2),"inner thumb mirror movement");
  check(part("L_T0").x===independentX&&part("R_BALL").x===ballX,"independent parts unchanged");
  $("undo").click();
  document.querySelector("#parts button").click();
  const p = act(), old = p.x, q = M.counterpart(data.parts,p);
  const x = document.querySelector('[data-prop="x"]');
  x.value = old-3; x.dispatchEvent(new Event("input"));
  $("applyProps").click();
  check(Math.abs(act().x - (old-3)) < 1e-8 && M.counterpart(data.parts,act()).x === M.round(axis-old+3), "mirror");
  $("undo").click(); check(act().x === old, "undo");
  $("redo").click(); check(Math.abs(act().x - (old-3)) < 1e-8, "redo");
  $("undo").click();
  for(const id of ["duplicate","delete","add","mirror","link","unlink","diameter","copyLR","copyRL"])check(!$(id),"obsolete control "+id);
  $("fit").click();
  const frame=canvas.getBoundingClientRect(), clientX=frame.left+canvas.clientWidth*.43, clientY=frame.top+canvas.clientHeight*.52;
  const point=coordinate({clientX,clientY});
  setZoom(3,clientX,clientY);
  const zoomed=point.matrixTransform(svg.getScreenCTM());
  check(Math.hypot(zoomed.x-clientX,zoomed.y-clientY)<2,"zoom keeps pointer on the same layout point");
  $("actual").click(); check(data.view.zoom === 1, "actual size");
  $("printTools").open=true;
  const line=$("ruler").firstChild.getBoundingClientRect(),port=$("ruler").parentElement.getBoundingClientRect();
  const scale=data.view.px_per_mm;
  check(line.left>=port.left&&line.right<=port.right&&Math.abs(line.width-50*scale)<.1,"50 mm ruler fits");
  $("measured").value=40;$("calibrate").click();$("actual").click();
  check(Math.abs(data.view.px_per_mm-scale*50/40)<.001,"ruler calibration");
  check(Math.abs(svg.getScreenCTM().a-data.view.px_per_mm)<.01,"calibrated scene scale");
  function field(k,v){const el=document.querySelector('[data-prop="'+k+'"]');el.value=v;el.dispatchEvent(new Event("input"))}
  $("mode").value="row";select("L_C0_R1");render();
  const rowBefore=M.clone(data.parts), lead=act();
  check(selected.size===6&&x.valueAsNumber===lead.x&&document.querySelector('[data-prop="y"]').valueAsNumber===lead.y,
        "row XY follows the selected key");
  field("x",lead.x+.5);field("y",lead.y+.5);$("applyProps").click();
  for(const p of rowBefore){
    const dy=p.kind==="key"&&p.row===1 ? .5 : 0, dx=p.side==="left"?dy:-dy;
    check(part(p.id).x===M.round(p.x+dx)&&part(p.id).y===M.round(p.y+dy),
          "row translates without losing pitch, stagger or mirroring: "+p.id);
  }
  const rowAfter=JSON.stringify(data.parts);
  $("undo").click();check(JSON.stringify(data.parts)===JSON.stringify(rowBefore),"undo row as one edit");
  $("redo").click();check(JSON.stringify(data.parts)===rowAfter,"redo row as one edit");
  $("undo").click();$("mode").value="single";
  select("R_BALL");render();
  field("width",46);$("applyProps").click();
  check(act().diameter===40&&act().width===46&&act().height===46,"fixed ball, adjustable envelope");
  field("width",39);$("applyProps").click();check(act().width===46,"reject too small holder");
  $("undo").click();
  const invalid=snapshot();invalid.candidate.parts.pop();
  let rejected=false;try{importShape(invalid)}catch{rejected=true}
  check(rejected&&data.parts.length===45,"reject missing part");
  for(const id of ["print","printArea","ghost","profiles","home","reach","saveVariant","deleteVariant","alignX","alignY"])check(!$(id),"removed control "+id);
  document.body.dataset.smoke="PASS";
} catch(e) { document.body.dataset.smoke="FAIL "+e.message; }
</script>
"""
with tempfile.TemporaryDirectory() as tmp:
    page = Path(tmp) / "smoke.html"
    page.write_text(source.replace("</body>", test+"</body>"), encoding="utf-8")
    run = subprocess.run(["google-chrome", "--headless", "--no-sandbox", "--disable-gpu", "--window-size=1280,900",
                          "--user-data-dir="+str(Path(tmp)/"profile"), "--dump-dom", page.as_uri()],
                         capture_output=True, text=True, timeout=45)
    if run.returncode or 'data-smoke="PASS"' not in run.stdout:
        print(run.stderr[-2000:])
        print(next((x for x in run.stdout.splitlines() if "<body" in x), "no body"))
        raise SystemExit("browser smoke test failed")
    print("browser smoke: PASS")
