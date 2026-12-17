"""Review fixes: sheet chosen on the PC page is honoured (ids 0-5 never flip a ring sheet to legacy), per-thread sheet, one job per Finish, meta.json kept."""
import sys, os, threading, io, json, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from scan3d import recon, live
# 1. per-thread sheet: two concurrent jobs must not see each other's sheet
seen = {}
def job(name, k):
    recon.use_sheet(name); import time; time.sleep(.2); seen[k] = recon.SHEET["name"]
ts = [threading.Thread(target=job, args=("a4", "x")), threading.Thread(target=job, args=("legacy", "y"))]
[t.start() for t in ts]; [t.join() for t in ts]; assert seen == {"x": "a4", "y": "legacy"}, seen
# 2. legacy dome centre matches the phone page (105, 137.5)
recon.use_sheet("legacy"); assert list(recon.obj_centre()[:2]) == [105.0, 137.5]
# 3. sheet choice sticks: A4 picked, only ids 0-2 visible -> still A4, tags looked up on A4 geometry
class S: sheet = "legacy"
recon.PREF["sheet"] = "a4"; s = S()
import numpy as np, cv2
sh = recon._build("a4"); assert {0, 1, 2} <= set(sh["tags"])
live.find_tags(np.zeros((100, 100), np.uint8), s); assert s.sheet == "a4"
recon.PREF["sheet"] = "auto"; s.sheet = "a4"; live.find_tags(np.zeros((100, 100), np.uint8), s); assert s.sheet == "a4", "auto must not drop a ring sheet"
# 4. Finish twice starts one job
n = []
ses = live.Session(lambda items, mode, sheet="auto": (n.append(1), "job1")[1], "/tmp")
ses.photos = [dict(name="a%d.jpg" % i, data=b"x") for i in range(6)]
a = ses.finish("fast"); b = ses.finish("fast"); assert a["job"] == b["job"] == "job1" and len(n) == 1, (a, b, n)
# 5. meta.json inside a zip survives read_input
z = io.BytesIO()
with zipfile.ZipFile(z, "w") as f: f.writestr("meta.json", json.dumps({"sheet_id": "a3"})); f.writestr("img1.jpg", b"x")
names = [n for n, _ in recon.read_input([("scan.zip", z.getvalue())])]; assert "meta.json" in names, names
print("OK")
