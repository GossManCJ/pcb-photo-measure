"""Detailed model: COLMAP dense stereo with the known (marker-derived, millimetre) camera poses -> fused points -> Poisson mesh.
No structure-from-motion: poses come from the marker sheet, so the result is metric by construction.
Needs an NVIDIA GPU (COLMAP patch_match_stereo is CUDA). Falls back to the hull model if anything fails."""
import time, os, sys, shutil, subprocess, urllib.request, zipfile, json
import numpy as np, cv2
from . import recon

COLMAP_URL = "https://github.com/colmap/colmap/releases/download/4.2.1/colmap-x64-windows-cuda.zip"


def find_colmap():
    cands = [os.environ.get("SCAN3D_COLMAP", "")]
    here = os.path.dirname(os.path.abspath(sys.argv[0])) if sys.argv and sys.argv[0] else os.getcwd()
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Scan3D", "colmap")
    for root in (os.path.join(here, "colmap"), base):
        for dp, _, fn in os.walk(root):
            for n in fn:
                if n.lower() in ("colmap.exe", "colmap"): cands.append(os.path.join(dp, n))
    cands.append(shutil.which("colmap") or "")
    for c in cands:
        if c and os.path.isfile(c): return c
    return None


def download_colmap(log):
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Scan3D"); os.makedirs(base, exist_ok=True)
    zp = os.path.join(base, "colmap.zip"); log("Downloading COLMAP (about 400 MB, once only)…")
    req = urllib.request.Request(COLMAP_URL, headers={"User-Agent": "scan3d"})
    with urllib.request.urlopen(req) as r, open(zp, "wb") as f:
        tot = int(r.headers.get("Content-Length", 0)); got = 0; nxt = 0
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b); got += len(b)
            if got >= nxt: log(f"  downloaded {got >> 20} of {tot >> 20} MB"); nxt += 50 << 20
    log("Unpacking COLMAP…"); zipfile.ZipFile(zp).extractall(os.path.join(base, "colmap")); os.remove(zp)
    c = find_colmap()
    if not c: raise RuntimeError("COLMAP download did not contain colmap.exe")
    return c


def sh(colmap, args, log, cwd=None):
    """Runs one COLMAP step, streaming its output so the page can show a progress bar (log lines starting '@' are progress only)."""
    log("  colmap " + " ".join(args[:1])); tail = []
    p = subprocess.Popen([colmap] + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
    last = 0.0
    for line in p.stdout:
        tail.append(line); tail[:] = tail[-30:]
        if ("/" in line) and time.time() - last > 0.5: log("@" + line.strip()[:120]); last = time.time()
    p.wait()
    if p.returncode != 0: raise RuntimeError(f"colmap {args[0]} failed:\n" + "".join(tail)[-700:])
    return "".join(tail)


def quat(R):
    """Hamilton quaternion (w,x,y,z) of rotation matrix R (world -> camera)."""
    t = np.trace(R)
    if t > 0: s = np.sqrt(t + 1) * 2; q = [s / 4, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(R))); j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(R[i, i] - R[j, j] - R[k, k] + 1) * 2; q = [0, 0, 0, 0]; q[0] = (R[k, j] - R[j, k]) / s; q[1 + i] = s / 4
        q[1 + j] = (R[j, i] + R[i, j]) / s; q[1 + k] = (R[k, i] + R[i, k]) / s
    q = np.array(q); return q / np.linalg.norm(q)


def write_workspace(cams, root, log):
    """Undistort photos, write COLMAP text model with known poses (empty points3D)."""
    img_dir = os.path.join(root, "images"); sp = os.path.join(root, "sparse_manual"); os.makedirs(img_dir, exist_ok=True); os.makedirs(sp, exist_ok=True)
    h, w = cams[0]["im"].shape[:2]; K = cams[0]["K"]; dist = cams[0]["dist"]
    Kn, _ = cv2.getOptimalNewCameraMatrix(K, dist, (w, h), 0, (w, h))
    m1, m2 = cv2.initUndistortRectifyMap(K, dist, None, Kn, (w, h), cv2.CV_16SC2)
    with open(os.path.join(sp, "cameras.txt"), "w") as f:
        f.write(f"1 PINHOLE {w} {h} {Kn[0,0]:.6f} {Kn[1,1]:.6f} {Kn[0,2]+.5:.6f} {Kn[1,2]+.5:.6f}\n")
    open(os.path.join(sp, "points3D.txt"), "w").close()
    with open(os.path.join(sp, "images.txt"), "w") as f:
        for i, c in enumerate(cams):
            name = f"img_{i:03d}.jpg"; c["file"] = name
            cv2.imwrite(os.path.join(img_dir, name), cv2.remap(c["im"], m1, m2, cv2.INTER_LINEAR), [cv2.IMWRITE_JPEG_QUALITY, 97])
            q = quat(c["R"]); t = c["t"]
            f.write(f"{i+1} {q[0]:.9f} {q[1]:.9f} {q[2]:.9f} {q[3]:.9f} {t[0]:.6f} {t[1]:.6f} {t[2]:.6f} 1 {name}\n\n")
    write_workspace.last_K = Kn
    return Kn


def neighbours(cams, k=8):
    D = np.array([(c["C"] - recon_obj()) / np.linalg.norm(c["C"] - recon_obj()) for c in cams]); G = D @ D.T; out = []
    for i in range(len(cams)):
        o = np.argsort(-G[i]); out.append([int(j) for j in o if j != i][:k])
    return out


def recon_obj(): return recon.obj_centre()


PLY_T = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "<i2", "int16": "<i2", "ushort": "<u2", "uint16": "<u2",
         "int": "<i4", "int32": "<i4", "uint": "<u4", "uint32": "<u4", "float": "<f4", "float32": "<f4", "double": "<f8", "float64": "<f8"}


def read_ply(path):
    """Binary little-endian PLY with a vertex element and optionally triangle faces (list property of any int types)."""
    with open(path, "rb") as f:
        hdr = []
        while True:
            l = f.readline().decode("latin1").strip(); hdr.append(l)
            if l == "end_header": break
        body = f.read()
    if not any(h.startswith("format binary_little_endian") for h in hdr): raise RuntimeError("PLY is not binary little endian")
    els = []; cur = None
    for l in hdr:
        t = l.split()
        if t[:1] == ["element"]: cur = dict(name=t[1], n=int(t[2]), props=[]); els.append(cur)
        elif t[:1] == ["property"] and cur is not None: cur["props"].append(t[1:])
    V = F = None; off = 0
    for e in els:
        if e["name"] == "vertex":
            dt = np.dtype([(p[1], PLY_T[p[0]]) for p in e["props"]]); V = np.frombuffer(body, dt, e["n"], off); off += e["n"] * dt.itemsize
        elif e["name"] == "face" and e["props"] and e["props"][0][0] == "list":
            ct, it = PLY_T[e["props"][0][1]], PLY_T[e["props"][0][2]]; fd = np.dtype([("n", ct), ("i", it, 3)])
            F = np.frombuffer(body, fd, e["n"], off)["i"].astype(np.int64); off += e["n"] * fd.itemsize
        else:
            raise RuntimeError("unsupported PLY element " + e["name"])
    return V, F


def write_ply_points(path, V):
    n = len(V); has_n = "nx" in V.dtype.names; has_c = "red" in V.dtype.names
    props = "property float x\nproperty float y\nproperty float z\n" + ("property float nx\nproperty float ny\nproperty float nz\n" if has_n else "") + ("property uchar red\nproperty uchar green\nproperty uchar blue\n" if has_c else "")
    dt = [("x", "<f4"), ("y", "<f4"), ("z", "<f4")] + ([("nx", "<f4"), ("ny", "<f4"), ("nz", "<f4")] if has_n else []) + ([("red", "u1"), ("green", "u1"), ("blue", "u1")] if has_c else [])
    A = np.zeros(n, np.dtype(dt))
    for k in A.dtype.names: A[k] = V[k]
    with open(path, "wb") as f:
        f.write(f"ply\nformat binary_little_endian 1.0\nelement vertex {n}\n{props}end_header\n".encode()); f.write(A.tobytes())


def crop_to_hull(V, ctx):
    """Keep fused points that lie in the (dilated) visual hull. Hull is in 'up' coords (x,y,h); points are in sheet frame (z=-h)."""
    from scipy import ndimage as ndi
    vol, org, step = ctx["vol"], ctx["org"], ctx["step"]
    big = ndi.binary_dilation(vol, iterations=max(1, int(round(1.5 / step))))
    x, y, h = V["x"].astype(np.float64), V["y"].astype(np.float64), -V["z"].astype(np.float64)
    ix = np.floor((x - org[0]) / step).astype(int); iy = np.floor((y - org[1]) / step).astype(int); iz = np.floor(h / step).astype(int)
    ok = (ix >= 0) & (ix < big.shape[0]) & (iy >= 0) & (iy < big.shape[1]) & (iz >= 0) & (iz < big.shape[2])
    keep = np.zeros(len(V), bool); keep[ok] = big[ix[ok], iy[ok], iz[ok]]
    return V[keep]


MODES = {"fast": (1000, "false", 8, 5), "balanced": (1200, "true", 8, 7), "best": (2000, "true", 10, 9)}   # image size, geometric consistency, sources, window radius


def run_dense(cams, ctx, outdir, log, work=None, mode="fast"):
    size, geom, nsrc, wr = MODES.get(mode, MODES["fast"])
    colmap = find_colmap()
    if not colmap:
        if sys.platform != "win32": raise RuntimeError("COLMAP not found (set SCAN3D_COLMAP to colmap executable).")
        colmap = download_colmap(log)
    log(f"Using COLMAP: {colmap}")
    root = work or os.path.join(outdir, "colmap_work"); shutil.rmtree(root, ignore_errors=True); os.makedirs(root)
    write_workspace(cams, root, log)
    dense = os.path.join(root, "dense")
    sparse_in = "sparse_manual"; tri = False
    try:                       # triangulate matches with the known poses: gives COLMAP real sparse points (auto source views + depth range)
        log("Matching photos…")
        Kn = write_workspace.last_K
        sh(colmap, ["feature_extractor", "--database_path", "db.db", "--image_path", "images", "--ImageReader.single_camera", "1", "--ImageReader.camera_model", "PINHOLE",
                    "--ImageReader.camera_params", f"{Kn[0,0]:.6f},{Kn[1,1]:.6f},{Kn[0,2]+.5:.6f},{Kn[1,2]+.5:.6f}"], log, cwd=root)
        sh(colmap, ["exhaustive_matcher", "--database_path", "db.db"], log, cwd=root)
        os.makedirs(os.path.join(root, "sparse_tri"), exist_ok=True)
        sh(colmap, ["point_triangulator", "--database_path", "db.db", "--image_path", "images", "--input_path", "sparse_manual", "--output_path", "sparse_tri"], log, cwd=root)
        sparse_in = "sparse_tri"; tri = True
    except Exception as e:
        log("  point triangulation failed, using explicit settings instead: " + str(e)[:200])
    sh(colmap, ["image_undistorter", "--image_path", "images", "--input_path", sparse_in, "--output_path", "dense", "--output_type", "COLMAP", "--max_image_size", str(size)], log, cwd=root)
    args = ["patch_match_stereo", "--workspace_path", "dense", "--workspace_format", "COLMAP", "--PatchMatchStereo.geom_consistency", geom,
            "--PatchMatchStereo.max_image_size", str(size), "--PatchMatchStereo.window_radius", str(wr), "--PatchMatchStereo.filter_min_ncc", "0.1", "--PatchMatchStereo.cache_size", "6"]
    if not tri:
        nb = neighbours(cams, nsrc)
        with open(os.path.join(dense, "stereo", "patch-match.cfg"), "w") as f:
            for c, n in zip(cams, nb): f.write(c["file"] + "\n" + ", ".join(cams[j]["file"] for j in n) + "\n")
        dd = [float(np.linalg.norm(c["C"] - recon_obj())) for c in cams]
        args += ["--PatchMatchStereo.depth_min", f"{max(20.0, min(dd) - 140):.1f}", "--PatchMatchStereo.depth_max", f"{max(dd) + 140:.1f}"]
    log("Dense stereo on the GPU (the slow step, roughly 4 to 25 minutes)…")
    sh(colmap, args, log, cwd=root)
    log("Fusing depth maps…")
    sh(colmap, ["stereo_fusion", "--workspace_path", "dense", "--workspace_format", "COLMAP", "--input_type", "geometric" if geom == "true" else "photometric", "--output_path", "dense/fused.ply",
                "--StereoFusion.min_num_pixels", "2"], log, cwd=root)
    V, _ = read_ply(os.path.join(dense, "fused.ply")); log(f"  {len(V)} fused points")
    V = crop_to_hull(V, ctx); log(f"  {len(V)} points on the object")
    if len(V) < 5000: raise RuntimeError("Too few dense points on the object (photos too blurry or object too smooth/shiny).")
    write_ply_points(os.path.join(dense, "crop.ply"), V)
    log("Meshing…")
    sh(colmap, ["poisson_mesher", "--input_path", "dense/crop.ply", "--output_path", "dense/mesh.ply", "--PoissonMeshing.depth", "10", "--PoissonMeshing.trim", "6"], log, cwd=root)
    M, F = read_ply(os.path.join(dense, "mesh.ply"))
    verts = np.stack([M["x"], M["y"], -M["z"]], 1).astype(np.float64)       # to (x, y, up)
    # drop anything that is not close to the dilated hull (Poisson balloons into empty space) and below the paper
    # Poisson bloats the outline by a couple of mm. The carved hull is an outer bound, so snap every vertex that is outside it onto the hull;
    # vertices far away (balloons into empty space) are dropped with their faces.
    from scipy import ndimage as ndi
    vol, org, step = ctx["vol"], ctx["org"], ctx["step"]
    dist, (ei, ej, ek) = ndi.distance_transform_edt(~vol, return_indices=True)
    ix = np.clip(np.floor((verts[:, 0] - org[0]) / step).astype(int), 0, vol.shape[0] - 1); iy = np.clip(np.floor((verts[:, 1] - org[1]) / step).astype(int), 0, vol.shape[1] - 1)
    iz = np.clip(np.floor(verts[:, 2] / step).astype(int), 0, vol.shape[2] - 1)
    d = dist[ix, iy, iz] * step; out = d > 0
    ok = d <= 3.0
    sx, sy, sz = ei[ix, iy, iz], ej[ix, iy, iz], ek[ix, iy, iz]
    verts[out, 0] = org[0] + (sx[out] + .5) * step; verts[out, 1] = org[1] + (sy[out] + .5) * step; verts[out, 2] = (sz[out] + .5) * step
    ok &= verts[:, 2] > -0.3
    fk = ok[F].all(1); F2 = F[fk]; remap = -np.ones(len(verts), np.int64); used = np.unique(F2); remap[used] = np.arange(len(used))
    verts = verts[used]; F2 = remap[F2]; verts[:, 2] = np.maximum(verts[:, 2], 0)
    col = recon.colours(cams, verts, F2)
    recon.write_stl(os.path.join(outdir, "model_detailed.stl"), verts, F2); recon.write_ply(os.path.join(outdir, "model_detailed.ply"), verts, F2, col); recon.write_obj(os.path.join(outdir, "model_detailed.obj"), verts, F2, col)
    ext = verts.max(0) - verts.min(0)
    shutil.rmtree(os.path.join(root, "images"), ignore_errors=True); shutil.rmtree(os.path.join(dense, "images"), ignore_errors=True); shutil.rmtree(os.path.join(dense, "stereo"), ignore_errors=True)
    return dict(detailed_bbox_x_mm=round(float(ext[0]), 2), detailed_bbox_y_mm=round(float(ext[1]), 2), detailed_height_mm=round(float(ext[2]), 2), detailed_triangles=int(len(F2)), dense_points=int(len(V)))
