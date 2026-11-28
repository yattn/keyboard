"""Smoke test generated 3D editor without WebGL."""
from pathlib import Path
import subprocess
import tempfile

source = Path("generated/shape.html").read_text(encoding="utf-8")
test = r"""
<script>
try {
 function check(ok,name){if(!ok)throw Error(name)}
 check(candidate.parts.length===44,"trial B");
 check(Number(c.dataset.faces)>700,"canvas geometry");
 const before=JSON.stringify(candidate.parts);
 $("dim-height").value="18";$("dim-height").dispatchEvent(new Event("input"));
 check(dims.height===18&&$("warning").textContent.includes("下に出る"),"height warning");
 $("dim-exposure").value="25";$("dim-exposure").dispatchEvent(new Event("input"));
 check($("stats").textContent.includes("3.0 mm"),"ball clearance");
 check(JSON.stringify(candidate.parts)===before,"layout unchanged");
 $("source").value="A";$("source").dispatchEvent(new Event("change"));
 check(candidate.parts.find(p=>p.kind==="ball").diameter===34,"switch A");
 $("top").click();$("half").value="left";$("half").dispatchEvent(new Event("change"));
 check(Number(c.dataset.faces)<700,"left mode");
 $("reset").click();check(dims.height===28,"reset");
 const saved=JSON.parse(localStorage.getItem(key));check(saved.dimensions.height===28,"persist");
 document.body.dataset.smoke="PASS";
} catch(e){document.body.dataset.smoke="FAIL "+e.message}
</script>
"""
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/"shape.html"
    p.write_text(source.replace("</body>",test+"</body>"),encoding="utf-8")
    r=subprocess.run(["google-chrome","--headless","--no-sandbox","--disable-gpu",
                      "--user-data-dir="+str(Path(tmp)/"profile"),"--dump-dom",p.as_uri()],
                     capture_output=True,text=True,timeout=45)
    if r.returncode or 'data-smoke="PASS"' not in r.stdout:
        print(r.stderr[-2000:])
        print(next((s for s in r.stdout.splitlines() if "<body" in s),"no body"))
        raise SystemExit("3D browser smoke failed")
    print("3D browser smoke: PASS")
