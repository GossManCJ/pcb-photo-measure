"""Smoke test of the BUILT Scan3D.exe: starts, reports the right build, serves pages, and a second copy replaces the first. Usage: exe_smoke.py path/to/Scan3D.exe EXPECTED_SHA"""
import sys, os, time, json, ssl, subprocess, urllib.request
exe, sha = sys.argv[1], sys.argv[2]
env = dict(os.environ, SCAN3D_NO_BROWSER="1", SCAN3D_NO_INSTALL="1", NO_PROXY="127.0.0.1,localhost")
get = lambda u, **k: urllib.request.urlopen(u, timeout=5, **k).read()
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def wait(pred, secs, what):
    t = time.time()
    while time.time() - t < secs:
        try:
            r = pred()
            if r: return r
        except Exception: pass
        time.sleep(1)
    raise SystemExit("FAIL: " + what)
def ver(): return json.loads(get("http://127.0.0.1:8766/version"))
LA, LB = open("exe_a.log", "w"), open("exe_b.log", "w")
import traceback
def dump():
    for n in ("exe_a.log", "exe_b.log"):
        try: print("=====", n); print(open(n, errors="replace").read()[-3000:])
        except Exception: pass
def main():
    global a, b
    a = subprocess.Popen([exe], env=env, stdout=LA, stderr=subprocess.STDOUT)
    v1 = wait(ver, 90, "exe did not start"); print("first:", v1)
    assert v1["sha"] == sha, ("wrong build", v1["sha"], sha)
    page = get("http://127.0.0.1:8766/"); assert b"Scan3D" in page and b"Drop the scan" in page
    r = urllib.request.urlopen("http://127.0.0.1:8766/", timeout=5); assert "no-store" in r.headers["Cache-Control"]
    assert b"Live 3D scan" in get("https://127.0.0.1:8767/live", context=ctx), "live page missing"
    assert json.loads(get("http://127.0.0.1:8766/live/ping?s=nope"))["known"] is False
    assert "available" in json.loads(get("http://127.0.0.1:8766/update/check"))
    s = json.loads(get("https://127.0.0.1:8767/live/new", context=ctx))["id"]
    assert json.loads(get("https://127.0.0.1:8767/live/ping?s=" + s, context=ctx))["known"] is True
    b = subprocess.Popen([exe], env=env, stdout=LB, stderr=subprocess.STDOUT)
    wait(lambda: a.poll() is not None, 60, "second copy did not replace the first")
    v2 = wait(lambda: (lambda x: x if x["boot"] != v1["boot"] else None)(ver()), 40, "second copy not serving"); print("second:", v2)
    assert json.loads(get("https://127.0.0.1:8767/live/ping?s=" + s, context=ctx))["known"] is False, "old phone session should be invalid after restart"
    b.kill(); print("EXE SMOKE OK")
try: main()
except BaseException:
    tb = traceback.format_exc(); print(tb); dump()
    logs = "".join("[%s] %s" % (n, open(n, errors="replace").read()[-1500:]) for n in ("exe_a.log", "exe_b.log") if os.path.exists(n))
    print("::error title=exe smoke failed::" + (tb[-900:] + " || " + logs).replace("%", "%25").replace("\r", "").replace("\n", "%0A")[:3000]); sys.exit(1)
finally:
    for p in (globals().get("a"), globals().get("b")):
        try: p.kill()
        except Exception: pass
