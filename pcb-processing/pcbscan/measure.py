"""Board segmentation, dimensions, fusion over photos."""
import numpy as np
import cv2
from . import target as T

PX = 20.0  # px per mm in the rectified image (0.05 mm / px)
EXTENT = (0, 0, 210, 297)


def segment_board(rect_bgr, px=PX):
    """Mask of the board in the rectified paper image. Paper is white, board is darker/coloured."""
    img = rect_bgr.copy()
    # blank out the markers and everything outside the ROI
    roi = np.zeros(img.shape[:2], np.uint8)
    x0, y0, x1, y1 = [int(v * px) for v in T.BOARD_ROI]
    roi[y0:y1, x0:x1] = 255
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(gray, (0, 0), 1.0)
    thr, _ = cv2.threshold(g[roi > 0].reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Otsu puts the edge at the mid-tone, which keeps width/hole bias near zero
    m = (g < thr).astype(np.uint8) * 255
    m &= roi
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((int(px * 0.6),) * 2, np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((int(px * 0.3),) * 2, np.uint8))
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if not cnts:
        return None
    # largest outer contour
    outer = [i for i, h in enumerate(hier[0]) if h[3] == -1]
    i = max(outer, key=lambda k: cv2.contourArea(cnts[k]))
    if cv2.contourArea(cnts[i]) < 25 * px * px:
        return None
    holes = [cnts[k] for k, h in enumerate(hier[0]) if h[3] == i and cv2.contourArea(cnts[k]) > 0.8 * px * px]
    return cnts[i], holes


def dims_from_contour(cnt, holes, px=PX):
    (cx, cy), (w, h), ang = cv2.minAreaRect(cnt)
    L, W = max(w, h) / px, min(w, h) / px
    area = cv2.contourArea(cnt) / px**2
    # Hole diameters from equivalent circles
    hs = []
    for hc in holes:
        (hx, hy), r = cv2.minEnclosingCircle(hc)
        a = cv2.contourArea(hc) / px**2
        hs.append({"x_mm": float(hx / px), "y_mm": float(hy / px), "diameter_mm": float(2 * np.sqrt(a / np.pi))})
    return {"length_mm": float(L), "width_mm": float(W), "area_mm2": float(area),
            "rect_fill": float(area / (L * W)) if L * W else None, "holes": hs}


def fuse(results):
    """Median over usable photos; also report spread so the user sees confidence."""
    if not results:
        return None
    L = np.array([r["length_mm"] for r in results]); W = np.array([r["width_mm"] for r in results])
    return {"n_photos": len(results), "length_mm": float(np.median(L)), "width_mm": float(np.median(W)),
            "length_spread_mm": float(L.max() - L.min()), "width_spread_mm": float(W.max() - W.min()),
            "length_std_mm": float(L.std()), "width_std_mm": float(W.std())}
