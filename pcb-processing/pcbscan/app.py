"""Double-click app: opens a page in your browser; drop photos on it, get dimensions + 3D files."""
import email.parser, email.policy, io, json, os, tempfile, threading, webbrowser, zipfile, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .run import run_measure

WORK = os.path.join(tempfile.gettempdir(), "pcbscan_runs"); os.makedirs(WORK, exist_ok=True)
CALIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "calib.json")
PAGE = """<!doctype html><meta charset=utf-8><title>PCB Scan</title><meta name=viewport content="width=device-width">
<style>body{font:16px system-ui;background:#0f1720;color:#e8eef5;margin:0;display:grid;place-items:center;min-height:100vh}
#d{border:3px dashed #3ddc97;border-radius:18px;padding:60px 40px;text-align:center;max-width:640px;width:90%}
.big{font-size:44px;font-weight:700;color:#3ddc97}.hint{color:#f5b942;margin:2px}a{color:#7cc4ff}img{max-width:100%;border-radius:8px}
input{display:none}label{cursor:pointer}</style>
<div id=d><label><div id=t>Drop your PCB photos here<br><small>(or click to choose)</small></div>
<input id=f type=file accept=image/* multiple></label><div id=r></div></div>
<script>
const d=document.getElementById('d'),f=document.getElementById('f'),r=document.getElementById('r'),t=document.getElementById('t');
d.ondragover=e=>{e.preventDefault()};d.ondrop=e=>{e.preventDefault();go(e.dataTransfer.files)};f.onchange=()=>go(f.files);
async function go(files){t.textContent='Measuring '+files.length+' photos...';const fd=new FormData();for(const x of files)fd.append('p',x);
const j=await (await fetch('/m',{method:'POST',body:fd})).json();t.innerHTML='Drop more photos to redo';
if(!j.fused){r.innerHTML='<p>No usable photo.</p>'+j.photos.map(p=>p.quality.hints.map(h=>'<p class=hint>'+p.file+': '+h+'</p>').join('')).join('');return}
const u=j.fused;r.innerHTML='<div class=big>'+u.length_mm.toFixed(2)+' x '+u.width_mm.toFixed(2)+' mm</div><p>from '+u.n_photos+' photos, spread '+Math.max(u.length_spread_mm,u.width_spread_mm).toFixed(2)+' mm. Thickness assumed '+j.thickness_mm_assumed+' mm.</p>'+
j.photos.map(p=>p.quality.hints.map(h=>'<p class=hint>'+p.file+': '+h+'</p>').join('')).join('')+
'<img src="/f/'+j.id+'/overlay.jpg"><p><a href="/f/'+j.id+'/result.zip">Download 3D model + report</a></p>'}
</script>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == "/": return self._send(200, PAGE.encode(), "text/html")
        if self.path.startswith("/f/"):
            _, _, rid, name = self.path.split("/", 3)
            if not rid.isalnum() or "/" in name or ".." in name: return self._send(404, b"", "text/plain")
            fp = os.path.join(WORK, rid, name)
            if name == "result.zip":
                b = io.BytesIO()
                with zipfile.ZipFile(b, "w") as z:
                    for n in os.listdir(os.path.join(WORK, rid, "out")): z.write(os.path.join(WORK, rid, "out", n), n)
                return self._send(200, b.getvalue(), "application/zip")
            fp = os.path.join(WORK, rid, "out", name)
            if os.path.isfile(fp): return self._send(200, open(fp, "rb").read(), "image/jpeg")
        self._send(404, b"", "text/plain")
    def do_POST(self):
        n = int(self.headers["Content-Length"])
        raw = b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + self.rfile.read(n)
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
        items = [(part.get_filename() or "photo", part.get_payload(decode=True)) for part in msg.iter_parts()]
        rid = str(int(time.time() * 1000)); d = os.path.join(WORK, rid); os.makedirs(d)
        paths = []
        for i, (_, data) in enumerate(items):
            p = os.path.join(d, f"{i}.jpg"); open(p, "wb").write(data); paths.append(p)
        from . import capture
        cal = capture.load_calib(CALIB) if os.path.exists(CALIB) else None
        res = run_measure(paths, os.path.join(d, "out"), cal)
        for i, ph in enumerate(res["photos"]): ph["file"] = items[i][0]
        res["id"] = rid
        self._send(200, json.dumps(res, default=float).encode(), "application/json")


def main():
    s = ThreadingHTTPServer(("127.0.0.1", 8765), H)
    threading.Timer(0.8, lambda: webbrowser.open("http://127.0.0.1:8765")).start()
    print("PCB Scan running at http://127.0.0.1:8765  (close this window to quit)")
    s.serve_forever()


if __name__ == "__main__":
    main()
