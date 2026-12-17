"""Synthetic 'PCB': 80 x 60 x 3 mm plate with two through holes (d 6 and 4). Checks the hull fills them, the top view
suggests them automatically, and apply_holes cuts them back."""
import sys, os, numpy as np, cv2, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("t0 = time.time()")[0]
src = src.replace("W, H, F = 2000, 1500, 1500.0", "W, H, F = 1600, 1200, 1200.0")
a = src.index("    # ellipsoid"); b = src.index("    img += np.random")
box = '''    lo = np.array([65, 105, -3.0]); hi = np.array([145, 165, 0.0]); holes = [((80, 120), 3.0), ((130, 150), 2.0)]
    inv = 1 / np.where(np.abs(rw) < 1e-9, 1e-9, rw); t1 = (lo - C) * inv; t2 = (hi - C) * inv
    tn = np.minimum(t1, t2).max(1); tf = np.maximum(t1, t2).min(1); cand = np.where((tf > np.maximum(tn, 0)))[0]
    tt = np.maximum(tn[cand], 0); done = np.zeros(len(cand), bool); col = np.zeros(len(cand), np.float32)
    for k in range(500):
        t = tt + k * .25; p = C + rw[cand] * t[:, None]
        inb = (t <= tf[cand]) & (p >= lo - 1e-6).all(1) & (p <= hi + 1e-6).all(1)
        inh = np.zeros(len(cand), bool)
        for (hx, hy), r in holes: inh |= (p[:, 0] - hx) ** 2 + (p[:, 1] - hy) ** 2 < r * r
        hit = inb & ~inh & ~done
        col[hit] = 40 + 20 * np.sin(p[hit, 0] * 1.3) * np.sin(p[hit, 1] * 1.1); done |= hit
        if done.all() or (t > tf[cand]).all(): break
    e = cand[done]; img[e] = col[done]
'''
src = src[:a] + box + src[b:]
src = src.replace("poses = [(az, el) for el in (20, 35, 50, 65) for az in range(0, 360, 30)] + [(0, 88)]", "poses = [(az, el) for el in (25, 45, 65) for az in range(0, 360, 30)] + [(0, 88), (90, 85)]")
exec(src)
from scan3d import recon
ctx = {}; rep = recon.run(imgs, "/tmp/o6", log=lambda m: None, ctx=ctx)
print("bbox", rep["bbox_x_mm"], rep["bbox_y_mm"], rep["height_mm"], "(truth 80 x 60 x 3)")
sug = rep["top_view"]["suggestions"]; print("auto-suggested holes (truth (80,120) d6, (130,150) d4):", sug)
vol0 = ctx["vol"].sum() * .5 ** 3 / 1000
res = recon.apply_holes(ctx, [dict(x=h["x"], y=h["y"], d=h["d"], depth=None) for h in sug] or [dict(x=80, y=120, d=6, depth=None)], "/tmp/o6")
print("volume cm3 before %.2f after %.2f (plate 14.4 minus holes %.2f = %.2f)" % (vol0, res["volume_cm3"], (np.pi * 9 + np.pi * 4) * 3 / 1000, 14.4 - (np.pi * 9 + np.pi * 4) * 3 / 1000))
