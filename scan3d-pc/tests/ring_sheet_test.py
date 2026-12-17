"""New 30-tag ring sheet (A4): synthetic scan with low camera angles; Scan3D must find tags, pick the sheet and recover the 60 x 100 mm dome."""
import sys, os, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("t0 = time.time()")[0]
a = src.index("for i, (x, y) in recon.TL.items():"); b = src.index("cv2.line(sheet")
src = src[:a] + '''from scan3d.sheets import SHEETS
for i, c in SHEETS["a4"]["tags"].items():
    sz = int(round((c[1][0] - c[0][0]) * PX)); m = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(recon.DICT), i, sz)
    x, y = int(round(c[0][0] * PX)), int(round(c[0][1] * PX)); sheet[y:y + sz, x:x + sz] = m
''' + src[b:]
src = src.replace("cv2.line(sheet, (550, 2500), (1550, 2500), 30, 3); cv2.line(sheet, (150, 900), (150, 1900), 30, 3)\n", "")
src = src.replace("[105, 137.5, 0.0]", "[105, 148.5, 0.0]").replace("CEN = np.array([105, 145, 0.0])", "CEN = np.array([105, 148.5, 0.0])")
src = src.replace("poses = [(az, el) for el in (20, 35, 50, 65) for az in range(0, 360, 30)] + [(0, 88)]", "poses = [(az, el) for el in (12, 20, 35, 55) for az in range(0, 360, 30)] + [(0, 85)]")
ns = {"__file__": __file__}; exec(src, ns)
rep = ns["recon"].run(ns["imgs"], "/tmp/o9", log=print)
print({k: rep[k] for k in ("sheet", "photos_used", "bbox_x_mm", "bbox_y_mm", "height_mm", "lens_fit_px", "warnings")}, "(truth 60 x 100 x 18)")
print("tags per photo:", [p["tags"] for p in rep["per_photo"]])
