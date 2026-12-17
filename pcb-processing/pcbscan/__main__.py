import argparse, glob, json, os
import cv2
from . import capture, measure, mesh, calibrate as cal


def main():
    ap = argparse.ArgumentParser(prog="pcbscan", description="Measure a PCB from photos taken on target.pdf")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate", help="estimate camera lens parameters from >=6 photos of the target")
    c.add_argument("photos", nargs="+"); c.add_argument("--out", default="calib.json")
    m = sub.add_parser("measure", help="measure board + write 3D model")
    m.add_argument("photos", nargs="+"); m.add_argument("--out", default="out")
    m.add_argument("--calib"); m.add_argument("--thickness", type=float, default=1.6, help="board thickness mm (default 1.6, a guess: measure it!)")
    m.add_argument("--min-score", type=float, default=60)
    a = ap.parse_args()
    if a.cmd == "calibrate":
        rms, K, d = cal.calibrate([p for g in a.photos for p in glob.glob(g)], a.out)
        print(f"calibrated, reprojection RMS {rms:.3f} px, f={K[0,0]:.0f}px -> {a.out}")
        return
    os.makedirs(a.out, exist_ok=True)
    calib = capture.load_calib(a.calib)
    per, best = [], None
    for p in [q for g in a.photos for q in glob.glob(g)]:
        img = cv2.imread(p)
        if img is None:
            continue
        found = capture.detect(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        q = capture.assess(img, found, calib)
        rec = {"file": os.path.basename(p), "quality": q}
        if q["usable"] and q["score"] >= a.min_score:
            rect, _ = capture.rectify(img, found, calib, measure.PX, measure.EXTENT)
            seg = measure.segment_board(rect)
            if seg:
                d = measure.dims_from_contour(seg[0], seg[1])
                rec["dims"] = d
                per.append(d)
                if best is None or q["score"] > best[0]:
                    best = (q["score"], rect, seg)
        per_name = os.path.splitext(os.path.basename(p))[0]
        print(f"{rec['file']}: score {q['score']:.0f} markers {q['markers']}/6" + (f" -> {rec['dims']['length_mm']:.2f} x {rec['dims']['width_mm']:.2f} mm" if 'dims' in rec else " (skipped)") + "".join("\n    - " + h for h in q["hints"]))
        rec["name"] = per_name
        json.dump(rec, open(os.path.join(a.out, per_name + ".json"), "w"), indent=1, default=float)
    fused = measure.fuse(per)
    res = {"fused": fused}
    if best:
        _, rect, (cnt, holes) = best
        cv2.imwrite(os.path.join(a.out, "orthophoto.png"), rect)
        vis = rect.copy(); cv2.drawContours(vis, [cnt], -1, (0, 0, 255), 3)
        for h in holes: cv2.drawContours(vis, [h], -1, (255, 0, 0), 2)
        cv2.imwrite(os.path.join(a.out, "overlay.png"), cv2.resize(vis, None, fx=.25, fy=.25))
        res["mesh"] = mesh.build(cnt, holes, rect, measure.PX, a.thickness, os.path.join(a.out, "board"))
        res["thickness_mm_assumed"] = a.thickness
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    if fused:
        print(f"\nBOARD: {fused['length_mm']:.2f} x {fused['width_mm']:.2f} mm  (n={fused['n_photos']}, spread {fused['length_spread_mm']:.2f}/{fused['width_spread_mm']:.2f} mm)")
    else:
        print("No usable photos.")

main()
