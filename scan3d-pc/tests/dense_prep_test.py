"""Checks the COLMAP workspace we write (poses, intrinsics, conventions) with pycolmap; dense step itself needs a CUDA GPU."""
import sys, os, numpy as np, cv2, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
exec(open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("t0 = time.time()")[0])
from scan3d import dense
ims = recon.load_images(imgs); cams, rms = recon.calibrate(ims)
root = "/tmp/dense_ws"; shutil.rmtree(root, ignore_errors=True); os.makedirs(root)
Kn = dense.write_workspace(cams, root, print)
import pycolmap
rec = pycolmap.Reconstruction(os.path.join(root, "sparse_manual"))
print(rec.summary()[:200] if hasattr(rec, "summary") else len(rec.images))
errs = []
for i, c in enumerate(cams):
    img = rec.images[i + 1]; cam = rec.cameras[1]
    o, p, n = recon.detect(c["im"])
    pu = cv2.undistortPoints(p.reshape(-1, 1, 2), c["K"], c["dist"], P=Kn).reshape(-1, 2) + .5     # undistorted pixel, COLMAP convention
    X = img.cam_from_world() * o.T if False else None
    M = img.cam_from_world().matrix() if callable(getattr(img, "cam_from_world", None)) else img.cam_from_world.matrix()
    Xc = (M[:, :3] @ o.T + M[:, 3:4]).T
    pr = np.stack([cam.params[0] * Xc[:, 0] / Xc[:, 2] + cam.params[2], cam.params[1] * Xc[:, 1] / Xc[:, 2] + cam.params[3]], 1)
    errs.append(np.linalg.norm(pr - pu, axis=1).mean())
print("mean reprojection of tag corners through the written COLMAP model: %.3f px (max %.3f)" % (np.mean(errs), np.max(errs)))
# ply round trip + hull crop
ctx = {}; recon.run(imgs[:30], "/tmp/o2", log=lambda m: None, ctx=ctx)
V = np.zeros(4, np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4")])); V["x"] = [105, 105, 20, 105]; V["y"] = [145, 145, 20, 145]; V["z"] = [-5, -10, -5, -40]
dense.write_ply_points("/tmp/t.ply", V); W, _ = dense.read_ply("/tmp/t.ply"); print("crop keeps", len(dense.crop_to_hull(W, ctx)), "of 4 (expect 2)")
