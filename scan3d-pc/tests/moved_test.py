"""Object moved in some photos: the photos that disagree must be found and dropped, and the model must stay right."""
import sys, os, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("t0 = time.time()")[0]
src = src.replace("def render(az, el, dist, roll):", "def render(az, el, dist, roll, shift=0):\n    CEN = np.array([105 + shift, 145 - shift * .7, 0.0])")
src = src.replace("poses = [(az, el) for el in (20, 35, 50, 65) for az in range(0, 360, 30)] + [(0, 88)]", "poses = [(az, el) for el in (25, 45, 65) for az in range(0, 360, 30)]")
src = src.replace("render(az + 7 * (k % 3), el, 380 + 20 * (k % 2), .3 * (k % 5))", "render(az + 7 * (k % 3), el, 380 + 20 * (k % 2), .3 * (k % 5), shift=(14 if k in MOVED else 0))")
MOVED = set(int(v) for v in (sys.argv[1].split(",") if len(sys.argv) > 1 else "5,6,7,20,21".split(",")))
exec(src, {**globals(), "MOVED": MOVED, "__file__": __file__}) if False else None
ns = {"MOVED": MOVED, "__file__": __file__}; exec(src, ns)
recon = ns["recon"]; rep = recon.run(ns["imgs"], "/tmp/o8", log=print)
print("moved photos:", sorted(MOVED)); print({k: rep[k] for k in ("bbox_x_mm", "bbox_y_mm", "height_mm", "warnings")})
