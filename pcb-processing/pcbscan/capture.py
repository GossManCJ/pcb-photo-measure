"""Per-photo detection, quality scoring and plane rectification."""
import json
import numpy as np
import cv2
from . import target as T

_det = None
BLUR_MAX = 0.20  # mid-tone fraction; tune on real phone photos (guess)


def detector():
    global _det
    if _det is None:
        p = cv2.aruco.DetectorParameters()
        p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        _det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(T.DICT), p)
    return _det


def load_calib(path):
    if not path:
        return None
    d = json.load(open(path))
    return np.array(d["K"], np.float64), np.array(d["dist"], np.float64)


def detect(img_gray):
    c, ids, _ = detector().detectMarkers(img_gray)
    out = {}
    if ids is not None:
        for cc, i in zip(c, ids.ravel()):
            if int(i) in T.MARKER_TL:
                out[int(i)] = cc[0].astype(np.float64)
    return out


def correspondences(found):
    obj, im = [], []
    for i, c in found.items():
        obj.append(T.marker_corners(i)[:, :2])
        im.append(c)
    return np.concatenate(obj).astype(np.float64), np.concatenate(im)


def assess(img_bgr, found, calib=None):
    """Quality verdict, mirroring what the app should show live. Returns dict."""
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    hints, score = [], 100.0
    n = len(found)
    if n < 6:
        hints.append(f"Only {n}/6 markers visible: keep all six tags in frame, unobstructed")
        score -= 12 * (6 - n)
    rms = None
    tilt = None
    side = None
    if n >= 3:
        obj, im = correspondences(found)
        H, _ = cv2.findHomography(obj, im, 0)
        proj = cv2.perspectiveTransform(obj[None], H)[0]
        rms_px = float(np.sqrt(np.mean(np.sum((proj - im) ** 2, 1))))
        sides = [np.linalg.norm(c[0] - c[1]) for c in found.values()]
        side = float(np.mean(sides))
        rms = rms_px
        if side < 60:
            hints.append("Too far away: marker is only %.0f px wide, move closer" % side)
            score -= 25
        if rms_px > 0.6:
            hints.append("Paper looks curved or the lens is distorted (%.2f px fit error): flatten paper" % rms_px)
            score -= 15
        # tilt from homography using approx intrinsics (f ~ 1.2*w if unknown)
        K = calib[0] if calib else np.array([[1.2 * max(w, h), 0, w / 2], [0, 1.2 * max(w, h), h / 2], [0, 0, 1]])
        ok, rvec, tvec = cv2.solvePnP(np.c_[obj, np.zeros(len(obj))], im, K,
                                      calib[1] if calib else None, flags=cv2.SOLVEPNP_ITERATIVE)
        if ok:
            R, _ = cv2.Rodrigues(rvec)
            tilt = float(np.degrees(np.arccos(abs(R[2, 2]))))
            if tilt > 35:
                hints.append("Too oblique (%.0f deg): hold phone more directly above" % tilt)
                score -= 15
    # blur: fraction of mid-grey pixels on each tag warped to a canonical 120 px square
    sharp = None
    vals = []
    dst = np.array([[0, 0], [119, 0], [119, 119], [0, 119]], np.float32)
    for c in found.values():
        Mw = cv2.getPerspectiveTransform(c.astype(np.float32), dst)
        w_ = cv2.warpPerspective(gray, Mw, (120, 120), flags=cv2.INTER_AREA).astype(np.float32)
        lo, hi = np.percentile(w_, 3), np.percentile(w_, 97)
        if hi - lo > 40:
            u = (w_ - lo) / (hi - lo)
            vals.append(float(((u > 0.25) & (u < 0.75)).mean()))
    if vals:
        sharp = float(np.mean(vals))  # lower is sharper
        if sharp > BLUR_MAX:
            hints.append("Blurry: hold still / tap to focus")
            score -= 25
    sat = float((gray >= 254).mean())
    if sat > 0.85:
        hints.append("Overexposed: paper is clipped to pure white, lower exposure / avoid flash")
        score -= 15
    return {"markers": n, "marker_px": side, "fit_rms_px": rms, "tilt_deg": tilt,
            "sharpness": sharp, "saturated_frac": sat, "score": max(score, 0), "usable": score >= 60 and n >= 4,
            "hints": hints}


def rectify(img_bgr, found, calib=None, px_per_mm=20.0, extent=(0, 0, 210, 297)):
    """Warp the paper plane into a metric top-down image. Returns (image, H_img_to_rect, origin_mm)."""
    if calib is not None:
        K, dist = calib
        # undistort the corner points rather than the image (cheap and exact)
        found = {i: cv2.undistortPoints(c.reshape(-1, 1, 2), K, dist, P=K).reshape(-1, 2) for i, c in found.items()}
    obj, im = correspondences(found)
    H, _ = cv2.findHomography(im, obj, 0)  # image px -> mm
    x0, y0, x1, y1 = extent
    S = np.array([[px_per_mm, 0, -x0 * px_per_mm], [0, px_per_mm, -y0 * px_per_mm], [0, 0, 1]])
    M = S @ H
    size = (int((x1 - x0) * px_per_mm), int((y1 - y0) * px_per_mm))
    src = cv2.undistort(img_bgr, calib[0], calib[1]) if calib else img_bgr
    return cv2.warpPerspective(src, M, size, flags=cv2.INTER_CUBIC), M
