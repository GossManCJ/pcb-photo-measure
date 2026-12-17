"""Synthetic grazing-angle test: detection rate + pose error, old 6-tag sheet vs new ring sheet."""
import json, sys, numpy as np, cv2
import gen_sheet as G

def old_spec():
    TL = {0: (20, 55), 1: (175, 55), 4: (20, 130), 5: (175, 130), 3: (20, 205), 2: (175, 205)}
    return {"page_mm": [210.0, 297.0], "tags": [{"id": i, "size_mm": 15.0, "corners_mm": [[x, y, 0], [x + 15, y, 0], [x + 15, y + 15, 0], [x, y + 15, 0]]} for i, (x, y) in TL.items()],
            "object_area_mm": [36, 50, 174, 222]}

import os
DS = float(os.environ.get('DS','1'))  # downscale: 3 ~ 1344x1008 live video
W_, H_, F = 4032, 3024, 3100.0
K = np.array([[F, 0, W_ / 2], [0, F, H_ / 2], [0, 0, 1.0]])
Kd = K.copy(); Kd[:2] /= DS

def pose(el, az, d, tgt):
    e, a = np.radians(el), np.radians(az)
    pos = tgt + d * np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), -np.sin(e)])
    z = (tgt - pos) / np.linalg.norm(tgt - pos); x = np.cross([0, 0, 1.0], z); x /= np.linalg.norm(x); y = np.cross(z, x)
    R = np.array([x, y, z]); return R, -R @ pos, pos

def shoot(spec, ras, ppm, el, az, d, rng, box=None):
    Wp, Hp = spec["page_mm"]; tgt = np.array([Wp / 2, Hp / 2, 0.0])
    R, t, pos = pose(el, az, d, tgt)
    P = K @ np.hstack([R, t[:, None]])
    Hm = P[:, [0, 1, 3]] @ np.diag([1 / ppm, 1 / ppm, 1])  # raster px -> image
    img = cv2.warpPerspective(ras, Hm, (W_, H_), flags=cv2.INTER_AREA if False else cv2.INTER_LINEAR, borderValue=90)
    if box is not None:  # opaque box silhouette (convex hull of projected prism) at page centre
        bw, bd, bh = box; cx, cy = tgt[0], tgt[1]
        pts = np.array([[cx + sx * bw / 2, cy + sy * bd / 2, -zz] for sx in (-1, 1) for sy in (-1, 1) for zz in (0, bh)])
        pr = (K @ (R @ pts.T + t[:, None])).T; pr = (pr[:, :2] / pr[:, 2:]).astype(np.int32)
        cv2.fillConvexPoly(img, cv2.convexHull(pr), 70)
    img = cv2.GaussianBlur(img, (0, 0), 1.0).astype(np.float32) + rng.normal(0, 4, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    if DS != 1: img = cv2.resize(img, None, fx=1 / DS, fy=1 / DS, interpolation=cv2.INTER_AREA)
    return img, pos

def run(spec, ras, ppm, els, azs, box, rng, d=float(os.environ.get("DIST","380"))):
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(G.DICT), cv2.aruco.DetectorParameters())
    by = {t["id"]: np.array(t["corners_mm"], np.float32) for t in spec["tags"]}
    res = {}
    for el in els:
        fr, ntag, errs, ok, cnt = [], [], [], 0, 0
        for az in azs:
            img, pos = shoot(spec, ras, ppm, el, az, d, rng, box)
            c, ids, _ = det.detectMarkers(img); n = 0 if ids is None else len(ids)
            ntag.append(n); cnt += 1
            if n:
                obj = np.concatenate([by[i] for i in ids.ravel() if i in by]); im = np.concatenate([x.reshape(4, 2) for x, i in zip(c, ids.ravel()) if i in by]).astype(np.float32)
                if len(obj) >= 4:
                    s, rv, tv = cv2.solvePnP(obj, im, Kd, None, flags=cv2.SOLVEPNP_ITERATIVE)
                    if s:
                        Rr, _ = cv2.Rodrigues(rv); p = (-Rr.T @ tv).ravel(); errs.append(np.linalg.norm(p - pos)); ok += 1
        res[el] = dict(mean_tags=float(np.mean(ntag)), min_tags=int(min(ntag)), pose_ok=ok / cnt, pos_err_mm=float(np.median(errs)) if errs else None)
    return res

if __name__ == "__main__":
    rng = np.random.default_rng(1); els = [10, 15, 20, 25, 30, 45]; azs = list(range(0, 360, 30))
    box = (80, 60, 30)
    out = {}
    for name, spec, ppm in (("old_6tag_15mm", old_spec(), 12), ("new_ring_22mm", G.layout("A4"), 12)):
        ras = G.render(spec, ppm) if name.startswith("new") else None
        if ras is None:
            ras = np.full((int(297 * ppm), int(210 * ppm)), 255, np.uint8)
            for t in spec["tags"]:
                x, y, _ = t["corners_mm"][0]; s = int(15 * ppm); b = cv2.resize(G.tag_bits(t["id"]), (s, s), interpolation=cv2.INTER_NEAREST)
                ras[int(y * ppm):int(y * ppm) + s, int(x * ppm):int(x * ppm) + s] = b
        out[name] = run(spec, ras, ppm, els, azs, box, rng)
        print(name)
        for el, r in out[name].items(): print(f"  el {el:>2}: mean tags {r['mean_tags']:5.1f} min {r['min_tags']:>2} pose_ok {r['pose_ok']*100:4.0f}% err {r['pos_err_mm']}")
    json.dump(out, open(f"sim_results_ds{DS:g}.json", "w"), indent=1)
