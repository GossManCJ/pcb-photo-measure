"""Double-click app: opens a page in your browser; drop the zip (or photos) from the phone scan, get a metric 3D model."""
import io, json, os, re, shutil, subprocess, sys, tempfile, threading, time, traceback, webbrowser, zipfile
import email.parser, email.policy, ssl, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORK = os.path.join(tempfile.gettempdir(), "scan3d_runs"); os.makedirs(WORK, exist_ok=True)
BOOT = time.time(); JOBS = {}; CTX = {}; HTTPS_PORT = 8767
PAGE = """<!doctype html><meta charset=utf-8><title>Scan3D</title><meta name=viewport content="width=device-width,initial-scale=1">
<style>*{box-sizing:border-box}body{font:16px system-ui,sans-serif;background:#eef4f7 linear-gradient(#d3e2e8 1px,transparent 1px) 0 0/48px 48px;color:#0a2230;margin:0;display:grid;place-items:center;min-height:100vh}
#d{position:relative;background:#fffc;border:1px solid #9fbac6;padding:36px 26px;text-align:center;max-width:720px;width:92%;margin:16px;box-shadow:inset 0 0 0 1px #fff,0 0 40px -18px #00b8e6}
#d::before{content:"SCAN3D // DROP ZONE";display:block;font:500 11px ui-monospace,Consolas,monospace;letter-spacing:.24em;color:#0079a1;margin-bottom:14px}
#d::after{content:"";position:absolute;left:0;top:0;height:2px;width:30%;background:linear-gradient(90deg,transparent,#00b8e6,transparent);animation:s 4s linear infinite}
@keyframes s{from{transform:translateX(-100%)}to{transform:translateX(340%)}}
.big{font:300 30px ui-monospace,Consolas,monospace;color:#0079a1;letter-spacing:.02em;margin:8px 0}a{color:#0079a1}pre{text-align:left;background:#0a22300d;border-left:2px solid #0079a1;padding:10px;max-height:200px;overflow:auto;font-size:13px}
.w{color:#b86e00}img{max-width:100%}input[type=file]{display:none}label.b{cursor:pointer;display:inline-block;background:#0079a1;color:#fff;font:500 13px ui-monospace,Consolas,monospace;letter-spacing:.1em;text-transform:uppercase;padding:16px 22px;margin:8px;box-shadow:0 0 18px -4px #00b8e6}
select{font:14px ui-monospace,Consolas,monospace;padding:10px;background:#fff;color:#0a2230;border:1px solid #9fbac6}.m{color:#4a6776;font-size:14px}
.pbar{height:16px;background:#9fbac644;border:1px solid #9fbac6;margin:10px 0 4px}.pbar i{display:block;height:100%;background:linear-gradient(90deg,#0079a1,#00b8e6);transition:width .6s}
.plabel{font:500 13px ui-monospace,Consolas,monospace;color:#0079a1;text-align:left}.steps{text-align:left;font-size:14px;margin:8px 0;padding-left:22px;color:#7a95a3}
.steps li.done{color:#2a8a4a}.steps li.done::marker{content:"\\2713  "}.steps li.running{color:#0079a1;font-weight:700}.steps li.running::marker{content:"\\25B6  "}.steps li.error{color:#c0392b;font-weight:700}.steps li.error::marker{content:"\\2717  "}.steps li.skip{color:#a9bcc6;text-decoration:line-through}.bn.warn{background:#fff6e0;border-color:#b86e00;color:#8a5300}
.bn{font:600 20px system-ui;padding:14px;margin:10px 0;border:1px solid #9fbac6}.bn.ok{background:#e4f6ea;border-color:#2a8a4a;color:#17622f}.bn.bad{background:#fdeceb;border-color:#c0392b;color:#8f2418}.bn.run{background:#e8f6fb;color:#0079a1}
.dl{display:block;margin-top:8px;background:#0079a1;color:#fff!important;text-decoration:none;font:600 17px system-ui;padding:14px}
details{text-align:left;margin:8px 0}details pre{white-space:pre-wrap}</style>
<div id=d><div id=t><b style="font-size:22px">Drop the scan .zip from your phone here</b></div>
<label class=b>Choose zip or photos<input id=f type=file multiple></label>
<p>Detail: <select id=q><option value=fast>Quick model + detailed model, fast (about 4 min, recommended)</option><option value=balanced>Quick + detailed model, balanced (about 17 min)</option><option value=best>Quick + detailed model, best (much slower)</option><option value=off>Quick model only, no detailed model (under 1 min)</option></select></p>
<p>Sheet: <select id=sh onchange="fetch('/pref?sheet='+this.value)"><option value=auto>detect automatically</option><option value=a4>30-tag ring, printed on A4</option><option value=a3>30-tag ring, printed on A3</option><option value=legacy>old 6-tag sheet</option></select></p>
<p class=m id=lan></p>
<div id=lv style="border:1px solid #9fbac6;padding:12px;margin:12px 0;text-align:left;display:none"><b>Live scan: PC does the thinking, phone is just the camera</b>
<div style="display:flex;gap:16px;align-items:center;flex-wrap:wrap"><img id=qr width=150 height=150 alt="">
<div class=m>Scan the code with the phone camera, or open <b id=lvu></b>.<br>First time only the phone warns about the certificate: tap <b>Advanced</b>, then <b>Proceed</b> (the PC made its own certificate; nothing leaves your Wi-Fi).<br><span id=lvs></span></div></div></div>
<div id=prg></div><div id=v3w hidden><canvas id=v3 style="width:100%;height:300px;display:block;border:1px solid #9fbac6;touch-action:none"></canvas><p class=m>3D preview: drag to turn, scroll to zoom. It updates as the model improves.</p></div>
<div id=r></div><div id=upd class=bn hidden style="font-size:15px;font-weight:400;background:#fff6e0;border-color:#b86e00"></div><p class=m id=ver style="font-size:12px"></p><div id=holes hidden></div></div>
<script>
//VIEWER//
let V3=null,v3ver='';function show3d(url,ver){if(ver===v3ver)return;v3ver=ver;document.getElementById('v3w').hidden=false;V3=V3||Viewer(document.getElementById('v3'));loadMesh(V3,url+'?v='+ver)}
fetch('/version').then(x=>x.json()).then(j=>{const E=document.getElementById('ver');window.__ver=j.version;let bad=0;
 const show=()=>{E.innerHTML='Scan3D version <b>'+j.version+'</b> · started '+j.started+' · <span id=hbd style="color:#2a8a4a">&#9679; live</span>'};show();
 setInterval(async()=>{try{const k=await (await fetch('/version',{cache:'no-store'})).json();bad=0;if(k.version!==window.__ver||k.boot!==j.boot){if(!window.__busy)location.reload();else E.innerHTML='<b style="color:#c0392b">A newer Scan3D is running. Reload this page.</b>';return}
  const h=document.getElementById('hbd');if(h){h.style.color='#2a8a4a';h.innerHTML='&#9679; live'}}catch(e){if(++bad>=2){const h=document.getElementById('hbd');if(h){h.style.color='#c0392b';h.innerHTML='&#9679; lost contact with Scan3D (was it closed?)'}}}},3000)});
(async()=>{try{const u=await (await fetch('/update/check')).json(),E=document.getElementById('upd');if(u.available){E.hidden=false;E.innerHTML='<b>A newer Scan3D is available</b> ('+u.latest+', yours is '+u.cur+'). <button id=updb style="font:600 14px system-ui;padding:8px 14px;cursor:pointer">Update now (one click)</button> <span id=updm></span>';
 document.getElementById('updb').onclick=async()=>{const m=document.getElementById('updm');m.textContent='Downloading...';const r=await (await fetch('/update/apply',{method:'POST'})).json();if(r.error){m.textContent=r.error;return}
  for(let i=0;i<120;i++){await new Promise(x=>setTimeout(x,2000));try{const k=await (await fetch('/version',{cache:'no-store'})).json();if(k.boot!==window.__boot0&&window.__boot0){location.reload();return}m.textContent=r.msg||'Restarting...'}catch(e){m.textContent='Restarting...'}}}}}catch(e){}})();
fetch('/version').then(x=>x.json()).then(j=>window.__boot0=j.boot);
fetch('/pref').then(x=>x.json()).then(j=>{document.getElementById('sh').value=j.sheet}).catch(()=>{});
const f=document.getElementById('f'),d=document.getElementById('d'),r=document.getElementById('r'),t=document.getElementById('t'),q=document.getElementById('q');
fetch('/info').then(x=>x.json()).then(j=>{if(!j.live)return;document.getElementById('lv').style.display='block';document.getElementById('lvu').textContent=j.live;
 document.getElementById('qr').src='/qr.svg?u='+encodeURIComponent(j.live);
 setInterval(async()=>{try{const s=await (await fetch('/live/state')).json(),o=document.getElementById('lvs');if(!s.sessions){o.textContent=s.lastage!=null?'Phone disconnected (last seen '+Math.round(s.lastage)+' s ago). Waiting for it...':'Waiting for the phone...';return}
  o.innerHTML='<b>Phone connected</b> <span style="color:#2a8a4a">&#9679; heartbeat '+Math.round(s.age)+' s</span>: '+s.photos+' photos, '+s.covered+'/'+s.total+' angles.'+(s.size&&s.size[0]?' Model so far: <b>'+s.size.join(' x ')+' mm</b>':'')+(s.job?' Detailed model running below.':'')+(s.model==='building'?' (updating model...)':'');
  if(s.job&&!window.__liveJob){window.__liveJob=1;follow(s.job)}if(s.ver&&!s.job)show3d('/mesh/live/'+s.sid,'L'+s.ver)}catch(e){}},1500)});
fetch('/info').then(x=>x.json()).then(j=>{document.getElementById('lan').innerHTML=j.url?'Phone on the same Wi-Fi? Open <b>'+j.url+'</b> on it and choose the saved zip, no cable needed.':''});
d.ondragover=e=>e.preventDefault();d.ondrop=e=>{e.preventDefault();go(e.dataTransfer.files)};f.onchange=()=>go(f.files);
async function go(files){window.__busy=1;t.textContent='Uploading...';const fd=new FormData();for(const x of files)fd.append('p',x,x.name);
const id=(await (await fetch('/run?mode='+q.value+'&sheet='+document.getElementById('sh').value,{method:'POST',body:fd})).json()).id;follow(id)}
async function follow(id){window.__busy=1;
for(;;){const j=await (await fetch('/s/'+id)).json();
 t.innerHTML=j.error?'<div class="bn bad">Something went wrong</div>':j.done&&(j.detailed_error||(j.rep&&j.rep.detailed_error))?'<div class="bn warn">Quick model ready. The detailed model could not be built (details below).<a class=dl href="/f/'+id+'/result.zip">Download the quick model</a></div>':j.done?'<div class="bn ok">Done. Your 3D model is ready.<a class=dl href="/f/'+id+'/result.zip">Download STL, OBJ, PLY and report</a></div>':'<div class="bn run">Working... you can leave this open</div>';
 document.getElementById('prg').innerHTML=progressHTML(j.view,j.done,j.error)+(!j.done&&j.idle>240?'<div class="bn warn" style="font-size:15px">No news from the worker for '+Math.round(j.idle/60)+' min. Heavy steps can be quiet, but if the GPU/COLMAP window is gone, close Scan3D and start again (your photos stay in the phone zip).</div>':'');if(j.mesh_ver)show3d('/mesh/'+id,j.mesh_ver);
 let h='<details'+(j.error||j.detailed_error?' open':'')+'><summary>Technical log</summary><pre>'+j.log.join('\\n')+'</pre></details>';
 if(j.error)h='<p class=w><b>'+j.error+'</b></p>'+h;if(j.rep&&j.rep.detailed_error)h='<p class=w><b>The detailed model could not be built, so the quick model is shown. '+j.rep.detailed_error+'</b></p>'+h;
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


class QuietServer(ThreadingHTTPServer):
    """Phones abort connections all the time (certificate warning, screen off): that is not an error worth a traceback."""
    allow_reuse_address = sys.platform != "win32"      # on Windows SO_REUSEADDR lets a second copy bind a port that is already in use, so an old Scan3D kept answering
    def server_bind(self):
        if sys.platform == "win32":
            import socket; self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
    def handle_error(self, request, client_address):
        import sys
        e = sys.exc_info()[1]
        if isinstance(e, (ConnectionError, ssl.SSLError, TimeoutError, BrokenPipeError)) or getattr(e, "winerror", None) in (10053, 10054, 10038): return
        super().handle_error(request, client_address)


def work(jid, items, mode, sheet="auto"):
    j = JOBS[jid]
    try:
        from . import progress
        from . import recon
        out = os.path.join(WORK, jid, "out"); t0 = time.time(); log = lambda m: (j.__setitem__("t_last", time.time()), progress.on_log(j, m[1:]) if m.startswith("@") else (j["log"].append(f"[{int(time.time() - t0):4d}s] {m}"), progress.on_log(j, m.strip()))); ctx = {}
        if mode == "off": log("Detailed model switched off.")
        rep = recon.run(recon.read_input(items), out, log=log, ctx=ctx, sheet=sheet); CTX[jid] = (ctx, out)
        j["rep"] = rep; log("Quick model ready.")
        if mode == "off": j["done"] = True; return
        log("Building the detailed model with COLMAP (needs an NVIDIA GPU)…")
        try:
            from . import dense
            rep.update(dense.run_dense(ctx["cams"], ctx, out, log, mode=mode)); json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1); log("Detailed model ready.")
        except Exception as e:
            log("Detailed model skipped: " + str(e)[:500]); rep["detailed_error"] = j["detailed_error"] = str(e)[:500]
    except Exception as e:
        j["error"] = f"{type(e).__name__}: {e}"; j["log"].append(traceback.format_exc()[-600:])
    try: open(os.path.join(WORK, jid, "out", "log.txt"), "w", encoding="utf-8").write("\n".join(j["log"]))
    except Exception: pass
    j["done"] = True


def _viewer():
    from .progress import VIEWER_JS
    return VIEWER_JS


def _mesh_file(out):
    for n in ("model_detailed.ply", "model.ply"):
        f = os.path.join(out, n)
        if os.path.isfile(f): return f
    return ""


def start_job(items, mode, sheet="auto"):
    jid = str(int(time.time() * 1000)); os.makedirs(os.path.join(WORK, jid), exist_ok=True)
    JOBS[jid] = {"log": ["Received " + str(len(items)) + " photo(s)"], "done": False, "t_last": time.time()}
    from . import progress; progress.init(JOBS[jid], mode != "off")
    threading.Thread(target=work, args=(jid, items, mode if mode in ("fast", "balanced", "best", "off") else "fast", sheet), daemon=True).start()
    return jid


def live_sessions():
    from . import live
    return live


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, body, ctype):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "no-store"); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        p = self.path
        if p.split("?")[0] == "/pref" and "sheet=" not in p:
            from . import recon; return self._send(200, json.dumps(recon.PREF).encode(), "application/json")
        if p.startswith("/pref?sheet="):
            v = p.split("=")[-1]
            from . import recon
            if v in ("a4", "a3", "legacy", "auto"):
                recon.PREF["sheet"] = v
                if v in ("a4", "a3"): recon.PREF["ring"] = v
            return self._send(200, b"{}", "application/json")
        if p.split("?")[0] == "/version": return self._send(200, json.dumps(version_info()).encode(), "application/json")
        if p.split("?")[0] == "/update/check": return self._send(200, json.dumps(update_state()).encode(), "application/json")
        if p == "/info": return self._send(200, json.dumps({"url": lan_url(), "live": lan_url(True)}).encode(), "application/json")
        if p.startswith("/qr.svg"):
            try:
                import segno
                u = urllib.parse.parse_qs(urllib.parse.urlparse(p).query).get("u", [""])[0]; b = io.BytesIO()
                segno.make(u, error="m").save(b, kind="svg", scale=6, border=2); return self._send(200, b.getvalue(), "image/svg+xml")
            except Exception: return self._send(404, b"", "text/plain")
        if p.split("?")[0] == "/live":
            from .live_page import LIVE_PAGE
            return self._send(200, LIVE_PAGE.replace("//VIEWER//", _viewer()).encode(), "text/html")
        if p.startswith("/live/"):
            L = live_sessions(); q = urllib.parse.parse_qs(urllib.parse.urlparse(p).query); route = p.split("?")[0]
            if route == "/live/new":
                s = L.new_session(start_job, WORK); return self._send(200, json.dumps(dict(id=s.id, **L.config())).encode(), "application/json")
            if route == "/live/state":
                allss = list(L.SESSIONS.values()); ss = [s for s in allss if time.time() - s.last_seen < 20]
                if not ss: return self._send(200, json.dumps(dict(sessions=0, lastage=(min(time.time() - s.last_seen for s in allss) if allss else None))).encode(), "application/json")
                s = max(ss, key=lambda x: (x.model["job"] is not None, len(x.photos) > 0, x.last_seen)); b = s.state_brief(); m = b["model"]; ver = s.model.get("ver", 0); sid = s.id
                return self._send(200, json.dumps(dict(sessions=len(ss), photos=b["photos"], covered=len(b["covered"]), total=b["total"], size=m["size"], model=m["state"], job=m["job"], ver=ver, sid=sid, age=time.time() - s.last_seen)).encode(), "application/json")
            if route == "/live/ping":
                sid = q.get("s", [""])[0]; s = L.SESSIONS.get(sid)
                if s: s.last_seen = time.time()
                return self._send(200, json.dumps(dict(ok=True, known=bool(s) if sid else True, **version_info())).encode(), "application/json")
            return self._send(404, b"", "text/plain")
        if p == "/": return self._send(200, PAGE.replace("//VIEWER//", __import__("scan3d.progress", fromlist=["x"]).VIEWER_JS if False else _viewer()).encode(), "text/html")
        if p.startswith("/s/") and p[3:] in JOBS:
            from . import progress; j = JOBS[p[3:]]; out = os.path.join(WORK, p[3:], "out"); mp = _mesh_file(out)
            return self._send(200, json.dumps(dict(j, idle=(0 if j.get("done") else time.time() - j.get("t_last", time.time())), view=progress.view(j), mesh_ver=(os.path.basename(mp) + str(int(os.path.getmtime(mp)))) if mp else ""), default=float).encode(), "application/json")
        if p.startswith("/mesh/"):
            from . import progress; parts = p.split("?")[0].split("/")[2:]
            try:
                if parts[0] == "live": mp = os.path.join(live_sessions().SESSIONS[parts[1]].dir, "quick", "model.ply")
                else: mp = _mesh_file(os.path.join(WORK, parts[0], "out"))
                return self._send(200, progress.pack_mesh(mp), "application/octet-stream")
            except Exception: return self._send(404, b"", "text/plain")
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
        if self.path.split("?")[0] == "/shutdown":      # a newer Scan3D asks the old one to quit (same PC only)
            if self.client_address[0] not in ("127.0.0.1", "::1", lan_ip()): return self._send(403, b"", "text/plain")
            self._send(200, b'{"bye":true}', "application/json"); threading.Timer(0.3, lambda: os._exit(0)).start(); return
        n = int(self.headers.get("Content-Length") or 0)
        if self.path.split("?")[0] == "/update/apply":
            if self.client_address[0] not in ("127.0.0.1", "::1", lan_ip()): return self._send(403, b"", "text/plain")
            return self._send(200, json.dumps(apply_update()).encode(), "application/json")
        if self.path.startswith("/live/"):
            L = live_sessions(); q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); route = self.path.split("?")[0]; body = self.rfile.read(n)
            s = L.SESSIONS.get(q.get("s", [""])[0])
            if not s: return self._send(200, b'{"error":"unknown session"}', "application/json")
            try:
                if route == "/live/frame": res = s.frame(body)
                elif route == "/live/photo": res = s.photo(body)
                elif route == "/live/finish": res = s.finish(q.get("mode", ["fast"])[0])
                else: return self._send(404, b"", "text/plain")
            except Exception as e:
                traceback.print_exc(); res = {"error": f"{type(e).__name__}: {e}"}
            return self._send(200, json.dumps(res, default=float).encode(), "application/json")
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
        from urllib.parse import urlparse, parse_qs
        qs = parse_qs(urlparse(self.path).query); mode = (qs.get("mode") or ["fast"])[0]; sheet = (qs.get("sheet") or ["auto"])[0]
        jid = start_job(items, mode, sheet if sheet in ("auto", "a4", "a3", "legacy") else "auto")
        self._send(200, json.dumps({"id": jid}).encode(), "application/json")


def version_info():
    from .buildinfo import VERSION, SHA
    return {"app": "Scan3D", "version": VERSION, "sha": SHA, "started": time.strftime("%Y-%m-%d %H:%M", time.localtime(BOOT)), "boot": BOOT}


def _listening_pids(port):
    """Windows: pids listening on a port (via netstat). Elsewhere: none."""
    if sys.platform != "win32": return []
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, creationflags=0x08000000).stdout
        return sorted({int(l.split()[-1]) for l in out.splitlines() if f":{port} " in l and "LISTENING" in l})
    except Exception: return []


def _wait_free(port, secs):
    """Poll every 0.1 s until nothing accepts connections on the port."""
    import socket; t = time.time()
    while time.time() - t < secs:
        k = socket.socket(); k.settimeout(0.3)
        try: k.connect(("127.0.0.1", port))
        except OSError: return True
        finally: k.close()
        time.sleep(0.1)
    return False


def take_over(port):
    """Something already uses our port. If it is an older Scan3D, ask it to quit, and if it will not, end it. Returns True when it was an older Scan3D."""
    import urllib.request
    old = False; sch = "https" if port == HTTPS_PORT else "http"; kw = {"context": ssl._create_unverified_context()} if sch == "https" else {}
    try:
        info = json.loads(urllib.request.urlopen(f"{sch}://127.0.0.1:{port}/version", timeout=2, **kw).read()); old = info.get("app") == "Scan3D"
    except Exception:
        try: old = b"<title>Scan3D" in urllib.request.urlopen(f"{sch}://127.0.0.1:{port}/", timeout=2, **kw).read(4000)   # a version from before /version existed
        except Exception: old = False
    if not old: return False
    print("An older Scan3D is still running. Replacing it...")
    try: urllib.request.urlopen(urllib.request.Request(f"{sch}://127.0.0.1:{port}/shutdown", data=b"", method="POST"), timeout=2, **kw).read()
    except Exception: pass
    if not _wait_free(port, 4):
        for pid in _listening_pids(port):
            if pid != os.getpid(): subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=_NOWIN)
        _wait_free(port, 4)
    return True


def bind(port, fatal=True):
    for attempt in range(3):
        try: return QuietServer(("0.0.0.0", port), H)
        except OSError as e:
            if attempt == 2 or not take_over(port): raise (SystemExit if fatal else OSError)(f"Port {port} is in use by another program ({e}). Close it and start Scan3D again.")
    return None


REPO = "gossmancj/pcb-photo-measure"; UPD = {"at": 0, "res": {"available": False}, "busy": False}
_NOWIN = 0x08000000


def update_state(force=False):
    """Ask GitHub which build the 'scan3d-latest' release holds (CI writes 'build:<sha7>' in its text). Cached 10 minutes."""
    from .buildinfo import SHA
    if not force and time.time() - UPD["at"] < 600: return UPD["res"]
    UPD["at"] = time.time(); res = {"available": False, "cur": SHA}
    try:
        import urllib.request
        r = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/tags/scan3d-latest", headers={"User-Agent": "Scan3D"}), timeout=6).read())
        m = re.search(r"build:([0-9a-f]{7})", r.get("body") or ""); url = next((a["browser_download_url"] for a in r.get("assets", []) if a["name"] == "Scan3D.exe"), "")
        if m and url: res.update(latest=m.group(1), url=url, available=SHA != "dev" and m.group(1) != SHA and bool(getattr(sys, "frozen", False)))
    except Exception as e: res["error"] = str(e)[:200]
    UPD["res"] = res; return res


def apply_update():
    """Download the new exe next to this one, swap it in (a running exe can be renamed on Windows), start it. The new one takes the ports over."""
    if not getattr(sys, "frozen", False): return {"error": "This is a developer run, not Scan3D.exe, so it cannot update itself."}
    u = update_state(True)
    if not u.get("available"): return {"error": "Already up to date."}
    if UPD["busy"]: return {"msg": "Already updating..."}
    UPD["busy"] = True
    def job():
        exe = os.path.abspath(sys.executable); new = exe + ".new"; old = exe + ".old"
        try:
            import urllib.request
            with urllib.request.urlopen(urllib.request.Request(u["url"], headers={"User-Agent": "Scan3D"}), timeout=60) as r, open(new, "wb") as f: shutil.copyfileobj(r, f)
            if os.path.getsize(new) < 5_000_000 or open(new, "rb").read(2) != b"MZ": raise RuntimeError("download looks wrong")
            if os.path.exists(old): os.remove(old)
            os.replace(exe, old); os.replace(new, exe)
            subprocess.Popen([exe], cwd=os.path.dirname(exe), creationflags=0x10)    # new console window
            time.sleep(1.0); os._exit(0)
        except Exception as e:
            UPD["busy"] = False; UPD["res"] = dict(UPD["res"], error="Update failed: " + str(e)[:150]); print("Update failed:", e)
            try:
                if os.path.exists(old) and not os.path.exists(exe): os.replace(old, exe)
            except Exception: pass
    threading.Thread(target=job, daemon=True).start()
    return {"msg": "Downloading the new version, Scan3D will restart by itself..."}


def ensure_installed():
    """Scan3D.exe double-clicked from anywhere (Downloads...) installs itself to one place, makes Start-menu and Desktop shortcuts,
    replaces whatever installed/running copy is there and starts that one. So there is only ever one Scan3D to run."""
    if not getattr(sys, "frozen", False) or os.environ.get("SCAN3D_NO_INSTALL") or sys.platform != "win32": return
    try:
        dest_dir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Scan3D"); dest = os.path.join(dest_dir, "Scan3D.exe"); me = os.path.abspath(sys.executable)
        if os.path.normcase(me) == os.path.normcase(dest):
            for x in (dest + ".old", dest + ".new"):
                try: os.remove(x)
                except OSError: pass
            return
        os.makedirs(dest_dir, exist_ok=True); print("Installing Scan3D to " + dest_dir + " ...")
        for port in (8766, HTTPS_PORT): take_over(port)
        if os.path.exists(dest):
            try: os.replace(dest, dest + ".old")
            except OSError: pass
        shutil.copy2(me, dest)
        ps = ("$s=New-Object -ComObject WScript.Shell;foreach($d in @([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('Desktop'))){$l=$s.CreateShortcut((Join-Path $d 'Scan3D.lnk'));"
              "$l.TargetPath='%s';$l.WorkingDirectory='%s';$l.Save()}" % (dest, dest_dir))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=_NOWIN, timeout=30)
        subprocess.Popen([dest], cwd=dest_dir, creationflags=0x10)
        print("Installed. Use the Scan3D shortcut on the Desktop or in the Start menu from now on. You can delete this downloaded copy."); time.sleep(2.5); os._exit(0)
    except Exception as e:
        print("Could not install (running from here instead):", e)


def lan_ip():
    import socket
    try:
        k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); k.connect(("10.255.255.255", 1)); ip = k.getsockname()[0]; k.close()
        return "" if ip.startswith("127.") else ip
    except Exception: return ""


def lan_url(live=False):
    ip = lan_ip()
    if not ip: return ""
    return f"https://{ip}:{HTTPS_PORT}/live" if live else f"http://{ip}:8766"


def main():
    ensure_installed()
    s = bind(8766); s.daemon_threads = True
    try:
        from .certs import make_cert
        cert, key = make_cert(WORK, lan_ip())
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(cert, key)
        hs = bind(HTTPS_PORT, fatal=False); hs.daemon_threads = True; hs.socket = ctx.wrap_socket(hs.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=hs.serve_forever, daemon=True).start()
    except Exception as e:
        print("Live phone camera mode unavailable (HTTPS failed):", e)
    if not os.environ.get("SCAN3D_NO_BROWSER"): threading.Timer(0.8, lambda: webbrowser.open("http://127.0.0.1:8766")).start()
    threading.Thread(target=update_state, daemon=True).start()
    print("Scan3D " + version_info()["version"] + " running at http://127.0.0.1:8766  (close this window to quit)"); print("From a phone on the same Wi-Fi: " + (lan_url() or "(no network found)"))
    print("Live scan with the phone camera: " + (lan_url(True) or "(no network found)"))
    s.serve_forever()
