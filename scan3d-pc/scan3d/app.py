"""Double-click app: opens a page in your browser; drop the zip (or photos) from the phone scan, get a metric 3D model."""
import io, json, os, tempfile, threading, time, traceback, webbrowser, zipfile
import email.parser, email.policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORK = os.path.join(tempfile.gettempdir(), "scan3d_runs"); os.makedirs(WORK, exist_ok=True)
JOBS = {}
PAGE = """<!doctype html><meta charset=utf-8><title>Scan3D</title><meta name=viewport content="width=device-width,initial-scale=1">
<style>body{font:16px system-ui;background:#06261a;color:#eef6f0;margin:0;display:grid;place-items:center;min-height:100vh}
#d{border:3px dashed #3ddc84;border-radius:18px;padding:36px 26px;text-align:center;max-width:720px;width:92%;margin:16px}
.big{font-size:34px;font-weight:700;color:#3ddc84}a{color:#59d4ff}pre{text-align:left;background:#0003;padding:10px;border-radius:8px;max-height:200px;overflow:auto;font-size:13px}
.w{color:#ffc53d}img{max-width:100%;border-radius:8px}input[type=file]{display:none}label.b{cursor:pointer;display:inline-block;background:#e8b44a;color:#1b1305;font-weight:700;padding:14px 22px;border-radius:12px;margin:8px}
select{font-size:16px;padding:8px;border-radius:8px;background:#0a3324;color:#eef6f0;border:1px solid #1f5c43}.m{color:#a7c6b4;font-size:14px}</style>
<div id=d><div id=t><b style="font-size:22px">Drop the scan .zip from your phone here</b></div>
<label class=b>Choose zip or photos<input id=f type=file multiple></label>
<p>Detail: <select id=q><option value=balanced>Balanced (about 10 min)</option><option value=fast>Fast (about 5 min)</option><option value=best>Best (20+ min)</option><option value=off>Quick model only (1 min)</option></select></p>
<p class=m id=lan></p><div id=r></div></div>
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
  +'<img src="/f/'+id+'/mask_example.jpg"><p class=m>Red = what was treated as the object in one photo.</p><p><a href="/f/'+id+'/result.zip"><b>Download 3D models (STL, OBJ, PLY) + report</b></a></p>'+h}
 r.innerHTML=h;if(j.done)break;await new Promise(x=>setTimeout(x,1500))}}
</script>"""


def work(jid, items, mode):
    j = JOBS[jid]
    try:
        from . import recon
        out = os.path.join(WORK, jid, "out"); log = lambda m: j["log"].append(m); ctx = {}
        if mode == "off": log("Detailed model switched off.")
        rep = recon.run(recon.read_input(items), out, log=log, ctx=ctx)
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
        raw = b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + self.rfile.read(n)
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
        items = [(part.get_filename() or "photo.jpg", part.get_payload(decode=True)) for part in msg.iter_parts()]
        jid = str(int(time.time() * 1000)); os.makedirs(os.path.join(WORK, jid), exist_ok=True)
        JOBS[jid] = {"log": ["Received " + str(len(items)) + " file(s)"], "done": False}
        mode = self.path.split("mode=")[-1] if "mode=" in self.path else "balanced"
        threading.Thread(target=work, args=(jid, items, mode if mode in ("fast", "balanced", "best", "off") else "balanced"), daemon=True).start()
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
