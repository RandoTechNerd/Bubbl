"""Putting a finished file in place while something else has the old one open (appdir.swap_in): Windows refuses for as long
as it is open, so it is tried again; a file held for good is an error, and the old file is still whole."""
import os, sys, tempfile, threading, time
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
os.environ["APPDATA"] = A = tempfile.mkdtemp(prefix="bubbl_swap_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import appdir

bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)
def put(path, text):
    with open(path, "w", encoding="utf-8") as f: f.write(text)
def read(path):
    with open(path, encoding="utf-8") as f: return f.read()

dst = os.path.join(A, "a.json"); tmp = dst + ".tmp"
put(tmp, "1"); appdir.swap_in(tmp, dst); check("a new file", read(dst) == "1" and not os.path.exists(tmp))
real, refused = os.replace, [0]
def busy(times):
    def f(a, b):
        if refused[0] < times: refused[0] += 1; raise PermissionError(5, "Access is denied")
        return real(a, b)
    return f
put(tmp, "2"); os.replace = busy(3); appdir.swap_in(tmp, dst); check("refused three times, then in", read(dst) == "2" and refused[0] == 3)
put(tmp, "3"); refused[0] = 0; os.replace = busy(99); t = time.time()
try: appdir.swap_in(tmp, dst); ok = False
except PermissionError: ok = True
os.replace = real; check("never let in: it says so within two seconds, and the old file is whole", ok and read(dst) == "2" and time.time() - t < 2)
held = open(dst, encoding="utf-8"); threading.Timer(0.3, held.close).start()                 # on Windows this really refuses
appdir.swap_in(tmp, dst); check("someone reading it for a moment", read(dst) == "3")
print("ALL PASS" if not bad else "FAILED: " + "; ".join(bad)); sys.exit(1 if bad else 0)
