"""Photos of an object on the marker sheet -> metric 3D mesh (visual hull, millimetres). No GPU, no cloud.

Sheet frame: origin top-left of A4, x right, y down, z = 0 on paper. Camera sits at z<0, so 'up' = -z.
Steps: detect the 6 ArUco tags in every photo -> calibrate lens (focal length, distortion) jointly -> per-photo pose
-> separate object from paper in each photo -> carve a voxel grid (coarse, then fine) -> marching cubes -> STL/OBJ/PLY.
"""
import json, os, threading, zipfile, io
import numpy as np, cv2

DICT = cv2.aruco.DICT_4X4_50
S = 15.0
TL = {0: (20, 55), 1: (175, 55), 4: (20, 130), 5: (175, 130), 3: (20, 205), 2: (175, 205)}
LEGACY_WORK = (12.0, 38.0, 198.0, 246.0)   # x0,y0,x1,y1: where the object may stand on the old 6-tag sheet (clear of title text)
LEGACY_BARS = [(10, 86, 20, 194), (52, 246, 158, 254)]   # its printed 100 mm rulers
PREF = {"ring": "a4", "sheet": "auto"}   # PC page choice: sheet = auto|a4|a3|legacy; ring = which ring sheet to assume when auto sees ring tag ids
_tl = threading.local(); _BUILT = {}; _DEFAULT = "legacy"


def _build(name):
    if name not in _BUILT:
        if name == "legacy":
            sh = dict(name=name, tags={i: np.array([[x, y, 0], [x + S, y, 0], [x + S, y + S, 0], [x, y + S, 0]], np.float32) for i, (x, y) in TL.items()},
                      work=LEGACY_WORK, bars=LEGACY_BARS, size=S, centre=np.array([105.0, 137.5, 0.0]))     # same dome centre as the phone page
        else:
            from .sheets import SHEETS
            d = SHEETS[name]; t0 = next(iter(d["tags"].values())); W = tuple(d["work"])
            sh = dict(name=name, tags={i: np.array(c, np.float32) for i, c in d["tags"].items()}, work=W, bars=[], size=float(t0[1][0] - t0[0][0]),
                      centre=np.array([(W[0] + W[2]) / 2, (W[1] + W[3]) / 2, 0.0]))
        _BUILT[name] = sh
    return _BUILT[name]


def use_sheet(name):
    """Select the marker sheet for THIS thread (jobs and phone sessions run side by side): 'legacy' (6 tags of 15 mm), 'a4' or 'a3' (30-tag ring)."""
    _tl.sheet = _build(name)


class _Sheet:
    def _c(self): return getattr(_tl, "sheet", None) or _build(_DEFAULT)
    def __getitem__(self, k): return self._c()[k]
    def get(self, k, d=None): return self._c().get(k, d)
    def __contains__(self, k): return k in self._c()


SHEET = _Sheet()


def obj_centre(): return SHEET["centre"]


def corners(i): return SHEET["tags"][i]




def load_images(paths_or_blobs, log=print, max_side=3000):
    out = []
    for name, data in paths_or_blobs:
        im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)   # honours EXIF rotation
        if im is None:
            log(f"  {name}: not an image"); continue
        k = max(im.shape[:2]) / max_side
        if k > 1: im = cv2.resize(im, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA)
        out.append((name, im))
    return out


def detect(im):
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICT), cv2.aruco.DetectorParameters())
    c, ids, _ = det.detectMarkers(g)
    obj, img = [], []
    if ids is not None:
        for q, i in zip(c, ids.ravel()):
            if int(i) in SHEET["tags"]:
                obj.append(corners(int(i))); img.append(q.reshape(4, 2).astype(np.float32))
    return (np.concatenate(obj), np.concatenate(img), len(obj)) if obj else (None, None, 0)


def calibrate(ims, log=print):
    """Joint lens + pose estimate from the sheet in all photos. Returns list of cams."""
    det = []
    for name, im in ims:
        o, p, n = detect(im)
        if n >= 3: det.append((name, im, o, p, n))
        else: log(f"  {name}: only {n} tags seen, skipped")
    if len(det) < 5: raise RuntimeError(f"Only {len(det)} usable photos (need at least 5 where 3+ tags are visible).")
    h, w = det[0][1].shape[:2]
    K0 = np.array([[.85 * max(h, w), 0, w / 2], [0, .85 * max(h, w), h / 2], [0, 0, 1]])
    use = [d for d in det if d[1].shape[:2] == (h, w)]
    rms, K, dist, rv, tv = cv2.calibrateCamera([d[2] for d in use], [d[3] for d in use], (w, h), K0.copy(), None,
        flags=cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_PRINCIPAL_POINT | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K3)
    log(f"  lens: focal {K[0,0]:.0f}px, fit error {rms:.2f}px over {len(use)} photos")
    cams = []
    for (name, im, o, p, n), r, t in zip(use, rv, tv):
        R, _ = cv2.Rodrigues(r); t = t.reshape(3)
        e = np.linalg.norm(cv2.projectPoints(o, r, t, K, dist)[0].reshape(-1, 2) - p, axis=1).mean()
        cams.append(dict(name=name, im=im, K=K, dist=dist, R=R, t=t, C=-R.T @ t, n=n, err=float(e)))
    Kn, _ = cv2.getOptimalNewCameraMatrix(K, dist, (w, h), 0, (w, h))
    m1, m2 = cv2.initUndistortRectifyMap(K, dist, None, Kn, (w, h), cv2.CV_16SC2)
    for c in cams:                       # ideal pinhole images: pose unchanged, lens distortion removed
        c["im"] = cv2.remap(c["im"], m1, m2, cv2.INTER_LINEAR); c["K"] = Kn; c["dist"] = np.zeros(5)
    return cams, float(rms)


def segment(cam):
    """Foreground = object on paper. Returns (valid, fg) boolean masks in image space.
    valid = pixels that show the paper work area (so we know what the paper should look like there)."""
    im, K, dist, R, t = cam["im"], cam["K"], cam["dist"], cam["R"], cam["t"]
    h, w = im.shape[:2]
    rvec, _ = cv2.Rodrigues(R)
    def poly(x0, y0, x1, y1):
        P = np.array([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]], np.float32)
        return cv2.projectPoints(P, rvec, t, K, dist)[0].reshape(-1, 2).astype(np.int32)
    valid = np.zeros((h, w), np.uint8); cv2.fillConvexPoly(valid, poly(*SHEET["work"]), 1)
    for c4 in SHEET["tags"].values():
        cv2.fillConvexPoly(valid, poly(c4[:, 0].min() - 4, c4[:, 1].min() - 4, c4[:, 0].max() + 4, c4[:, 1].max() + 4), 0)
    for b in SHEET["bars"]: cv2.fillConvexPoly(valid, poly(*b), 0)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    ring = valid.astype(bool)
    # paper colour = brightest 40% of valid pixels outside the object (robust: object is darker/more saturated than paper)
    vals = gray[ring]
    if vals.size < 1000: return valid.astype(bool), np.zeros((h, w), bool)
    paper = np.percentile(vals, 85)
    sat = hsv[..., 1].astype(np.float32); sat_p = np.percentile(sat[ring], 20)
    dark = gray < 0.62 * paper
    coloured = (sat > sat_p + 55) & (gray < 0.9 * paper)
    fg = (dark | coloured) & ring
    fg = cv2.morphologyEx(fg.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    return valid.astype(bool), fg.astype(bool)


def project(cam, P):
    """P: (n,3) points in sheet frame -> (u,v,zc)."""
    X = P @ cam["R"].T + cam["t"]
    z = X[:, 2]; K = cam["K"]
    u = K[0, 0] * X[:, 0] / z + K[0, 2]; v = K[1, 1] * X[:, 1] / z + K[1, 2]
    return u, v, z


def carve_counts(cams, masks, box, step, hmax):
    x0, y0, x1, y1 = box
    xs = np.arange(x0, x1, step) + step / 2; ys = np.arange(y0, y1, step) + step / 2; hs = np.arange(0, hmax, step) + step / 2
    gx, gy, gh = np.meshgrid(xs, ys, hs, indexing="ij")
    P = np.stack([gx.ravel(), gy.ravel(), -gh.ravel()], 1).astype(np.float32)
    valid_n = np.zeros(len(P), np.int16); miss = np.zeros(len(P), np.int16)
    for cam, (valid, fg) in zip(cams, masks):
        h, w = fg.shape
        u, v, z = project(cam, P)
        ui = np.round(u).astype(np.int32); vi = np.round(v).astype(np.int32)
        ins = (z > 0) & (ui >= 0) & (ui < w) & (vi >= 0) & (vi < h)
        uu = np.clip(ui, 0, w - 1); vv = np.clip(vi, 0, h - 1)
        val = ins & valid[vv, uu]
        valid_n += val; miss += val & ~fg[vv, uu]
    return P, valid_n, miss, gx.shape, (xs[0] - step / 2, ys[0] - step / 2)


def carve(cams, masks, box, step, hmax, log=print, tol=1):
    """Voxel grid in 'up' coordinates (x,y,h); returns bool volume, origin, points, keep."""
    P, valid_n, miss, shape, org = carve_counts(cams, masks, box, step, hmax)
    keep = (valid_n >= max(4, len(cams) // 3)) & (miss <= tol)
    return keep.reshape(shape), org, P, keep


def photo_consistency(cams, masks, box, step, hmax):
    """Per-photo agreement with the majority shape. A photo taken after the object was moved or bumped disagrees with the rest.
    Returns IoU between each photo's object mask and the projection of the majority-vote hull."""
    P, valid_n, miss, shape, org = carve_counts(cams, masks, box, step, hmax)
    cand = ((valid_n >= max(4, len(cams) // 3)) & (miss <= 0.15 * valid_n)).reshape(shape)
    if not cand.any(): return None
    cand = keep_largest(cand).ravel(); Pc = P[cand]
    out = []
    for cam, (valid, fg) in zip(cams, masks):
        h, w = fg.shape; u, v, z = project(cam, Pc); ok = (z > 0) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
        pm = np.zeros((h, w), np.uint8); pm[v[ok].astype(int), u[ok].astype(int)] = 1
        k = max(3, int(step * cam["K"][0, 0] / max(1, np.linalg.norm(cam["C"] - obj_centre())) * 1.3)) | 1
        pm = cv2.morphologyEx(pm, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8)).astype(bool) & valid
        un = (pm | fg).sum(); out.append(float((pm & fg).sum() / un) if un else 0.0)
    return out


def mesh_from(vol, origin, step):
    from skimage import measure
    from scipy import ndimage as ndi
    v = np.pad(vol.astype(np.float32), 1)
    v = ndi.gaussian_filter(v, 0.8)
    verts, faces, normals, _ = measure.marching_cubes(v, 0.5, spacing=(step, step, step))
    verts = verts - step  # undo pad
    verts[:, 0] += origin[0]; verts[:, 1] += origin[1]
    verts[:, 2] = np.maximum(verts[:, 2], 0)
    return verts, faces


def keep_largest(vol):
    from scipy import ndimage as ndi
    lab, n = ndi.label(vol)
    if n <= 1: return vol
    sizes = ndi.sum(vol, lab, range(1, n + 1))
    return lab == (1 + int(np.argmax(sizes)))


def colours(cams, verts, faces):
    n = np.zeros_like(verts)
    tri = verts[faces]; fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    for k in range(3): np.add.at(n, faces[:, k], fn)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    P = np.stack([verts[:, 0], verts[:, 1], -verts[:, 2]], 1)
    best = np.full(len(verts), -2.0); col = np.full((len(verts), 3), 160, np.uint8)
    Nw = np.stack([n[:, 0], n[:, 1], -n[:, 2]], 1)
    for cam in cams:
        d = cam["C"] - P; d /= np.linalg.norm(d, axis=1, keepdims=True)
        s = (d * Nw).sum(1)
        u, v, z = project(cam, P.astype(np.float32)); h, w = cam["im"].shape[:2]
        ok = (s > best) & (z > 0) & (u >= 0) & (u < w - 1) & (v >= 0) & (v < h - 1)
        if ok.any():
            ui, vi = u[ok].astype(int), v[ok].astype(int)
            col[ok] = cam["im"][vi, ui][:, ::-1]; best[ok] = s[ok]
    return col


def write_stl(path, verts, faces):
    tri = verts[faces].astype(np.float32); nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-12
    with open(path, "wb") as f:
        f.write(b"scan3d binary STL, millimetres".ljust(80)); f.write(np.uint32(len(faces)).tobytes())
        rec = np.zeros(len(faces), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]); rec["n"] = nn; rec["v"] = tri
        f.write(rec.tobytes())


def write_ply(path, verts, faces, col):
    with open(path, "wb") as f:
        f.write(f"ply\nformat binary_little_endian 1.0\ncomment units mm\nelement vertex {len(verts)}\nproperty float x\nproperty float y\nproperty float z\n"
                f"property uchar red\nproperty uchar green\nproperty uchar blue\nelement face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n".encode())
        vr = np.zeros(len(verts), dtype=[("p", "<f4", 3), ("c", "u1", 3)]); vr["p"] = verts; vr["c"] = col; f.write(vr.tobytes())
        fr = np.zeros(len(faces), dtype=[("n", "u1"), ("i", "<i4", 3)]); fr["n"] = 3; fr["i"] = faces; f.write(fr.tobytes())


def write_obj(path, verts, faces, col):
    with open(path, "w") as f:
        f.write("# millimetres, vertex colours\n")
        for v, c in zip(verts, col): f.write(f"v {v[0]:.3f} {v[1]:.3f} {v[2]:.3f} {c[0]/255:.3f} {c[1]/255:.3f} {c[2]/255:.3f}\n")
        for t in faces + 1: f.write(f"f {t[0]} {t[1]} {t[2]}\n")


def raw_ids(im):
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    _, ids, _ = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICT), cv2.aruco.DetectorParameters()).detectMarkers(g)
    return [] if ids is None else [int(i) for i in ids.ravel()]


def run(images, outdir, log=print, hmax=120.0, fine=0.5, ctx=None, sheet="auto"):
    """images: list of (name, jpeg bytes). Writes mesh files + report.json to outdir."""
    os.makedirs(outdir, exist_ok=True)
    meta = {}
    for n, d in images:
        if n in ("poses.json", "meta.json"):
            try: meta.update(json.loads(d))
            except Exception: pass
    images = [(n, d) for n, d in images if n not in ("poses.json", "meta.json")]
    log("Reading photos…"); ims = load_images(images, log)
    if sheet == "auto": sheet = {"a4": "a4", "a3": "a3", "legacy": "legacy", "original": "legacy"}.get(str(meta.get("sheet_id", "")).lower())
    if sheet == "auto" and PREF["sheet"] != "auto": sheet = PREF["sheet"]
    if not sheet or sheet == "auto":
        ids = [i for _, im in ims[:6] for i in raw_ids(im)]
        sheet = PREF["ring"] if ids and max(ids) > 5 else "legacy"
        log("  marker sheet: " + ("30-tag ring sheet, assuming " + sheet.upper() + " (choose the other on the page if wrong)" if sheet != "legacy" else "old 6-tag sheet"))
    use_sheet(sheet)
    log(f"Finding the marker sheet in {len(ims)} photos…"); cams, rms = calibrate(ims, log)
    log("Separating object from paper…")
    masks = [segment(c) for c in cams]
    for c, (v, f) in zip(cams, masks):
        c["fgfrac"] = float(f.sum() / max(1, v.sum()))
    WORK = SHEET["work"]; box = (WORK[0], WORK[1], WORK[2], WORK[3])
    log("Checking that the object did not move between photos…")
    dropped = []; ious = None; n0 = len(cams)
    for rnd in range(4):
        iou = photo_consistency(cams, masks, box, 3.0, hmax)
        if iou is None: break
        ious = list(iou); med = float(np.median(iou)); bad = [i for i, v in enumerate(iou) if v < max(0.4, med - 0.15)]
        log(f"  agreement with the majority shape: median {med:.2f}, lowest {min(iou):.2f}; {len(bad)} suspicious photo(s)")
        if (len(dropped) + len(bad)) > 0.35 * n0 or med < 0.35:
            raise RuntimeError("The photos disagree with each other: the object (or the sheet) most likely moved while you were shooting, or the lighting changed a lot. Do not touch the object or the sheet while scanning: move only the phone. Please scan again.")
        if not bad: break
        dropped += [cams[i]["name"] for i in bad]
        log("  dropped (object probably moved or photo unusable): " + ", ".join(cams[i]["name"] for i in bad))
        keepi = [i for i in range(len(cams)) if i not in bad]; cams = [cams[i] for i in keepi]; masks = [masks[i] for i in keepi]
        if len(cams) < 5: raise RuntimeError("Too few consistent photos left. The object probably moved during the scan; scan again without touching it.")
    if iou is not None and ious is not None and len(ious) != len(cams): ious = None
    log("Coarse carve…"); vol, org, P, keep = carve(cams, masks, box, 2.0, hmax)
    if not vol.any(): raise RuntimeError("Nothing found on the sheet. Is the object darker or more colourful than the paper?")
    vol = keep_largest(vol); idx = np.argwhere(vol); lo = idx.min(0) * 2.0 + [box[0], box[1], 0] - 4; hi = (idx.max(0) + 1) * 2.0 + [box[0], box[1], 0] + 4
    W_ = SHEET["work"]; fb = (max(lo[0], W_[0]), max(lo[1], W_[1]), min(hi[0], W_[2]), min(hi[1], W_[3])); fh = min(hmax, hi[2])
    log(f"Fine carve at {fine} mm…"); vol, org, P, keep = carve(cams, masks, fb, fine, fh)
    vol = keep_largest(vol)
    if ctx is not None: ctx.update(cams=cams, vol=vol, org=org, step=fine)
    top = top_view(cams, vol, org, fine, outdir)
    log("Building mesh…"); verts, faces = mesh_from(vol, org, fine)
    log("Colouring…"); col = colours(cams, verts, faces)
    write_stl(os.path.join(outdir, "model.stl"), verts, faces); write_ply(os.path.join(outdir, "model.ply"), verts, faces, col); write_obj(os.path.join(outdir, "model.obj"), verts, faces, col)
    ext = verts.max(0) - verts.min(0)
    cv2.imwrite(os.path.join(outdir, "mask_example.jpg"), _overlay(cams[len(cams) // 2], masks[len(cams) // 2]))
    rep = dict(units="mm", sheet=SHEET["name"], photos_used=len(cams), lens_fit_px=round(rms, 3), focal_px=round(float(cams[0]["K"][0, 0]), 1),
               bbox_x_mm=round(float(ext[0]), 2), bbox_y_mm=round(float(ext[1]), 2), height_mm=round(float(ext[2]), 2),
               volume_cm3=round(float(vol.sum() * fine ** 3 / 1000), 2), triangles=int(len(faces)),
               per_photo=[dict(file=c["name"], tags=c["n"], tag_err_px=round(c["err"], 2)) for c in cams],
               caveats=["Visual hull: outside shape is measured, hollows/dents are filled in.", "Light/white objects on white paper may be cut away: use a contrasting object or mat.",
                        "Edges can be up to about 1 voxel (0.5 mm) plus photo blur off."])
    rep["warnings"] = warnings(cams, rep); rep["top_view"] = top
    if dropped: rep["warnings"].insert(0, f"{len(dropped)} photo(s) did not match the others and were ignored (the object may have been bumped): " + ", ".join(dropped[:8]) + ". Keep the object and sheet perfectly still, move only the phone.")
    if ious:
        rep["photo_agreement"] = [round(v, 2) for v in ious]
        if float(np.median(ious)) < 0.8: rep["warnings"].insert(0, f"The photos agree poorly with each other (typical {np.median(ious):.2f}, a still scan gives about 0.9). The object or sheet probably shifted during the scan, or the photos are blurry or badly lit. Treat the sizes as unreliable and rescan without touching anything.")
    montage(cams, masks, ious, os.path.join(outdir, "diag_masks.jpg"))
    json.dump(rep, open(os.path.join(outdir, "report.json"), "w"), indent=1)
    log("Done."); return rep


def top_view(cams, vol, org, step, outdir):
    """Straight-down picture of the object's top surface (mm-accurate) + automatic hole suggestions."""
    fp = vol.any(2)
    if not fp.any(): return None
    top = (vol.shape[2] - np.argmax(vol[:, :, ::-1], axis=2)) * step           # height of the top surface per column (mm)
    ix = np.where(fp.any(1))[0]; iy = np.where(fp.any(0))[0]; m = int(3 / step)
    i0, i1 = max(0, ix[0] - m), min(vol.shape[0], ix[-1] + 1 + m); j0, j1 = max(0, iy[0] - m), min(vol.shape[1], iy[-1] + 1 + m)
    x0, y0 = org[0] + i0 * step, org[1] + j0 * step; wmm, hmm = (i1 - i0) * step, (j1 - j0) * step
    ppm = min(10.0, 1600.0 / max(wmm, hmm)); W, H = int(wmm * ppm), int(hmm * ppm)
    u, v = np.meshgrid((np.arange(W) + .5) / ppm, (np.arange(H) + .5) / ppm)
    ci = np.clip(((u / step).astype(int)) + 0, 0, i1 - i0 - 1) + i0; cj = np.clip(((v / step).astype(int)), 0, j1 - j0 - 1) + j0
    hh = top[ci, cj]; inside = fp[ci, cj]
    P = np.stack([(x0 + u).ravel(), (y0 + v).ravel(), (-hh).ravel()], 1).astype(np.float32)
    O = obj_centre(); best = max(cams, key=lambda c: abs(c["C"][2]) / np.linalg.norm(c["C"] - O))
    uu, vv, z = project(best, P); ih, iw = best["im"].shape[:2]; ok = (z > 0) & (uu >= 0) & (uu < iw - 1) & (vv >= 0) & (vv < ih - 1)
    img = np.full((H * W, 3), 200, np.uint8); img[ok] = best["im"][vv[ok].astype(int), uu[ok].astype(int)]; img = img.reshape(H, W, 3)
    cv2.imwrite(os.path.join(outdir, "top_view.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); sat = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 1]
    paper = np.percentile(gray[~inside], 85) if (~inside).sum() > 500 else np.percentile(gray, 90)
    cand = (inside & (gray > .8 * paper) & (sat < 60)).astype(np.uint8)
    cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(cand, 8); sug = []
    for k in range(1, n):
        a = st[k, cv2.CC_STAT_AREA] / ppm ** 2
        if not 1.5 <= a <= 400: continue
        mk = (lab == k).astype(np.uint8); ring = cv2.dilate(mk, np.ones((5, 5), np.uint8)).astype(bool)
        if not inside[ring].all(): continue                     # touches the outline: not a hole
        cnt = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0][0]; per = cv2.arcLength(cnt, True)
        if per == 0 or 4 * np.pi * a * ppm ** 2 / per ** 2 < .7: continue
        sug.append(dict(x=round(float(x0 + cen[k][0] / ppm), 2), y=round(float(y0 + cen[k][1] / ppm), 2), d=round(float(2 * np.sqrt(a / np.pi)), 2), depth=None, auto=True))
    # holes the carving already found: enclosed empty regions inside the footprint
    from scipy import ndimage as ndi
    holes_px = ndi.binary_fill_holes(inside) & ~inside; lh, nh = ndi.label(holes_px)
    for k in range(1, nh + 1):
        mk = (lh == k); a = mk.sum() / ppm ** 2
        if a < 1.0 or a > 400: continue
        yy, xx = np.nonzero(mk); cx_, cy_ = xx.mean() + .5, yy.mean() + .5
        if any((s_["x"] - (x0 + cx_ / ppm)) ** 2 + (s_["y"] - (y0 + cy_ / ppm)) ** 2 < 4 for s_ in sug): continue
        sug.append(dict(x=round(float(x0 + cx_ / ppm), 2), y=round(float(y0 + cy_ / ppm), 2), d=round(float(2 * np.sqrt(a / np.pi)), 2), depth=None, auto=True, found="carved"))
    return dict(px_per_mm=ppm, x0=float(x0), y0=float(y0), w=W, h=H, suggestions=sug)


def apply_holes(ctx, holes, outdir, log=print, max_height=None):
    """Cut vertical holes (x, y, d mm, depth mm or None = through) out of the carved volume and re-mesh."""
    vol = ctx["vol"].copy(); org, step = ctx["org"], ctx["step"]
    xs = org[0] + (np.arange(vol.shape[0]) + .5) * step; ys = org[1] + (np.arange(vol.shape[1]) + .5) * step
    for hole in holes:
        x, y, d = float(hole["x"]), float(hole["y"]), float(hole["d"]); dep = hole.get("depth")
        i = np.where(np.abs(xs - x) <= d / 2 + step)[0]; j = np.where(np.abs(ys - y) <= d / 2 + step)[0]
        if not len(i) or not len(j): continue
        sub = vol[i[0]:i[-1] + 1, j[0]:j[-1] + 1]; m = (xs[i][:, None] - x) ** 2 + (ys[j][None, :] - y) ** 2 <= (d / 2) ** 2
        if dep is None: sub[m] = False
        else:
            tp = (vol.shape[2] - np.argmax(sub[:, :, ::-1], axis=2)); lo = np.maximum(0, tp - int(round(float(dep) / step)))
            hz = np.arange(vol.shape[2])[None, None, :]; sub[m[:, :, None] & (hz >= lo[:, :, None]) & (hz < tp[:, :, None])] = False
    if max_height:                       # flat object (e.g. a board): the carved height is only an upper bound, so cut at the real thickness
        vol[:, :, int(np.ceil(float(max_height) / step)):] = False
    verts, faces = mesh_from(vol, org, step); col = colours(ctx["cams"], verts, faces)
    write_stl(os.path.join(outdir, "model_holes.stl"), verts, faces); write_ply(os.path.join(outdir, "model_holes.ply"), verts, faces, col); write_obj(os.path.join(outdir, "model_holes.obj"), verts, faces, col)
    json.dump(dict(holes=holes, max_height=max_height), open(os.path.join(outdir, "holes.json"), "w"), indent=1)
    ext = verts.max(0) - verts.min(0)
    return dict(holes=len(holes), volume_cm3=round(float(vol.sum() * step ** 3 / 1000), 2), bbox_mm=[round(float(v), 2) for v in ext], triangles=int(len(faces)))


def warnings(cams, rep):
    w = []; O = obj_centre()
    el = np.array([np.degrees(np.arcsin(min(1, abs(c["C"][2] - O[2]) / np.linalg.norm(c["C"] - O)))) for c in cams])
    az = np.array([np.degrees(np.arctan2(c["C"][1] - O[1], c["C"][0] - O[0])) % 360 for c in cams])
    if len(cams) < 25: w.append(f"Only {len(cams)} usable photos. 40 or more gives a much better shape.")
    if (el < 35).sum() < 6: w.append("Few low-angle photos (under 35 degrees): the height will be over-estimated. Add a ring of low shots.")
    if (el > 70).sum() < 1: w.append("No photo from straight above: the top may be wrong.")
    gaps = np.diff(np.sort(np.append(az, az.min() + 360)))
    if gaps.max() > 70: w.append("Big gap in the walk-around (%d degrees without a photo). Fill it in." % gaps.max())
    if np.mean([c["err"] for c in cams]) > 1.5: w.append("The tags fit poorly (blurry photos or a bent/crumpled sheet). Measurements may be off.")
    if np.median([c["fgfrac"] for c in cams]) < 0.01: w.append("Almost no object found against the paper: a light or white object on white paper is cut away. Use a darker or more colourful object, or lay it on dark paper.")
    return w


def montage(cams, masks, ious, path, cell=260, cols=6):
    tiles = []
    for i, (c, m) in enumerate(zip(cams, masks)):
        t = _overlay(c, m); k = cell / max(t.shape[:2]); t = cv2.resize(t, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        tile = np.zeros((cell, cell, 3), np.uint8); tile[:t.shape[0], :t.shape[1]] = t
        cv2.putText(tile, f"{i}" + (f" {ious[i]:.2f}" if ious else ""), (4, 16), cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 255), 1); tiles.append(tile)
    while len(tiles) % cols: tiles.append(np.zeros((cell, cell, 3), np.uint8))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    cv2.imwrite(path, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])


def _overlay(cam, m):
    im = cam["im"].copy(); v, f = m
    im[v & ~f] = (im[v & ~f] * .75).astype(np.uint8); im[f] = (im[f] * .4 + np.array([0, 0, 255]) * .6).astype(np.uint8); return im


def read_input(path_or_bytes_list):
    """Accepts a .zip (photos + poses.json) or loose image files. Returns [(name, bytes)]."""
    out = []
    for name, data in path_or_bytes_list:
        if name in ("poses.json", "meta.json"): out.append((name, data)); continue
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in z.namelist():
                    if n.lower().endswith((".jpg", ".jpeg", ".png", ".heic")) or os.path.basename(n) in ("poses.json", "meta.json"): out.append((os.path.basename(n), z.read(n)))
        else: out.append((name, data))
    return out
