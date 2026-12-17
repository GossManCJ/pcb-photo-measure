"""End to end over https: fake phone posts frames and photos, PC builds the model while they arrive."""
import sys, os, time, json, ssl, urllib.request, threading, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("np.random.seed(1)")[0]
exec(src)
import webbrowser; webbrowser.open = lambda *a, **k: None
from scan3d import app
threading.Thread(target=app.main, daemon=True).start()
for _ in range(60):          # wait until both ports answer instead of guessing a delay
    try:
        urllib.request.urlopen("http://127.0.0.1:8766/version", timeout=2).read(); import socket; socket.create_connection(("127.0.0.1", 8767), 2).close(); break
    except Exception: time.sleep(0.5)
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def call(path, body=None, base="https://127.0.0.1:8767"):
    return json.loads(urllib.request.urlopen(urllib.request.Request(base + path, data=body, method="POST" if body is not None else "GET"), context=ctx, timeout=120).read())
assert b"Live 3D scan" in urllib.request.urlopen("https://127.0.0.1:8767/live", context=ctx).read()
s = call("/live/new")["id"]; poses = [(az, el) for el in (20, 35, 50, 65) for az in range(0, 360, 30)] + [(0, 88)]
sent = 0
for k, (az, el) in enumerate(poses):
    im = render(az + 7 * (k % 3), el, 380 + 20 * (k % 2), .3 * (k % 5))
    for _ in range(3):
        fr = call("/live/frame?s=" + s, cv2.imencode(".jpg", cv2.resize(im, (1280, 960)), [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes())
    if fr["capture"]:
        r = call("/live/photo?s=" + s, cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()); sent += r["ok"]
print("photos kept", sent, "covered", len(fr["covered"]), "/", fr["total"])
for _ in range(60):
    st = call("/live/state", base="http://127.0.0.1:8766")
    if st.get("model") == "idle" and st.get("size"): break
    time.sleep(3)
print("state", st); assert st["size"] and abs(st["size"][0] - 60) < 3, st
f = call("/live/finish?s=" + s + "&mode=off", b""); print("finish", f)
time.sleep(15); print(call("/s/" + f["job"], base="http://127.0.0.1:8766")["log"][-2:])
print(urllib.request.urlopen("http://127.0.0.1:8766/qr.svg?u=https://1.2.3.4:8767/live").read()[:20])
