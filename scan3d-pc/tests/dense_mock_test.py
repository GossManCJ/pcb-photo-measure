"""Runs run_dense with a fake colmap to catch Python-side bugs before the GPU steps."""
import sys, os, shutil, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
exec(open(os.path.join(os.path.dirname(__file__), "synth_test.py")).read().split("t0 = time.time()")[0])
from scan3d import dense
ctx = {}; recon.run(imgs[:30], "/tmp/o3", log=lambda m: None, ctx=ctx)
dense.find_colmap = lambda: "fake"; cmds = []
def fake(colmap, args, log, cwd=None):
    cmds.append(args)
    if args[0] == "image_undistorter": os.makedirs(os.path.join(cwd, "dense", "stereo"), exist_ok=True)
    if args[0] == "stereo_fusion":   # pretend fused points = points on the true ellipsoid surface
        n = 60000; u = np.random.randn(n, 3); u /= np.linalg.norm(u, axis=1, keepdims=True); p = np.array([105, 145, 0]) + u * [30, 50, 18]; p = p[p[:, 2] <= 0] if False else p
        p[:, 2] = -np.abs(p[:, 2] - 0); V = np.zeros(len(p), np.dtype([("x","<f4"),("y","<f4"),("z","<f4"),("nx","<f4"),("ny","<f4"),("nz","<f4"),("red","u1"),("green","u1"),("blue","u1")]))
        V["x"], V["y"], V["z"] = p.T; V["nx"], V["ny"], V["nz"] = u[:, 0], u[:, 1], -np.abs(u[:, 2]); V["red"] = 120
        dense.write_ply_points(os.path.join(cwd, args[args.index("--output_path") + 1]), V)
    if args[0] == "poisson_mesher":   # pretend mesh = marching cubes of the hull
        v, f = recon.mesh_from(ctx["vol"], ctx["org"], ctx["step"]); v = v * [1, 1, -1]; c0 = v.mean(0); v[:, :2] = c0[:2] + (v[:, :2] - c0[:2]) * 1.06   # fake Poisson bloat of 6%
        recon.write_ply(os.path.join(cwd, "dense/mesh.ply"), v.astype(np.float32), f, np.full((len(v), 3), 128, np.uint8))
    return ""
dense.sh = fake
# mesh.ply written by recon.write_ply has x,y,z,red,green,blue -> read_ply must cope
print(dense.run_dense(ctx["cams"], ctx, "/tmp/o3", print))
print([c[0] for c in cmds])
