"""Double-click app: opens a page in your browser; drop the zip (or photos) from the phone scan, get a metric 3D model."""
import io, json, os, tempfile, threading, time, traceback, webbrowser, zipfile
import email.parser, email.policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORK = os.path.join(tempfile.gettempdir(), "scan3d_runs"); os.makedirs(WORK, exist_ok=True)
JOBS = {}; CTX = {}
PAGE = """<!doctype html><meta charset=utf-8><title>Scan3D</title><meta name=viewport content="width=device-width,initial-scale=1">
<style>*{box-sizing:border-box}body{font:16px system-ui,sans-serif;background:#eef4f7 linear-gradient(#d3e2e8 1px,transparent 1px) 0 0/48px 48px;color:#0a2230;margin:0;display:grid;place-items:center;min-height:100vh}
#d{position:relative;background:#fffc;border:1px solid #9fbac6;padding:36px 26px;text-align:center;max-width:720px;width:92%;margin:16px;box-shadow:inset 0 0 0 1px #fff,0 0 40px -18px #00b8e6}
#d::before{content:"SCAN3D // DROP ZONE";display:block;font:500 11px ui-monospace,Consolas,monospace;letter-spacing:.24em;color:#0079a1;margin-bottom:14px}
#d::after{content:"";position:absolute;left:0;top:0;height:2px;width:30%;background:linear-gradient(90deg,transparent,#00b8e6,transparent);animation:s 4s linear infinite}
@keyframes s{from{transform:translateX(-100%)}to{transform:translateX(340%)}}
.big{font:300 30px ui-monospace,Consolas,monospace;color:#0079a1;letter-spacing:.02em;margin:8px 0}a{color:#0079a1}pre{text-align:left;background:#0a22300d;border-left:2px solid #0079a1;padding:10px;max-height:200px;overflow:auto;font-size:13px}
.w{color:#b86e00}img{max-width:100%}input[type=file]{display:none}label.b{cursor:pointer;display:inline-block;background:#0079a1;color:#fff;font:500 13px ui-monospace,Consolas,monospace;letter-spacing:.1em;text-transform:uppercase;padding:16px 22px;margin:8px;box-shadow:0 0 18px -4px #00b8e6}
select{font:14px ui-monospace,Consolas,monospace;padding:10px;background:#fff;color:#0a2230;border:1px solid #9fbac6}.m{color:#4a6776;font-size:14px}</style>
<div id=d><div id=t><b style="font-size:22px">Drop the scan .zip from your phone here</b></div>
<label class=b>Choose zip or photos<input id=f type=file multiple></label>
<p>Detail: <select id=q><option value=fast>Fast (about 4 min, recommended)</option><option value=balanced>Balanced (about 17 min)</option><option value=best>Best (much slower)</option><option value=off>Quick model only (under 1 min)</option></select></p>
<p class=m id=lan></p><div id=r></div><div id=holes hidden></div></div>
<script>
const f=document.getElementById('f'),d=document.getElementById('d'),r=document.getElementById('r'),t=document.getElementById('t'),q=document.getElementById('q');
fetch('/info').then(x=>x.json()).then(j=>{document.getElementById('lan').innerHTML=j.url?'Phone on the same Wi-Fi? Open <b>'+j.url+'</b> on it and choose the saved zip, no cable needed.':''});
d.ondragover=e=>e.preventDefault();d.ondrop=e=>{e.preventDefault();go(e.dataTransfer.files)};f.onchange=()=>go(f.files);
async function go(files){t.textContent='Uploading...';const fd=new FormData();for(const x of files)fd.append('p',x,x.name);
const id=(await (await fetch('/run?mode='+q.value,{method:'POST',body:fd})).json()).id;
for(;;){const j=await (await fetch('/s/'+id)).json();t.innerHTML='<b style="font-size:22px">'+(j.done?'Finished. Drop another scan to redo.':'Working... you can leave this open')+'</b>';
 let h='<pre>'+j.log.join('\\n')+'</pre>';
 if(j.error)h+='<p class=w>'+j.error+'</p>';
 if(j.rep){const q=j.rep,u=(a,b,c)=>a+' x '+b+' x '+c+' mm';h='<p class=m>width x length x height</p><div class=big>'+u(q.bbox_x_mm,q.bbox_y_mm,q.height_mm)+'</div><p>quick model from '+q.photos_used+' photos, volume '+q.volume_cm3+' cm3</p>'
  +(q.detailed_height_mm?'<div class=big>Detailed: '+u(q.detailed_bbox_x_mm,q.detailed_bbox_y_mm,q.detailed_height_mm)+'</div>':'')
  +(q.warnings&&q.warnings.length?'<p class=w><b>To improve:</b><br>'+q.warnings.join('<br>')+'</p>':'')+'<p class=m>'+q.caveats.join('<br>')+'</p>'
  +'<img src="/f/'+id+'/diag_masks.jpg"><p class=m>One tile per photo: red = what was treated as the object, number = agreement with the other photos (low = object moved).</p><img src="/f/'+id+'/mask_example.jpg" hidden><p><a href="/f/'+id+'/result.zip"><b>Download 3D models (STL, OBJ, PLY) + report</b></a></p>'+'<p class=m>Something looks wrong? <a href="/f/'+id+'/diagnostic.zip">Download a small diagnostic file</a> (no photos) and send it.</p>'+h}
 r.innerHTML=h;if(j.rep&&j.rep.top_view&&!document.getElementById('tv'))mountHoles(id,j.rep.top_view);if(j.done)break;await new Promise(x=>setTimeout(x,1500))}}

function mountHoles(id,tv){const H=document.getElementById('holes');H.hidden=false;let list=tv.suggestions.map(s=>({x:s.x,y:s.y,d:s.d,depth:null}));
 H.innerHTML='<h3>Holes and thickness</h3><p class=m>Looking straight down at the object (millimetres). Click on the picture where a hole should be. Holes the scan already found are listed. Set each diameter, then cut them into the model.</p>'
  +'<div style="position:relative;display:inline-block;max-width:100%"><img id=tv src="/f/'+id+'/top_view.jpg" style="display:block;max-width:100%;cursor:crosshair"><canvas id=tvc style="position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none"></canvas></div>'
  +'<p class=m>New hole diameter <input id=hd type=number value=3 step=0.1 min=0.3 style="width:70px"> mm &nbsp; <label><input id=ht type=checkbox checked> through</label> <input id=hdp type=number value=2 step=0.5 min=0.5 style="width:60px"> mm deep</p>'
  +'<div id=hl></div><p class=m>Flat object (a circuit board)? The scan can only give an upper limit for the height of flat things. Real thickness (blank = leave as scanned): <input id=mh type=number step=0.1 min=0.2 style="width:70px"> mm</p>'
  +'<label class=b id=hcut style="cursor:pointer">Cut into model</label><p id=hres class=m></p>';
 const img=document.getElementById('tv'),cv=document.getElementById('tvc'),k=()=>img.clientWidth/tv.w;
 function draw(){cv.width=img.clientWidth;cv.height=img.clientHeight;const c=cv.getContext('2d');c.clearRect(0,0,cv.width,cv.height);
  list.forEach((h,i)=>{const X=(h.x-tv.x0)*tv.px_per_mm*k(),Y=(h.y-tv.y0)*tv.px_per_mm*k(),R=h.d/2*tv.px_per_mm*k();c.strokeStyle=h.depth?'#e8a400':'#00b8e6';c.lineWidth=2;c.beginPath();c.arc(X,Y,Math.max(R,3),0,7);c.stroke();c.fillStyle='#fff';c.font='12px monospace';c.fillText(i+1,X+R+3,Y-R)});
  document.getElementById('hl').innerHTML=list.map((h,i)=>'<div>#'+(i+1)+' x '+h.x.toFixed(1)+' y '+h.y.toFixed(1)+' diameter <input data-i='+i+' type=number step=0.1 value='+h.d+' style="width:70px"> mm '+(h.depth?'blind '+h.depth+' mm':'through')+' <a href="#" data-del='+i+'>remove</a></div>').join('')||'<p class=m>No holes yet.</p>'}
 img.onclick=e=>{const r=img.getBoundingClientRect(),px=(e.clientX-r.left)/k(),py=(e.clientY-r.top)/k();const through=document.getElementById('ht').checked;
  list.push({x:+(tv.x0+px/tv.px_per_mm).toFixed(2),y:+(tv.y0+py/tv.px_per_mm).toFixed(2),d:+document.getElementById('hd').value,depth:through?null:+document.getElementById('hdp').value});draw()};
 document.getElementById('hl').onclick=e=>{const i=e.target.dataset.del;if(i!==undefined){e.preventDefault();list.splice(+i,1);draw()}};
 document.getElementById('hl').oninput=e=>{const i=e.target.dataset.i;if(i!==undefined){list[+i].d=+e.target.value||list[+i].d;const c=cv.getContext('2d');draw()}};
 img.onload=draw;draw();window.onresize=draw;
 document.getElementById('hcut').onclick=async()=>{const o=document.getElementById('hres');o.textContent='Cutting...';
  const j=await (await fetch('/holes/'+id,{method:'POST',body:JSON.stringify({holes:list,max_height:+document.getElementById('mh').value||null})})).json();
  o.innerHTML=j.error?'<span class=w>'+j.error+'</span>':'Done: '+j.holes+' holes, size '+j.bbox_mm.join(' x ')+' mm, volume '+j.volume_cm3+' cm3. Files named <b>model_holes.*</b> are in <a href="/f/'+id+'/result.zip">the download</a>.'}}
</script>"""


def work(jid, items, mode):
    j = JOBS[jid]
    try:
        from . import recon
        out = os.path.join(WORK, jid, "out"); t0 = time.time(); log = lambda m: j["log"].append(f"[{int(time.time() - t0):4d}s] {m}"); ctx = {}
        if mode == "off": log("Detailed model switched off.")
        rep = recon.run(recon.read_input(items), out, log=log, ctx=ctx); CTX[jid] = (ctx, out)
        j["rep"] = rep; log("Quick model ready.")
        if mode == "off": j["done"] = True; return
        log("Building the detailed model with COLMAP (needs an NVIDIA GPU)…")
        try:
            from . import dense
            rep.update(dense.run_dense(ctx["cams"], ctx, out, log, mode=mode)); json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1); log("Detailed model ready.")
        except Exception as e:
            log("Detailed model skipped: " + str(e)[:500]); rep["detailed_error"] = str(e)[:500]
    except Exception as e:
        j["error"] = f"{type(e).__name__}: {e}"; j["log"].append(traceback.format_exc()[-600:])
    try: open(os.path.join(WORK, jid, "out", "log.txt"), "w", encoding="utf-8").write("\n".join(j["log"]))
    except Exception: pass
    j["done"] = True


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        p = self.path
        if p == "/info": return self._send(200, json.dumps({"url": lan_url()}).encode(), "application/json")
        if p == "/": return self._send(200, PAGE.encode(), "text/html")
        if p.startswith("/s/") and p[3:] in JOBS: return self._send(200, json.dumps(JOBS[p[3:]], default=float).encode(), "application/json")
        if p.startswith("/f/"):
            _, _, rid, name = p.split("/", 3)
            if not rid.isalnum() or "/" in name or ".." in name: return self._send(404, b"", "text/plain")
            out = os.path.join(WORK, rid, "out")
            if name == "diagnostic.zip":      # small bundle to send for troubleshooting: log, report, mask montage, top view (no photos)
                b = io.BytesIO()
                with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
                    for n in ("log.txt", "report.json", "diag_masks.jpg", "top_view.jpg", "mask_example.jpg"):
                        if os.path.isfile(os.path.join(out, n)): z.write(os.path.join(out, n), n)
                    if rid in JOBS: z.writestr("job_log_live.txt", "\n".join(JOBS[rid]["log"]))
                return self._send(200, b.getvalue(), "application/zip")
            if name == "result.zip":
                b = io.BytesIO()
                with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
                    for n in os.listdir(out): z.write(os.path.join(out, n), n)
                return self._send(200, b.getvalue(), "application/zip")
            fp = os.path.join(out, name)
            if os.path.isfile(fp): return self._send(200, open(fp, "rb").read(), "image/jpeg")
        self._send(404, b"", "text/plain")
    def do_POST(self):
        n = int(self.headers["Content-Length"])
        if self.path.startswith("/holes/"):
            jid = self.path.split("/")[2].split("?")[0]
            try:
                from . import recon
                body = json.loads(self.rfile.read(n)); ctx, out = CTX[jid]
                res = recon.apply_holes(ctx, body.get("holes", []), out, max_height=body.get("max_height") or None)
                return self._send(200, json.dumps(res).encode(), "application/json")
            except Exception as e:
                return self._send(200, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json")
        raw = b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + self.rfile.read(n)
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
        items = [(part.get_filename() or "photo.jpg", part.get_payload(decode=True)) for part in msg.iter_parts()]
        jid = str(int(time.time() * 1000)); os.makedirs(os.path.join(WORK, jid), exist_ok=True)
        JOBS[jid] = {"log": ["Received " + str(len(items)) + " file(s)"], "done": False}
        mode = self.path.split("mode=")[-1] if "mode=" in self.path else "fast"
        threading.Thread(target=work, args=(jid, items, mode if mode in ("fast", "balanced", "best", "off") else "fast"), daemon=True).start()
        self._send(200, json.dumps({"id": jid}).encode(), "application/json")


def lan_url():
    import socket
    try:
        k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); k.connect(("10.255.255.255", 1)); ip = k.getsockname()[0]; k.close()
        return f"http://{ip}:8766" if not ip.startswith("127.") else ""
    except Exception: return ""


def main():
    s = ThreadingHTTPServer(("0.0.0.0", 8766), H)
    threading.Timer(0.8, lambda: webbrowser.open("http://127.0.0.1:8766")).start()
    print("Scan3D running at http://127.0.0.1:8766  (close this window to quit)"); print("From a phone on the same Wi-Fi: " + (lan_url() or "(no network found)"))
    s.serve_forever()
