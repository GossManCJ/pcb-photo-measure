"""Live offload: the phone streams preview frames, this PC finds the marker sheet, works out where the phone is,
tracks which angles are covered, tells the phone when to shoot, keeps the full-size photos and builds the model as they arrive.
The phone only runs the camera and draws what comes back."""
import json, math, os, threading, time, uuid
import numpy as np, cv2
from . import recon

RINGS = [dict(lo=15, hi=35, n=12), dict(lo=35, hi=55, n=12), dict(lo=55, hi=75, n=8), dict(lo=75, hi=90, n=1)]
CELLS = [dict(ri=ri, k=k, az=(k + .5) * 360 / r["n"] if r["n"] > 1 else 0, el=(r["lo"] + r["hi"]) / 2 if r["n"] > 1 else 90)
         for ri, r in enumerate(RINGS) for k in range(r["n"])]
def _O(): return recon.obj_centre()      # middle of the sheet, where the object sits
SESSIONS = {}
_det = None
_det_lock = threading.Lock()


def detector():
    global _det
    if _det is None:
        p = cv2.aruco.DetectorParameters()
        p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX      # sub-pixel corners: matter most at grazing angles
        p.adaptiveThreshWinSizeMin = 3; p.adaptiveThreshWinSizeMax = 63; p.adaptiveThreshWinSizeStep = 10
        p.minMarkerPerimeterRate = 0.012                                # tags get tiny when the phone is low and far
        p.polygonalApproxAccuracyRate = 0.06                            # tolerate strongly foreshortened squares
        p.maxErroneousBitsInBorderRate = 0.5; p.errorCorrectionRate = 0.9
        p.minOtsuStdDev = 3.0; p.perspectiveRemovePixelPerCell = 8; p.perspectiveRemoveIgnoredMarginPerCell = 0.2
        _det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(recon.DICT), p)
    return _det


def find_tags(gray, sess):
    """Returns dict id -> 4x2 float32 corners (image px). Tries the plain image, then a contrast-boosted one.
    The sheet is the one chosen on the PC page; on 'auto' ring tag ids switch it to the ring sheet and it stays there for the session
    (ids 0-5 exist on both sheets, so seeing only those must never flip a ring sheet back to the old one)."""
    out = {}; pref = recon.PREF["sheet"]
    with _det_lock:
        for g in (gray, cv2.createCLAHE(3.0, (8, 8)).apply(gray)):
            c, ids, _ = detector().detectMarkers(g)
            if pref != "auto": sess.sheet = pref
            elif ids is not None and len(ids) and ids.max() > 5: sess.sheet = recon.PREF["ring"]
            recon.use_sheet(sess.sheet)
            if ids is not None:
                for q, i in zip(c, ids.ravel()):
                    if int(i) in recon.SHEET["tags"] and int(i) not in out: out[int(i)] = q.reshape(4, 2).astype(np.float32)
            if len(out) >= 4: break
    recon.use_sheet(sess.sheet)
    return out


def pose(tags, w, h, f_hint=None):
    """PnP on all visible tag corners. Focal length: searched per frame until the session has a stable median."""
    ids = sorted(tags)
    o = np.concatenate([recon.corners(i) for i in ids]); p = np.concatenate([tags[i] for i in ids]).astype(np.float64)
    m = max(w, h)

    def solve(f):
        K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]])
        ok, r, t = cv2.solvePnP(o, p, K, None, flags=cv2.SOLVEPNP_IPPE)
        if not ok: return None
        e = np.linalg.norm(cv2.projectPoints(o, r, t, K, None)[0].reshape(-1, 2) - p, axis=1).mean()
        return e, r, t, f
    if f_hint: best = solve(f_hint)
    else:
        best = None
        for f in np.arange(.55, 1.85, .1) * m:
            s = solve(f)
            if s and (best is None or s[0] < best[0]): best = s
        if best:
            lo, hi = best[3] - .1 * m, best[3] + .1 * m
            for _ in range(10):
                a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3; sa, sb = solve(a), solve(b)
                if not sa or not sb: break
                if sa[0] < sb[0]: hi = b; best = sa if sa[0] < best[0] else best
                else: lo = a; best = sb if sb[0] < best[0] else best
    if not best: return None
    e, r, t, f = best
    R, _ = cv2.Rodrigues(r); C = (-R.T @ t).ravel(); O = _O(); v = C - O; d = float(np.linalg.norm(v))
    if C[2] > 0: return None                                            # camera must be above the paper (z<0)
    az = math.degrees(math.atan2(v[1], v[0])) % 360; el = math.degrees(math.asin(min(1, abs(v[2]) / d)))
    cen = cv2.projectPoints(O.reshape(1, 3), r, t, np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]]), None)[0].ravel()
    return dict(az=az, el=el, dist=d, C=C.tolist(), f=float(f), err=float(e), obj=[float(cen[0] / w - .5), float(cen[1] / h - .5)])


def dir_of(az, el):
    a, e = math.radians(az), math.radians(el)
    return np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


def sep(a, b):
    return math.degrees(math.acos(max(-1, min(1, float(dir_of(a["az"], a["el"]) @ dir_of(b["az"], b["el"]))))))


def cell_of(az, el):
    ri = next((i for i, r in enumerate(RINGS) if el < r["hi"]), len(RINGS) - 1); r = RINGS[ri]
    k = 0 if r["n"] == 1 else int(((az % 360) / 360) * r["n"])
    return next(i for i, c in enumerate(CELLS) if c["ri"] == ri and c["k"] == k)


def sharpness(gray):
    return float(cv2.Laplacian(gray, cv2.CV_32F).var())


class Session:
    def __init__(self, start_job, workdir):
        self.id = uuid.uuid4().hex[:10]; self.dir = os.path.join(workdir, "live_" + self.id); os.makedirs(self.dir, exist_ok=True)
        self.start_job = start_job; self.lock = threading.Lock()
        self.photos = []            # dict(name, data, az, el, sharp, cell)
        self.covered = set(); self.cur = None; self.steady = 0; self.f_samples = []; self.t0 = time.time()
        self.model = dict(state="idle", rep=None, log=[], at=0, error=None, job=None)
        self.last_seen = time.time(); self.frames = 0; self.sheet = recon.PREF["sheet"] if recon.PREF["sheet"] != "auto" else "legacy"

    # ---- per preview frame -------------------------------------------------------------------------
    def frame(self, jpg):
        self.last_seen = time.time(); self.frames += 1
        im = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_GRAYSCALE)
        if im is None: return dict(error="bad image")
        h, w = im.shape
        tags = find_tags(im, self); n = len(tags)
        res = dict(n=n, w=w, h=h, tags=[[[float(x) / w, float(y) / h] for x, y in q] for q in tags.values()])
        fh = float(np.median(self.f_samples)) * max(w, h) if len(self.f_samples) >= 4 else None
        p = pose(tags, w, h, fh) if n >= 2 else None
        was = self.cur; self.cur = p
        if p and n >= 3 and p["err"] < 1.5:
            self.f_samples.append(p["f"] / max(w, h)); self.f_samples = self.f_samples[-40:]
        res.update(self.guidance(p, was, n, im))
        res["f_stable"] = len(self.f_samples) >= 4
        res.update(self.state_brief())
        if p: res["cur"] = dict(az=p["az"], el=p["el"])
        return res

    def target(self):
        frm = self.cur or (self.photos[-1] if self.photos else dict(az=90, el=30)); best, bd = -1, 1e9
        for i, c in enumerate(CELLS):
            if i not in self.covered:
                d = sep(frm, c)
                if d < bd: bd, best = d, i
        return best

    def guidance(self, p, was, n, im):
        g = dict(capture=False, target=self.target())
        if not p:
            g.update(msg=("Only %d tag seen. Keep the whole sheet in view." % n) if n < 2 else "Cannot place the phone yet. Hold steady, sheet flat in view." if n else "Point the camera at the marker sheet.", level="bad"); self.steady = 0; return g
        if was and np.linalg.norm(np.array(p["C"]) - np.array(was["C"])) < .012 * p["dist"]: self.steady += 1
        else: self.steady = 0
        tg = g["target"]
        if n < 3: g.update(msg="Only %d of 6 tags visible. Step back or tilt so more show." % n, level="warn"); return g
        if abs(p["obj"][0]) > .32 or abs(p["obj"][1]) > .32: g.update(msg="Aim so the cross is near the middle of the screen.", level="warn"); return g
        if p["el"] < 12: g.update(msg="Too low. Raise the phone a bit.", level="warn"); return g
        here = cell_of(p["az"], p["el"]); near = min([sep(q, p) for q in self.photos] or [999])
        if tg < 0: g.update(msg="All angles covered. Tap Finish.", level="ok"); return g
        if here in self.covered or near < 8:
            cl = CELLS[tg]; da = ((cl["az"] - p["az"] + 540) % 360) - 180; de = cl["el"] - p["el"]; out = []
            if cl["el"] >= 89 and p["el"] < 75: out.append("lift the phone to look straight down")
            else:
                if abs(da) > 8: out.append("walk %d° %s round the object" % (round(abs(da)), "clockwise" if da > 0 else "anticlockwise"))
                if de > 8: out.append("raise the phone higher")
                elif de < -8: out.append("lower the phone")
            g.update(msg=("Go to the blue slice: " + ", ".join(out) + ".") if out else "Hold here…", level=""); return g
        if self.steady >= 2: g.update(msg="Capturing…", level="ok", capture=True)
        else: g.update(msg="New angle. Hold still…", level="ok")
        return g

    # ---- full-size photo ---------------------------------------------------------------------------
    def photo(self, jpg):
        im = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        if im is None: return dict(ok=False, why="Could not read that photo.")
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); h, w = g.shape
        small = cv2.resize(g, None, fx=1600 / max(w, h), fy=1600 / max(w, h), interpolation=cv2.INTER_AREA) if max(w, h) > 1600 else g
        tags = find_tags(small, self)
        if len(tags) < 3: return dict(ok=False, why="Sheet not clear enough in that photo (%d of 6 tags). Not kept." % len(tags), **self.state_brief())
        k = small.shape[1] / w
        p = pose({i: q / k for i, q in tags.items()}, w, h, float(np.median(self.f_samples)) * max(w, h) if len(self.f_samples) >= 4 else None)
        if not p: return dict(ok=False, why="Could not work out where that photo was taken from.", **self.state_brief())
        s = sharpness(small)
        with self.lock:
            if len(self.photos) >= 3 and s < .5 * float(np.median([q["sharp"] for q in self.photos])):
                return dict(ok=False, why="That photo is blurry. Not kept: hold still.", **self.state_brief())
            near = min([sep(q, p) for q in self.photos] or [999])
            if near < 5: return dict(ok=False, why="Too close to a photo you already have. Move on.", **self.state_brief())
            cell = cell_of(p["az"], p["el"]); name = "img_%03d.jpg" % (len(self.photos) + 1)
            self.photos.append(dict(name=name, data=jpg, az=p["az"], el=p["el"], sharp=s, cell=cell, n=len(tags))); self.covered.add(cell)
            open(os.path.join(self.dir, name), "wb").write(jpg)
        self.maybe_build()
        return dict(ok=True, near=near if near < 999 else None, **self.state_brief())

    # ---- model builds while photos arrive ---------------------------------------------------------
    def maybe_build(self, force=False):
        m = self.model
        if m["state"] == "building" or len(self.photos) < 8: return
        if not force and len(self.photos) - m["at"] < 6: return
        m["state"] = "building"; m["at"] = len(self.photos); items = [(p["name"], p["data"]) for p in self.photos]
        threading.Thread(target=self._build, args=(items,), daemon=True).start()

    def _build(self, items):
        m = self.model; t0 = time.time()
        try:
            ctx = {}; out = os.path.join(self.dir, "quick")
            m["rep"] = recon.run(items, out, log=lambda s: m["log"].append(s), ctx=ctx, sheet=self.sheet); m["error"] = None
            m["secs"] = round(time.time() - t0, 1); m["ver"] = m.get("ver", 0) + 1
        except Exception as e:
            m["error"] = "%s: %s" % (type(e).__name__, str(e)[:200])
        m["state"] = "idle"

    def state_brief(self):
        r = self.model.get("rep") or {}
        mod = dict(state=self.model["state"], error=self.model["error"], photos_used=r.get("photos_used"), secs=self.model.get("secs"),
                   size=[r.get("bbox_x_mm"), r.get("bbox_y_mm"), r.get("height_mm")] if r else None, job=self.model["job"])
        return dict(photos=len(self.photos), covered=sorted(self.covered), total=len(CELLS), model=mod)

    def finish(self, mode):
        """Hand every photo to the normal PC job (quick model + COLMAP) so the PC page shows progress."""
        if len(self.photos) < 5: return dict(error="Need at least 5 photos.")
        with self.lock:           # a retried Finish (slow Wi-Fi, double tap) must not start a second reconstruction
            if self.model["job"]: return dict(job=self.model["job"], again=True)
            jid = self.start_job([(p["name"], p["data"]) for p in self.photos], mode, self.sheet); self.model["job"] = jid
        return dict(job=jid)


def new_session(start_job, workdir):
    s = Session(start_job, workdir); SESSIONS[s.id] = s
    return s


def config():
    return dict(rings=RINGS, cells=CELLS)
