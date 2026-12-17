"""Photos of an object on the marker sheet -> metric 3D mesh (visual hull, millimetres). No GPU, no cloud.

Sheet frame: origin top-left of A4, x right, y down, z = 0 on paper. Camera sits at z<0, so 'up' = -z.
Steps: detect the 6 ArUco tags in every photo -> calibrate lens (focal length, distortion) jointly -> per-photo pose
-> separate object from paper in each photo -> carve a voxel grid (coarse, then fine) -> marching cubes -> STL/OBJ/PLY.
"""
import json, os, zipfile, io
import numpy as np, cv2

DICT = cv2.aruco.DICT_4X4_50
S = 15.0
TL = {0: (20, 55), 1: (175, 55), 4: (20, 130), 5: (175, 130), 3: (20, 205), 2: (175, 205)}
PAPER = (0, 0, 210, 297)
WORK = (12.0, 38.0, 198.0, 246.0)          # x0,y0,x1,y1: where the object may stand (clear of title text)
BARS = [(10, 86, 20, 194), (52, 246, 158, 254)]   # printed 100 mm rulers (x0,y0,x1,y1)


def corners(i):
    x, y = TL[i]
    return np.array([[x, y, 0], [x + S, y, 0], [x + S, y + S, 0], [x, y + S, 0]], np.float32)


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
            if int(i) in TL:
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
    valid = np.zeros((h, w), np.uint8); cv2.fillConvexPoly(valid, poly(*WORK), 1)
    for i in TL:
        x, y = TL[i]; cv2.fillConvexPoly(valid, poly(x - 4, y - 4, x + S + 4, y + S + 4), 0)
    for b in BARS: cv2.fillConvexPoly(valid, poly(*b), 0)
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


def carve(cams, masks, box, step, hmax, log=print, tol=1):
    """Voxel grid in 'up' coordinates (x,y,h); returns bool volume and (x0,y0) origin."""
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
    keep = (valid_n >= max(4, len(cams) // 3)) & (miss <= tol)
    vol = keep.reshape(gx.shape)
    return vol, (xs[0] - step / 2, ys[0] - step / 2), P, keep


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


def run(images, outdir, log=print, hmax=120.0, fine=0.5, ctx=None):
    """images: list of (name, jpeg bytes). Writes mesh files + report.json to outdir."""
    os.makedirs(outdir, exist_ok=True)
    log("Reading photos…"); ims = load_images(images, log)
    log(f"Finding the marker sheet in {len(ims)} photos…"); cams, rms = calibrate(ims, log)
    log("Separating object from paper…")
    masks = [segment(c) for c in cams]
    for c, (v, f) in zip(cams, masks):
        c["fgfrac"] = float(f.sum() / max(1, v.sum()))
    box = (WORK[0], WORK[1], WORK[2], WORK[3])
    log("Coarse carve…"); vol, org, P, keep = carve(cams, masks, box, 2.0, hmax)
    if not vol.any(): raise RuntimeError("Nothing found on the sheet. Is the object darker or more colourful than the paper?")
    vol = keep_largest(vol); idx = np.argwhere(vol); lo = idx.min(0) * 2.0 + [box[0], box[1], 0] - 4; hi = (idx.max(0) + 1) * 2.0 + [box[0], box[1], 0] + 4
    fb = (max(lo[0], WORK[0]), max(lo[1], WORK[1]), min(hi[0], WORK[2]), min(hi[1], WORK[3])); fh = min(hmax, hi[2])
    log(f"Fine carve at {fine} mm…"); vol, org, P, keep = carve(cams, masks, fb, fine, fh)
    vol = keep_largest(vol)
    if ctx is not None: ctx.update(cams=cams, vol=vol, org=org, step=fine)
    log("Building mesh…"); verts, faces = mesh_from(vol, org, fine)
    log("Colouring…"); col = colours(cams, verts, faces)
    write_stl(os.path.join(outdir, "model.stl"), verts, faces); write_ply(os.path.join(outdir, "model.ply"), verts, faces, col); write_obj(os.path.join(outdir, "model.obj"), verts, faces, col)
    ext = verts.max(0) - verts.min(0)
    cv2.imwrite(os.path.join(outdir, "mask_example.jpg"), _overlay(cams[len(cams) // 2], masks[len(cams) // 2]))
    rep = dict(units="mm", photos_used=len(cams), lens_fit_px=round(rms, 3), focal_px=round(float(cams[0]["K"][0, 0]), 1),
               bbox_x_mm=round(float(ext[0]), 2), bbox_y_mm=round(float(ext[1]), 2), height_mm=round(float(ext[2]), 2),
               volume_cm3=round(float(vol.sum() * fine ** 3 / 1000), 2), triangles=int(len(faces)),
               per_photo=[dict(file=c["name"], tags=c["n"], tag_err_px=round(c["err"], 2)) for c in cams],
               caveats=["Visual hull: outside shape is measured, hollows/dents are filled in.", "Light/white objects on white paper may be cut away: use a contrasting object or mat.",
                        "Edges can be up to about 1 voxel (0.5 mm) plus photo blur off."])
    rep["warnings"] = warnings(cams, rep)
    json.dump(rep, open(os.path.join(outdir, "report.json"), "w"), indent=1)
    log("Done."); return rep


def warnings(cams, rep):
    w = []; O = np.array([105.0, 137.5, 0.0])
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


def _overlay(cam, m):
    im = cam["im"].copy(); v, f = m
    im[v & ~f] = (im[v & ~f] * .75).astype(np.uint8); im[f] = (im[f] * .4 + np.array([0, 0, 255]) * .6).astype(np.uint8); return im


def read_input(path_or_bytes_list):
    """Accepts a .zip (photos + poses.json) or loose image files. Returns [(name, bytes)]."""
    out = []
    for name, data in path_or_bytes_list:
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in z.namelist():
                    if n.lower().endswith((".jpg", ".jpeg", ".png", ".heic")): out.append((os.path.basename(n), z.read(n)))
        else: out.append((name, data))
    return out
