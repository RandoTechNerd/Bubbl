"""Saves that land at the same moment, from several threads and from two programs, lose nothing: every change is kept, the keys
stay, and a reader never sees a half-written file. Made-up settings in a throwaway folder. Run: python tests/settings_save_check.py"""
import json, os, subprocess, sys, tempfile, threading, time
home = tempfile.mkdtemp(prefix="bubbl_saves_"); os.environ["APPDATA"] = home; os.environ["BUBBL_DATA"] = home; os.environ["BUBBL_PLATFORM"] = "fake"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.dirname(ROOT), ROOT]
import settingsfile
if len(sys.argv) > 2:                                              # the second program
    for i in range(int(sys.argv[3])): settingsfile.update(sys.argv[1], {f"{sys.argv[2]}{i}": i})
    sys.exit(0)
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if not ok else "")); ok or bad.append(name)
import freefall
P = freefall.SETTINGS_FILE; KEPT = {"claude_key": "made-up", "model": "claude-opus-5-6"}
check("the test has a settings file of its own", os.path.realpath(P).startswith(os.path.realpath(home)), P)
if bad: sys.exit(1)
def start_over():
    os.makedirs(os.path.dirname(P), exist_ok=True)
    for n in os.listdir(os.path.dirname(P)):
        if n.startswith("settings.json"): os.remove(os.path.join(os.path.dirname(P), n))
    freefall.save_settings(KEPT)
def kept(): return all(freefall.load_settings().get(k) == v for k, v in KEPT.items())

lost = 0
for _ in range(40):
    start_over(); ts = [threading.Thread(target=lambda k=k: [freefall.save_settings({f"{k}{i}": i}) for i in range(3)]) for k in "abc"]
    [t.start() for t in ts]; [t.join() for t in ts]
    lost += not kept() or len(freefall.load_settings()) != len(KEPT) + 9
check("three threads saving at once, 40 times over: nothing is lost", not lost, f"lost {lost} times")

start_over(); wrong = []; done = threading.Event()
def look():
    while not done.is_set():
        if freefall.load_settings().get("claude_key") != "made-up": wrong.append(1)
        time.sleep(0.001)
t = threading.Thread(target=look); t.start()
ps = [subprocess.Popen([sys.executable, os.path.abspath(__file__), P, name, "60"]) for name in ("bubble", "voice")]
codes = [p.wait(60) for p in ps]; done.set(); t.join(); cfg = freefall.load_settings()
check("two programs saving at once: every change is kept", codes == [0, 0] and kept() and len(cfg) == len(KEPT) + 120, (codes, len(cfg)))
check("a reader never finds it empty or half written", not wrong, len(wrong))

from mag import base
start_over(); base.ff_dir = lambda: os.path.dirname(P); base.ff_save({"bubble": "dark"})
check("the bubble's own program saves the same way", kept() and freefall.load_settings()["bubble"] == "dark" and base.ff_load() == freefall.load_settings())
if os.name != "nt":
    os.chmod(P, 0o600); freefall.save_settings({"x": 1}); check("who may read the file stays as it was", os.stat(P).st_mode & 0o777 == 0o600)
open(P, "w").write('{"claude_key": "made-up", '); freefall.save_settings({"y": 1})
check("a damaged file is kept beside the new one", freefall.load_settings() == {"y": 1} and "made-up" in open(P + ".damaged").read())
check("nothing half done is left behind", not [n for n in os.listdir(os.path.dirname(P)) if n.endswith(".tmp")])
real, os.replace = os.replace, lambda *a: (_ for _ in ()).throw(PermissionError("in use")); start_over(); freefall.save_settings({"z": 1}); os.replace = real
check("a file another program keeps open is still saved", kept() and freefall.load_settings()["z"] == 1 and not [n for n in os.listdir(os.path.dirname(P)) if n.endswith(".tmp")])
print("FAILED: " + "; ".join(bad) if bad else "ALL PASS"); sys.exit(1 if bad else 0)
