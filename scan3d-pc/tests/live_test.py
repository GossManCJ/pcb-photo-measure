"""Live offload check: render phone views at low and high angles, send them as preview frames to the PC logic, then as photos."""
import sys, os, time, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("np.random.seed(1)")[0]
exec(src)
from scan3d import live
ss = live.Session(lambda items, mode: "job1", "/tmp/live_test"); print("elev  tags  pose_el  pose_az  err")
for el in (12, 15, 20, 30, 50, 80):
    for az in (0, 120, 240):
        im = render(az, el, 380, .3); ok, b = cv2.imencode(".jpg", cv2.resize(im, (1280, 960)), [cv2.IMWRITE_JPEG_QUALITY, 72])
        t0 = time.time(); r = ss.frame(b.tobytes()); dt = (time.time() - t0) * 1000
        c = r.get("cur") or {}; print(f"{el:4d}  {r['n']}/6  {c.get('el', float('nan')):7.1f}  {c.get('az', float('nan')):7.1f}  {r['msg'][:40]!r} {dt:.0f}ms")
