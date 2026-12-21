"""Live, on a Mac: a real 4-second screen recording with macOS's recorder, Bubbl taking pictures of the screen while it
runs, stopped by a second process (as a dev-mode reload would), then checked and deleted. Needs Screen Recording for the
app that runs it. Its own settings folder: the person's Bubbl and recordings are not touched.
Run: .venv/bin/python tests/mac_screenrec_live.py"""
import os, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
work = tempfile.mkdtemp(prefix="bubbl_screenrec_live_")
env = dict(os.environ, APPDATA=os.path.join(work, "appdata"), BUBBL_REC_DIR=os.path.join(work, "Movies"))
STEP = r'''
import os, sys, time
sys.path.insert(0, os.getcwd())
from platforms import P
P.home_folder = lambda kind: os.environ["BUBBL_REC_DIR"]
import screenrec
what = sys.argv[1]
if what == "start":
    print("start", screenrec.start()[0]); print("again", screenrec.start()[0])
    from PIL import ImageStat
    for i in range(3):
        img = P.screen_grab(); print("grab", img.size[0], round(ImageStat.Stat(img.convert("L")).stddev[0], 1)); time.sleep(1)
    sys.stdout.flush(); os._exit(0)
else:
    ok, words, path = screenrec.stop(); print("stop", ok, path)
'''
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)
run = lambda what: subprocess.run([sys.executable, "-c", STEP, what], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
a = run("start")
lines = dict((l.split(" ", 1) + [""])[:2] for l in a.stdout.splitlines() if " " in l)
check("it starts", "start started" in a.stdout, a.stdout + a.stderr)
check("a second one is refused", "again already" in a.stdout)
grabs = [l for l in a.stdout.splitlines() if l.startswith("grab")]
check("Bubbl still sees the screen while it records", len(grabs) == 3 and all(float(g.split()[2]) > 1 for g in grabs), grabs)
b = run("stop")
path = b.stdout.split(" ", 2)[2].strip() if b.stdout.startswith("stop True") else ""
check("another process stops it and the movie is saved", bool(path) and os.path.getsize(path) > 0, b.stdout + b.stderr)
if path:
    import AVFoundation as AV, Foundation
    asset = AV.AVURLAsset.URLAssetWithURL_options_(Foundation.NSURL.fileURLWithPath_(path), None)
    d = asset.duration(); kinds = [t.mediaType() for t in asset.tracks()]
    check("the movie has picture only (no camera, no sound) and the right length", kinds == ["vide"] and d.value / d.timescale > 3, f"{kinds} {d.value / d.timescale:.1f}s")
left = subprocess.run(["pgrep", "-f", work], capture_output=True, text=True).stdout.strip()
check("no recorder left running", not left, left)
subprocess.run(["rm", "-rf", work])                     # a recording of the screen: never left lying about
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}")
sys.exit(1 if bad else 0)
