"""Synthetic check: ray-cast a 60 x 100 x 18 mm half-ellipsoid 'mouse' on the sheet from 24 poses, reconstruct, compare."""
import sys, os, time, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from scan3d import recon
PX = 10
sheet = np.full((297 * PX, 210 * PX), 235, np.uint8)
for i, (x, y) in recon.TL.items():
    m = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(recon.DICT), i, 15 * PX)
    sheet[y * PX:y * PX + 15 * PX, x * PX:x * PX + 15 * PX] = m
cv2.line(sheet, (550, 2500), (1550, 2500), 30, 3); cv2.line(sheet, (150, 900), (150, 1900), 30, 3)
cv2.putText(sheet, "PCB / Planar calibration", (200, 220), cv2.FONT_HERSHEY_SIMPLEX, 2.2, 40, 3)
W, H, F = 2000, 1500, 1500.0
A = np.array([30, 50, 18.0]); CEN = np.array([105, 145, 0.0])   # semi-axes, centre (z up is -z)
def nrm(v): return v / np.linalg.norm(v)
def render(az, el, dist, roll):
    d = np.array([np.cos(np.radians(el)) * np.cos(np.radians(az)), np.cos(np.radians(el)) * np.sin(np.radians(az)), -np.sin(np.radians(el))])
    O = np.array([105, 137.5, 0.0]); C = O + dist * d; fw = nrm(O - C)
    h = np.array([np.sin(roll), -np.cos(roll), 0.0])
    if abs(h @ fw) > .95: h = np.array([1, 0, 0.0])
    up = nrm(h - (h @ fw) * fw); down = -up; right = np.cross(down, fw); R = np.stack([right, down, fw])
    u, v = np.meshgrid(np.arange(W) + .5, np.arange(H) + .5)
    rc = np.stack([(u - W / 2) / F, (v - H / 2) / F, np.ones_like(u)], -1).reshape(-1, 3); rw = rc @ R   # R^T applied to row vectors
    img = np.zeros(len(rw), np.float32) + 90
    t = -C[2] / rw[:, 2]; hit = t > 0; p = C + rw * t[:, None]
    sx = (p[:, 0] * PX).astype(int); sy = (p[:, 1] * PX).astype(int); ok = hit & (sx >= 0) & (sx < 2100) & (sy >= 0) & (sy < 2970)
    img[ok] = sheet[sy[ok], sx[ok]]
    # ellipsoid (upper half, z<=0)
    o = (C - CEN) / A; r = rw / A; a = (r * r).sum(1); b = 2 * (r * o).sum(1); c = (o * o).sum() - 1; disc = b * b - 4 * a * c
    ts = (-b - np.sqrt(np.maximum(disc, 0))) / (2 * a); q = C + rw * ts[:, None]
    e = (disc > 0) & (ts > 0) & (q[:, 2] <= 0)
    shade = 70 + 40 * np.clip(-(q - CEN)[:, 2] / 18, 0, 1)
    img[e] = shade[e]
    img += np.random.randn(len(img)) * 2
    return cv2.cvtColor(np.clip(img, 0, 255).reshape(H, W).astype(np.uint8), cv2.COLOR_GRAY2BGR)
np.random.seed(1); imgs = []
poses = [(az, el) for el in (20, 35, 50, 65) for az in range(0, 360, 30)] + [(0, 88)]
for k, (az, el) in enumerate(poses):
    ok, b = cv2.imencode(".jpg", render(az + 7 * (k % 3), el, 380 + 20 * (k % 2), .3 * (k % 5)), [cv2.IMWRITE_JPEG_QUALITY, 92]); imgs.append((f"p{k:02d}.jpg", b.tobytes()))
t0 = time.time(); rep = recon.run(imgs, "/tmp/scan3d_out", fine=0.5)
print({k: v for k, v in rep.items() if k not in ("per_photo",)}); print("seconds", round(time.time() - t0))
print("truth: x 60, y 100, height 18, volume", round(2 / 3 * np.pi * 30 * 50 * 18 / 1000, 1), "cm3")
