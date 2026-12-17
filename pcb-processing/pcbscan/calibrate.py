"""Camera intrinsics from several photos of the printed target (planar calibration)."""
import json
import numpy as np
import cv2
from .capture import detect, correspondences


def calibrate(paths, out):
    objs, ims, size = [], [], None
    for p in paths:
        g = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        if g is None:
            continue
        size = g.shape[::-1]
        f = detect(g)
        if len(f) >= 5:
            o, i = correspondences(f)
            objs.append(np.c_[o, np.zeros(len(o))].astype(np.float32)); ims.append(i.astype(np.float32))
    if len(objs) < 6:
        raise SystemExit(f"Need >= 6 photos with >=5 markers, got {len(objs)}. Tilt the phone differently in each.")
    w, h = size
    K0 = np.array([[1.2 * max(w, h), 0, w / 2], [0, 1.2 * max(w, h), h / 2], [0, 0, 1]])
    flags = cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K3
    rms, K, dist, _, _ = cv2.calibrateCamera(objs, ims, size, K0, None, flags=flags)
    json.dump({"K": K.tolist(), "dist": dist.ravel().tolist(), "rms_px": rms, "size": [w, h], "n_photos": len(objs)}, open(out, "w"), indent=1)
    return rms, K, dist
