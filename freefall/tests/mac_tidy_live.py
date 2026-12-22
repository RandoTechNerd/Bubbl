"""Live, on a Mac, with a throwaway folder standing in for the desktop: the parts of tidy.py that tests/tidy_check.py can
only pretend. The system's own safe rename, and which windows
could be minimized (counted, none touched). None of the person's files are moved.
Run: .venv/bin/python tests/mac_tidy_live.py"""
import os, shutil, sys, tempfile
work = tempfile.mkdtemp(prefix="bubbl_tidy_live_"); os.environ["APPDATA"] = os.path.join(work, "appdata"); os.environ["FREEFALL_PORT"] = "47842"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
if sys.platform != "darwin": print("This one is for a Mac."); sys.exit(2)
from platforms import P
P.home_folder = lambda kind: os.path.join(work, kind.title())
import tidy
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)
desk = tidy.desktop(); os.makedirs(desk); a, b = os.path.join(desk, "a.txt"), os.path.join(desk, "b.txt")
open(a, "w").write("a"); open(b, "w").write("b")
from platforms.mac import desktop as md
check("macOS itself refuses to rename over a file", md._renamex(a, b) == 17 and open(b).read() == "b" and os.path.exists(a))
try: P.move_item(a, b); check("...and it arrives as FileExistsError", False)
except FileExistsError: check("...and it arrives as FileExistsError", True)
P.move_item(a, os.path.join(desk, "c.txt")); check("a free name works", open(os.path.join(desk, "c.txt")).read() == "a" and not os.path.exists(a))
wins = tidy._windows(); can = [h for h in wins if P.can_minimise(h)]
print(f"   {len(wins)} windows showing, {len(can)} can be minimized: " + ", ".join(sorted(P.window_app(h) for h in wins)))
check("every window has an app name", all(P.window_app(h) for h in wins))
shutil.rmtree(work, ignore_errors=True)
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}"); sys.exit(1 if bad else 0)
