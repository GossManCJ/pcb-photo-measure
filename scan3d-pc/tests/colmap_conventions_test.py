"""Validates the COLMAP workspace (poses, PINHOLE intrinsics, +0.5 convention) on TEXTURED synthetic photos
by triangulating SIFT matches with pycolmap (CPU). Mean reprojection error ~<1 px means conventions are right."""
import sys, os, shutil, numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
src = open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("t0 = time.time()")[0]
src = src.replace("sheet = np.full((297 * PX, 210 * PX), 235, np.uint8)", "rng0 = np.random.RandomState(0); sheet = np.clip(cv2.GaussianBlur(rng0.randn(297 * PX, 210 * PX).astype(np.float32) * 60, (0, 0), 4) * 2.5 + 225, 120, 250).astype(np.uint8)")
src = src.replace("shade = 70 + 40 * np.clip(-(q - CEN)[:, 2] / 18, 0, 1)", "tex = np.sin(q[:, 0] * .9) * np.sin(q[:, 1] * 1.1) * 25 + np.sin((q[:, 0] + q[:, 1]) * 2.3) * 15; shade = 100 + tex + 30 * np.clip(-(q - CEN)[:, 2] / 18, 0, 1)")
src = src.replace("poses = [(az, el) for el in (20, 35, 50, 65) for az in range(0, 360, 30)] + [(0, 88)]", "poses = [(az, el) for el in (30, 50) for az in range(0, 360, 30)]")
exec(src)
from scan3d import recon, dense
import pycolmap
ims = recon.load_images(imgs); cams, rms = recon.calibrate(ims)
root = "/tmp/ws2"; shutil.rmtree(root, ignore_errors=True); os.makedirs(root)
dense.write_workspace(cams, root, print)
db = os.path.join(root, "db.db")
ro = pycolmap.ImageReaderOptions(); ro.camera_model = "PINHOLE"
pycolmap.extract_features(db, os.path.join(root, "images"), camera_mode=pycolmap.CameraMode.SINGLE, reader_options=ro)
pycolmap.match_exhaustive(db)
# replace camera/images in db are separate; triangulate with the known-pose model
out = os.path.join(root, "tri"); os.makedirs(out)
rec = pycolmap.Reconstruction(os.path.join(root, "sparse_manual"))
r2 = pycolmap.triangulate_points(rec, db, os.path.join(root, "images"), out)
print(r2.summary())
print("mean reprojection error (px):", r2.compute_mean_reprojection_error(), "points:", r2.num_points3D())
P = np.array([p.xyz for p in r2.points3D.values()]); print("points z range (sheet frame, up = -z):", P[:, 2].min().round(1), P[:, 2].max().round(1), "| xy:", P[:, 0].min().round(), P[:, 0].max().round(), P[:, 1].min().round(), P[:, 1].max().round())
