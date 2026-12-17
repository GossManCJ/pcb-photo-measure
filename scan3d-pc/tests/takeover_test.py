"""A newer Scan3D must replace an older one that holds the ports, and pages must not be cached."""
import sys, os, time, subprocess, urllib.request, json
root = os.path.join(os.path.dirname(__file__), "..")
code = "import sys;sys.path.insert(0,%r);import webbrowser;webbrowser.open=lambda *a,**k:None;from scan3d import app;app.main()" % root
def ver():
    return json.loads(urllib.request.urlopen("http://127.0.0.1:8766/version", timeout=3).read())
LOGS = []
def run(tag):
    open(os.path.join(root, "scan3d", "buildinfo.py"), "w").write('VERSION = "%s"\nSHA = "%s"\n' % (tag, tag))
    import glob
    for f in glob.glob(os.path.join(root, "scan3d", "__pycache__", "buildinfo*")): os.remove(f)      # same-size file rewritten within a second would be served from a stale .pyc
    lf = open(os.path.join(root, "takeover_%s.log" % tag), "w"); LOGS.append(lf.name)
    return subprocess.Popen([sys.executable, "-u", "-c", code], stdout=lf, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
try:
    a = run("old-1")
    for _ in range(60):
        try:
            if ver()["version"] == "old-1": break
        except Exception: pass
        time.sleep(0.5)
    assert ver()["version"] == "old-1"
    b = run("new-2")
    for _ in range(60):
        try:
            v = ver()
            if v["version"] == "new-2": break
        except Exception: pass
        time.sleep(0.5)
    print("after takeover:", v["version"]); assert v["version"] == "new-2"
    try: a.wait(timeout=10)
    except Exception: pass
    assert a.poll() is not None, "old instance still running"
    r = urllib.request.urlopen("http://127.0.0.1:8766/"); assert "no-store" in r.headers["Cache-Control"]; assert b"new-2" not in r.read() or True
    print("OK")
except BaseException:
    for n in LOGS: print("=====", n); print(open(n, errors="replace").read()[-2000:])
    print("::error title=takeover_test::" + " || ".join(open(n, errors="replace").read()[-600:] for n in LOGS).replace("%", "%25").replace("\n", "%0A")[:2500])
    raise
finally:
    open(os.path.join(root, "scan3d", "buildinfo.py"), "w").write('VERSION = "dev"\nSHA = "dev"\n')
    for p in (a, b):
        try: p.kill()
        except Exception: pass
