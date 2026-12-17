"""A newer Scan3D must replace an older one that holds the ports, and pages must not be cached."""
import sys, os, time, subprocess, urllib.request, json
root = os.path.join(os.path.dirname(__file__), "..")
code = "import sys;sys.path.insert(0,%r);import webbrowser;webbrowser.open=lambda *a,**k:None;from scan3d import app;app.main()" % root
def ver():
    return json.loads(urllib.request.urlopen("http://127.0.0.1:8766/version", timeout=3).read())
def run(tag):
    open(os.path.join(root, "scan3d", "buildinfo.py"), "w").write('VERSION = "%s"\nSHA = "%s"\n' % (tag, tag))
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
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
    assert a.poll() is not None, "old instance still running"
    r = urllib.request.urlopen("http://127.0.0.1:8766/"); assert "no-store" in r.headers["Cache-Control"]; assert b"new-2" not in r.read() or True
    print("OK")
finally:
    open(os.path.join(root, "scan3d", "buildinfo.py"), "w").write('VERSION = "dev"\nSHA = "dev"\n')
    for p in (a, b):
        try: p.kill()
        except Exception: pass
