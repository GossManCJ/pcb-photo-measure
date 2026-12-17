"""Programmatic API used by the CLI and the drag-and-drop app."""
import json, os
import cv2
from . import capture, measure, mesh


def run_measure(paths, out, calib=None, thickness=1.6, min_score=60, log=print):
    os.makedirs(out, exist_ok=True)
    per, best, photos = [], None, []
    for p in paths:
        img = cv2.imread(p)
        if img is None:
            continue
        found = capture.detect(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        q = capture.assess(img, found, calib)
        rec = {"file": os.path.basename(p), "quality": q}
        if q["usable"] and q["score"] >= min_score:
            rect, _ = capture.rectify(img, found, calib, measure.PX, measure.EXTENT)
            seg = measure.segment_board(rect)
            if seg:
                d = measure.dims_from_contour(*seg)
                rec["dims"] = d; per.append(d)
                if best is None or q["score"] > best[0]:
                    best = (q["score"], rect, seg)
        photos.append(rec)
    res = {"fused": measure.fuse(per), "photos": photos}
    if best:
        _, rect, (cnt, holes) = best
        cv2.imwrite(os.path.join(out, "orthophoto.png"), rect)
        vis = rect.copy(); cv2.drawContours(vis, [cnt], -1, (0, 0, 255), 3)
        for h in holes: cv2.drawContours(vis, [h], -1, (255, 0, 0), 2)
        cv2.imwrite(os.path.join(out, "overlay.jpg"), cv2.resize(vis, None, fx=.3, fy=.3))
        res["mesh"] = mesh.build(cnt, holes, rect, measure.PX, thickness, os.path.join(out, "board"))
        res["thickness_mm_assumed"] = thickness
    json.dump(res, open(os.path.join(out, "result.json"), "w"), indent=1, default=float)
    return res
