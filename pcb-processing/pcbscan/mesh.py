"""3D model: extruded board outline (+ holes) with a textured top face. Writes OBJ+MTL+PNG and STL."""
import numpy as np
import cv2
import mapbox_earcut as earcut


def _poly_mm(cnt, px, eps_mm=0.15):
    a = cv2.approxPolyDP(cnt, eps_mm * px, True)[:, 0, :].astype(np.float64) / px
    return a


def build(cnt, holes, rect_bgr, px, thickness_mm, out_prefix, origin_mm=(0, 0)):
    outer = _poly_mm(cnt, px)
    hole_polys = [_poly_mm(h, px, 0.1) for h in holes]
    # centre the model on its bbox centre (mm)
    c = (outer.min(0) + outer.max(0)) / 2
    rings = [outer] + hole_polys
    verts2 = np.concatenate(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    tri = np.asarray(earcut.triangulate_float64(verts2, ends), np.int64).reshape(-1, 3)
    n = len(verts2)
    t = thickness_mm
    # model coords: x right, y up (flip image y), z up. top face at z=t.
    def V(p, z):
        return [p[0] - c[0], -(p[1] - c[1]), z]
    verts = [V(p, 0) for p in verts2] + [V(p, t) for p in verts2]
    faces = []
    for a, b, d in tri:  # top (ccw seen from +z after y flip -> reverse order)
        faces.append((n + a, n + d, n + b))
        faces.append((a, b, d))  # bottom
    start = 0
    for k, r in enumerate(rings):
        m = len(r)
        for i in range(m):
            a, b = start + i, start + (i + 1) % m
            if k == 0:
                faces += [(a, b, n + b), (a, n + b, n + a)]
            else:
                faces += [(b, a, n + a), (b, n + a, n + b)]
        start += m
    verts = np.array(verts); faces = np.array(faces)
    # fix orientation globally by signed volume
    v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    vol = np.sum(np.einsum('ij,ij->i', v0, np.cross(v1, v2))) / 6
    if vol < 0:
        faces = faces[:, ::-1]
    # texture: crop of the orthophoto around bbox
    x0, y0 = (outer.min(0) * px).astype(int); x1, y1 = (outer.max(0) * px).astype(int)
    tex = rect_bgr[y0:y1, x0:x1]
    cv2.imwrite(out_prefix + "_top.png", tex)
    uv = lambda p: ((p[0] * px - x0) / max(x1 - x0, 1), 1 - (p[1] * px - y0) / max(y1 - y0, 1))
    with open(out_prefix + ".mtl", "w") as f:
        f.write("newmtl top\nKd 1 1 1\nmap_Kd %s\nnewmtl side\nKd 0.1 0.35 0.2\n" % (out_prefix.split("/")[-1] + "_top.png"))
    with open(out_prefix + ".obj", "w") as f:
        f.write("mtllib %s.mtl\n" % out_prefix.split("/")[-1])
        for p in verts: f.write("v %.4f %.4f %.4f\n" % tuple(p))
        for p in verts2: f.write("vt %.5f %.5f\n" % uv(p))
        f.write("vt 0 0\n")
        dummy = n + 1
        topset = set(range(n, 2 * n))
        for fc in faces:
            top = all(i >= n for i in fc) and np.allclose(verts[fc][:, 2], t)
            # top faces reference uv by base vertex index
            if top:
                f.write("usemtl top\nf " + " ".join("%d/%d" % (i + 1, i - n + 1) for i in fc) + "\n")
            else:
                f.write("usemtl side\nf " + " ".join("%d/%d" % (i + 1, dummy) for i in fc) + "\n")
    # binary STL
    nrm = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    with open(out_prefix + ".stl", "wb") as f:
        f.write(b"pcbscan".ljust(80, b" ")); f.write(np.uint32(len(faces)).tobytes())
        rec = np.zeros(len(faces), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        rec["n"] = nrm; rec["v"] = verts[faces]
        f.write(rec.tobytes())
    ext = verts.max(0) - verts.min(0)
    return {"bbox_mm": [float(x) for x in ext], "triangles": int(len(faces)), "volume_mm3": float(abs(vol))}
