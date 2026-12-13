"""Narrow viewport and synthetic touch regression tests."""
from html import escape
from pathlib import Path
import subprocess
import tempfile

source = Path("generated/calibration.html").read_text(encoding="utf-8")
test = r"""
<script>
try {
 const check=(ok,label)=>{if(!ok)throw Error(label)};
 check(narrow.matches,"narrow viewport");
 check(document.documentElement.scrollWidth<=document.documentElement.clientWidth+1,"no horizontal page overflow");
 check(canvas.clientWidth>=document.documentElement.clientWidth*.9,"full-width canvas");
 check(canvas.clientWidth>=canvas.getBoundingClientRect().width-20,"canvas scrollable width");
 check(canvas.clientHeight>=160,"usable canvas height");
 check($("editPanel").getBoundingClientRect().top>=canvas.getBoundingClientRect().bottom,"editor below canvas");
 for(const id of ["fileTools","editTools","partsPanel","printTools"]){
   const details=$(id),toggle=details.querySelector("summary");
   check(!details.open,"details collapsed: "+id);
   toggle.click();check(details.open,"details reachable: "+id);toggle.click();
 }
 $("printTools").open=true;
 const ruler=$("ruler").firstChild.getBoundingClientRect(),port=$("ruler").parentElement.getBoundingClientRect();
 check(ruler.left>=port.left&&ruler.right<=port.right&&Math.abs(ruler.width-50*data.view.px_per_mm)<.1,"ruler fits");
 $("printTools").open=false;
 for(const id of ["studio-tabs","load","save","fit","touchMulti","zoomIn"]){
   const button=$(id).getBoundingClientRect();
   check(button.left>=0&&button.right<=innerWidth&&button.width>0,"visible control: "+id);
 }
 // Synthetic pointers do not have native capture.
 svg.setPointerCapture=()=>{};svg.hasPointerCapture=()=>false;
 function fire(type,id,x,y,target=svg){
   target.dispatchEvent(new PointerEvent(type,{pointerType:"touch",pointerId:id,clientX:x,clientY:y,
       button:0,bubbles:true,cancelable:true}));
 }
 function point(id){
   const p=worldPart(part(id)),q=svg.createSVGPoint();q.x=p.x;q.y=p.y;
   return q.matrixTransform(svg.getScreenCTM());
 }
 function node(id){return drawing.querySelector('[data-id="'+id+'"]')}
 function tap(id,n=1){const a=point(id);fire("pointerdown",n,a.x,a.y,node(id));fire("pointerup",n,a.x,a.y)}
 const before=JSON.stringify(data.parts),allZoom=data.view.zoom;
 $("fitLeft").click();check(data.view.zoom>=allZoom,"left focus");
 const v=canvas.getBoundingClientRect(),q=point("L_C0_R2");check(q.x>=v.left&&q.x<=v.right&&q.y>=v.top&&q.y<=v.bottom,"left visible");
 tap("L_C0_R2");check(selected.has("L_C0_R2"),"tap select");
 $("touchMulti").click();tap("L_C1_R2");check(selected.size===2,"multi select");
 tap("L_C1_R2");check(selected.size===1,"multi deselect");$("touchMulti").click();
 let a=point("L_C0_R2");fire("pointerdown",1,a.x,a.y,node("L_C0_R2"));fire("pointermove",1,a.x+24,a.y);fire("pointerup",1,a.x+24,a.y);
 check(JSON.stringify(data.parts)===before,"pan not edit");
 $("fitLeft").click();$("touchEdit").click();a=point("L_C0_R2");
 const x=part("L_C0_R2").x;
 fire("pointerdown",1,a.x,a.y,node("L_C0_R2"));fire("pointermove",1,a.x+24,a.y);fire("pointerup",1,a.x+24,a.y);
 check(part("L_C0_R2").x>x,"touch drag");$("undo").click();
 check(JSON.stringify(data.parts)===before,"undo touch drag");
 const pose=document.querySelector('[data-studio-dimension="left_rotation"]');
 pose.value=90;pose.dispatchEvent(new Event("change"));
 $("fitLeft").click();a=point("L_C0_R2");
 const local=part("L_C0_R2"),oldX=local.x,oldY=local.y;
 // Move 8 mm along the displayed vertical axis, which is local +X at 90°.
 const delta=svg.createSVGPoint();delta.x=worldPart(local).x;delta.y=worldPart(local).y+8;
 const dest=delta.matrixTransform(svg.getScreenCTM());
 fire("pointerdown",1,a.x,a.y,node("L_C0_R2"));fire("pointermove",1,dest.x,dest.y);fire("pointerup",1,dest.x,dest.y);
 check(Math.abs(part("L_C0_R2").x-oldX-8)<.001&&Math.abs(part("L_C0_R2").y-oldY)<.001,"rotated touch inverse coordinates");
 $("undo").click();$("undo").click();check(JSON.stringify(data.parts)===before&&dimensions.left_rotation===boot.default_dimensions.left_rotation,"rotated touch undo");
 $("outlineTools").querySelector("summary").click();
 outlineText();
 const textarea=$("outlinePoints");check(textarea.value.length>0&&textarea.getBoundingClientRect().width>0,"mobile manual outline reachable");
 const text=textarea.value+"\n";textarea.value=text;textarea.dispatchEvent(new Event("input"));render();
 check(textarea.value===text,"manual input survives redraw");
 $("outlineApply").click();check(snapshot().outlines?.case?.length>=3,"mobile manual outline apply");
 $("undo").click();check(!snapshot().outlines,"mobile manual outline undo");
 $("outlineTools").querySelector("summary").click();
 $("fitLeft").click();a=point("L_C0_R2");const z=data.view.zoom,history=undo.length;
 fire("pointerdown",1,a.x,a.y,node("L_C0_R2"));fire("pointermove",1,a.x+10,a.y);
 fire("pointerdown",2,a.x+70,a.y,svg);fire("pointermove",2,a.x+110,a.y);
 fire("pointerup",2,a.x+110,a.y);fire("pointerup",1,a.x+10,a.y);
 check(data.view.zoom>z,"pinch zoom");
 check(JSON.stringify(data.parts)===before&&undo.length===history,"pinch cancels uncommitted edit");
 $("fitLeft").click();$("touchBox").click();const b=point("L_C0_R2"),c=point("L_C1_R2");
 fire("pointerdown",1,b.x-3,Math.min(b.y,c.y)-3);fire("pointermove",1,c.x+3,Math.max(b.y,c.y)+3);fire("pointerup",1,c.x+3,Math.max(b.y,c.y)+3);
 check(selected.has("L_C0_R2")&&selected.has("L_C1_R2"),"range select");
 $("fitRight").click();tap("R_BALL");check(act().id==="R_BALL","right focus and ball selection");
 check(!document.querySelector('[data-prop="diameter"]')&&!document.querySelector('[data-prop="width"]').disabled,"fixed ball, envelope enabled");
 check(getComputedStyle(document.querySelector('[data-prop="angle"]').closest("label")).display==="none","irrelevant props hidden");
 check(snapshot().dimensions.height===boot.default_dimensions.height&&data.parts.filter(p=>p.kind==="palm").every(p=>p.cap==="1.5U"),"shape settings retained");
 $("fitRight").click();$("touchEdit").click();$("electronics-visible").click();$("electronics-turn").click();
 const battery=structuredClone(electronics.battery),target=drawing.querySelector('[data-electronic="battery"][data-side="right"]');
 const projected=(dx,dy)=>{const [x,y]=worldPoint("right",battery.x+dx,battery.y+dy);
   const p=svg.createSVGPoint();p.x=x;p.y=y;return p.matrixTransform(svg.getScreenCTM())};
 const start=projected(0,-12),end=projected(12,0);
 fire("pointerdown",71,start.x,start.y,target);fire("pointermove",71,end.x,end.y);fire("pointerup",71,end.x,end.y);
 check(Math.abs(M.angle(electronics.battery.angle-battery.angle)-90)<.1&&electronics.battery.x===battery.x&&electronics.battery.y===battery.y,"2D touch turns without translating");
 $("undo").click();check(JSON.stringify(electronics.battery)===JSON.stringify(battery),"touch rotation undo");
 function focusButton(button){
   button.scrollIntoView({block:"center"});
   const box=button.getBoundingClientRect();
   button.focus({preventScroll:true});
   check(document.elementFromPoint(box.left+box.width/2,box.top+box.height/2)===button,
         "preview covers "+button.id+" after editing");
 }
 document.querySelector('[data-electronics-field="y"]').focus();
 focusButton($("electronics-reset"));
 $("electronics-visible").click();$("fitLeft").click();tap("L_DPAD");
 const angleInput=document.querySelector('[data-prop="angle"]'), apply=$("applyProps");
 angleInput.focus();angleInput.value="15";angleInput.dispatchEvent(new Event("input"));
 focusButton(apply);
 apply.click();check(part("L_DPAD").angle===15,"apply D-pad angle");
 const trial=$("left-bmp-preview");
 trial.scrollIntoView({block:"center"});trial.click();
 const frame=canvas.getBoundingClientRect();
 check(frame.top>=-1&&frame.bottom<=innerHeight+1,"preview visible after applying layout");
 for(const kind of ["left_controller","controller"]){
   const bmp=drawing.querySelector('[data-electronic="'+kind+'"]').getBoundingClientRect();
   check(bmp.left>=frame.left&&bmp.right<=frame.right,"both BMPs fit in preview");
 }
 document.body.dataset.smoke="PASS";
}catch(e){document.body.dataset.smoke="FAIL "+e.message}
</script>
"""
with tempfile.TemporaryDirectory() as tmp:
    for width,height in ((390,844),(360,740),(320,568),(740,390)):
        page=Path(tmp)/f"mobile-{width}.html"
        # An iframe fixes the CSS viewport exactly, even if headless Chrome
        # enforces a minimum outer window width.
        inner=source.replace("</body>",test+"</body>")
        frame=escape(inner,quote=True)
        page.write_text(
            f'<html><body><iframe style="border:0;width:{width}px;height:{height}px" '
            f'srcdoc="{frame}" onload="document.body.dataset.smoke=this.contentDocument.body.dataset.smoke;'
            f'if(this.contentWindow.innerWidth!=={width}||this.contentWindow.innerHeight!=={height})'
            "document.body.dataset.smoke='FAIL wrong viewport'\"></iframe></body></html>",
            encoding="utf-8")
        run=subprocess.run(["google-chrome","--headless","--no-sandbox","--disable-gpu",
            "--window-size=1280,1000","--force-device-scale-factor=1",
            "--user-data-dir="+str(Path(tmp)/f"profile-{width}"),"--dump-dom",page.as_uri()],
            capture_output=True,text=True,timeout=45)
        if run.returncode or 'data-smoke="PASS"' not in run.stdout:
            print(next((line for line in run.stdout.splitlines() if "<body" in line),"no body"))
            raise SystemExit("mobile smoke failed")
        print(f"mobile smoke {width}x{height}: PASS")
