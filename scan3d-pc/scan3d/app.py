"""Double-click app: opens a page in your browser; drop the zip (or photos) from the phone scan, get a metric 3D model."""
import io, json, os, tempfile, threading, time, traceback, webbrowser, zipfile
import email.parser, email.policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORK = os.path.join(tempfile.gettempdir(), "scan3d_runs"); os.makedirs(WORK, exist_ok=True)
JOBS = {}
PAGE = """<!doctype html><meta charset=utf-8><title>Scan3D</title><meta name=viewport content="width=device-width">
<style>body{font:16px system-ui;background:#06261a;color:#eef6f0;margin:0;display:grid;place-items:center;min-height:100vh}
#d{border:3px dashed #3ddc84;border-radius:18px;padding:50px 30px;text-align:center;max-width:680px;width:90%}
.big{font-size:38px;font-weight:700;color:#3ddc84}a{color:#59d4ff}pre{text-align:left;background:#0003;padding:10px;border-radius:8px;max-height:180px;overflow:auto;font-size:13px}
.w{color:#ffc53d}img{max-width:100%;border-radius:8px}input{display:none}label{cursor:pointer}</style>
<div id=d><label><div id=t>Drop the scan .zip from your phone here<br><small>(or the photos; or click to choose)</small></div>
<input id=f type=file multiple></label><div id=r></div></div>
<script>
const f=document.getElementById('f'),d=document.getElementById('d'),r=document.getElementById('r'),t=document.getElementById('t');
d.ondragover=e=>e.preventDefault();d.ondrop=e=>{e.preventDefault();go(e.dataTransfer.files)};f.onchange=()=>go(f.files);
async function go(files){t.textContent='Uploading...';const fd=new FormData();for(const x of files)fd.append('p',x,x.name);
const id=(await (await fetch('/run',{method:'POST',body:fd})).json()).id;
for(;;){const j=await (await fetch('/s/'+id)).json();t.textContent=j.done?'Finished. Drop another scan to redo.':'Working... (a few minutes)';
 let h='<pre>'+j.log.join('\\n')+'</pre>';
 if(j.error)h+='<p class=w>'+j.error+'</p>';
 if(j.rep){const q=j.rep;h='<div class=big>'+q.bbox_x_mm+' x '+q.bbox_y_mm+' x '+q.height_mm+' mm</div><p>quick model (width x length x height) from '+q.photos_used+' photos, volume '+q.volume_cm3+' cm3</p><p class=w>'+q.caveats.join('<br>')+'</p>'+(q.detailed_height_mm?'<p class=big>Detailed: '+q.detailed_bbox_x_mm+' x '+q.detailed_bbox_y_mm+' x '+q.detailed_height_mm+' mm</p><p>(files model_detailed.*)</p>':'')+'<img src="/f/'+id+'/mask_example.jpg"><p><a href="/f/'+id+'/result.zip">Download 3D model (STL, OBJ, PLY) + report</a></p>'+h}
 r.innerHTML=h;if(j.done)break;await new Promise(x=>setTimeout(x,1500))}}
</script>"""


def work(jid, items):
    j = JOBS[jid]
    try:
        from . import recon
        out = os.path.join(WORK, jid, "out"); log = lambda m: j["log"].append(m); ctx = {}
        rep = recon.run(recon.read_input(items), out, log=log, ctx=ctx)
        j["rep"] = rep; log("Quick model ready. Building the detailed model with COLMAP (needs an NVIDIA GPU)…")
        try:
            from . import dense
            rep.update(dense.run_dense(ctx["cams"], ctx, out, log)); json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1); log("Detailed model ready.")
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
        threading.Thread(target=work, args=(jid, items), daemon=True).start()
        self._send(200, json.dumps({"id": jid}).encode(), "application/json")


def main():
    s = ThreadingHTTPServer(("127.0.0.1", 8766), H)
    threading.Timer(0.8, lambda: webbrowser.open("http://127.0.0.1:8766")).start()
    print("Scan3D running at http://127.0.0.1:8766  (close this window to quit)")
    s.serve_forever()
