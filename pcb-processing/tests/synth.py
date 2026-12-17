"""Make fake phone photos of target.pdf with a known 82.5 x 47.3 mm board, for end-to-end tests."""
import sys, subprocess, numpy as np, cv2, os
out = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 8
os.makedirs(out, exist_ok=True)
subprocess.run(["pdftoppm", "-r", "400", "-png", "-singlefile", "/mnt/project-files/target.pdf", out + "/page"], check=True)
pg = cv2.imread(out + "/page.png"); S = 400 / 25.4
def mm(x): return int(round(x * S))
BW, BH = 82.5, 47.3
x0, y0 = 70, 110
cv2.rectangle(pg, (mm(x0), mm(y0)), (mm(x0 + BW), mm(y0 + BH)), (60, 110, 20), -1)
for hx, hy in [(4, 4), (BW - 4, 4), (4, BH - 4), (BW - 4, BH - 4)]:
    cv2.circle(pg, (mm(x0 + hx), mm(y0 + hy)), mm(1.6), (255, 255, 255), -1)
cv2.rectangle(pg, (mm(x0 + 20), mm(y0 + 15)), (mm(x0 + 40), mm(y0 + 30)), (30, 30, 30), -1)
rng = np.random.default_rng(1)
W, H = 4000, 3000; f = 3200.0
K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]])
for k in range(n):
    # camera looking at paper centre (105,150) from ~ 350 mm, random tilt/yaw
    tilt = np.radians(rng.uniform(0, 28)); yaw = np.radians(rng.uniform(-180, 180))
    d = rng.uniform(300, 380)
    # camera pos in paper coords
    c = np.array([105, 150, 0]) + d * np.array([np.sin(tilt) * np.cos(yaw), np.sin(tilt) * np.sin(yaw), -np.cos(tilt)])
    z = (np.array([105 + rng.uniform(-8, 8), 150 + rng.uniform(-8, 8), 0]) - c); z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1]) if abs(z[2]) < .999 else np.array([1., 0, 0])
    if np.linalg.norm(np.cross(z, [0, 0, 1])) < 1e-6: x = np.array([1., 0, 0])
    x /= np.linalg.norm(x); y = np.cross(z, x)
    R = np.stack([x, y, z]); t = -R @ c
    Hp = K @ np.c_[R[:, :2], t]           # paper mm -> image
    M = Hp @ np.diag([1 / S, 1 / S, 1])    # page px -> image
    im = cv2.warpPerspective(pg, M, (W, H), flags=cv2.INTER_AREA, borderValue=(90, 90, 90))
    im = cv2.GaussianBlur(im, (0, 0), 1.0)
    im = np.clip(im.astype(np.float32) + rng.normal(0, 3, im.shape), 0, 255).astype(np.uint8)
    cv2.imwrite(f"{out}/p{k:02d}.jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])
print("truth:", BW, BH)
