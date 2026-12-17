"""30-tag ring sheet in live mode: sheet is switched automatically and low grazing views still give a pose."""
import sys, os, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("np.random.seed(1)")[0]
exec(src)
from scan3d import live, recon
def run(name):
    recon.use_sheet("legacy"); sheet[:] = 235
    for t, c in (recon.SHEET["tags"] if name == "a4" else {}).items() if False else []: pass
    recon.use_sheet("a4" if name == "a4" else "legacy")
    for t, c in recon.SHEET["tags"].items():
        x, y, s = int(c[0, 0]), int(c[0, 1]), int(round(c[1, 0] - c[0, 0]))
        sheet[y * PX:(y + s) * PX, x * PX:(x + s) * PX] = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(recon.DICT), t, s * PX)
    recon.use_sheet("legacy")                  # live must switch by itself
    ss = live.Session(lambda i, m: "j", "/tmp/live_test2"); out = []
    for el in (10, 12, 15, 20):
        for az in (0, 90, 180, 270):
            r = ss.frame(cv2.imencode(".jpg", cv2.resize(render(az, el, 380, .3), (1280, 960)))[1].tobytes()); out.append((r["n"], "cur" in r))
    print(name, "mean tags", np.mean([o[0] for o in out]).round(1), "pose ok", sum(o[1] for o in out), "/", len(out), "sheet", recon.SHEET["name"])
run("legacy"); run("a4")
