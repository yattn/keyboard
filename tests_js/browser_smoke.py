"""Exercise the generated standalone HTML using a headless browser."""
from pathlib import Path
import subprocess
import tempfile

source = Path("generated/calibration.html").read_text(encoding="utf-8")
test = r"""
<script>
try {
  function check(ok, name) { if (!ok) throw Error(name); }
  check(document.querySelectorAll("#parts button").length === 44, "initial parts");
  check($("props").hidden && !$("selectionHint").hidden, "empty inspector");
  check(base.name==="キーボード設計"&&part("R_BALL").diameter===40,"default C");
  check(M.counterpart(data.parts,part("L_T2")).id==="R_T0","inner thumb pair");
  check(M.counterpart(data.parts,part("L_T1")).id==="R_T1","middle thumb pair");
  check(!M.counterpart(data.parts,part("L_T0"))&&!M.counterpart(data.parts,part("R_BALL")),"independent thumb and ball");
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
  $("duplicate").click(); check(data.parts.length === 46, "duplicate");
  $("delete").click(); check(data.parts.length === 44, "delete mirrored");
  $("fit").click();
  const frame=canvas.getBoundingClientRect(), clientX=frame.left+canvas.clientWidth*.43, clientY=frame.top+canvas.clientHeight*.52;
  const point=coordinate({clientX,clientY});
  setZoom(3,clientX,clientY);
  const zoomed=point.matrixTransform(svg.getScreenCTM());
  check(Math.hypot(zoomed.x-clientX,zoomed.y-clientY)<2,"zoom keeps pointer on the same layout point");
  $("actual").click(); check(data.view.zoom === 1, "actual size");
  $("printTools").open=true;
  check(Math.abs($("ruler").getBoundingClientRect().width / 104 - data.view.px_per_mm)<.01,"ruler");
  check(Math.abs(svg.getScreenCTM().a-data.view.px_per_mm)<.01,"calibrated scene scale");
  check([...$("diameter").options].map(o=>+o.value).join(",")==="19,25,34,36,40,55","ball catalog");
  select("R_BALL");render();
  function field(k,v){const el=document.querySelector('[data-prop="'+k+'"]');el.value=v;el.dispatchEvent(new Event("input"))}
  field("diameter",55);$("applyProps").click();
  check(act().diameter===55&&act().width===60&&act().height===60,"grow holder");
  field("diameter",19);$("applyProps").click();
  check(act().diameter===19&&act().width===24&&act().height===24,"restore holder");
  field("width",28);$("applyProps").click();
  field("diameter",34);$("applyProps").click();
  check(act().width===43,"custom allowance");
  field("diameter",19);field("width",24);$("applyProps").click();
  check(act().diameter===19&&act().width===24,"explicit width");
  field("width",18);$("applyProps").click();
  check(act().width===24,"reject too small holder");
  field("diameter",40);$("applyProps").click();
  check(act().diameter===40&&act().width===45,"Orbit diameter");
  let printing=false;
  window.print=()=>{printing=true};
  $("print").click();
  check(printing && $("printArea").querySelectorAll(".print-page svg").length===2,"two print pages");
  const legacy=M.clone(base);legacy.revision=boot.compatible_revisions[0];
  const updated=M.upgradeRevision(legacy,base,cat,boot.compatible_revisions);
  check(updated.revision===base.revision&&JSON.stringify(updated.parts)===JSON.stringify(legacy.parts),"legacy revision");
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
