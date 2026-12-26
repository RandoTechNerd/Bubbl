"""Live, on a Mac: a Finder window's folder, files and selection (platforms/mac/finder.py), and the menu bar (ax.py).
Opens one Finder window on a folder of its own and closes it. Needs Accessibility. Nothing is typed or clicked."""
import os, shutil, subprocess, sys, tempfile, time
os.environ["BUBBL_PLATFORM"] = "mac"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fileops
from platforms.mac import ax, finder, windows as w

bad = 0
def check(what, ok, got=""):
    global bad
    bad += not ok; print(("ok   " if ok else "FAIL ") + what + ("" if ok else f"  {got!r}"))

name = f"Bubbl finder check {os.getpid()}"; here = os.path.join(os.path.realpath(tempfile.mkdtemp()), name); os.makedirs(here)
for n in ["alpha one.txt", "beta two.txt"] + [f"filler {i:03}.txt" for i in range(400)]: open(os.path.join(here, n), "w").close()
h = 0
try:
    subprocess.run(["/usr/bin/open", here])
    for _ in range(40):
        time.sleep(0.2); h = next((x for x in w.top() if finder.is_finder(x) and w.title(x) == name), 0)
        if h: break
    time.sleep(1.0); check("the window is there", bool(h))
    t = time.time(); got = finder.folder_of(h); took = time.time() - t
    check("which folder it shows", os.path.realpath(got or "/") == here, got); check("quickly, in a folder of 400", took < 1.0, took)
    v = finder.View(h); it = fileops.find(v, "beta two"); check("a file by its name", bool(it) and it.Name == "beta two.txt")
    check("selecting it", fileops.select(v, it)); time.sleep(0.4)
    check("reading the selection", [i.Name for i in fileops.selected(v)] == ["beta two.txt"], [i.Name for i in fileops.selected(v)])
    check("this file", getattr(fileops.find(v, "this"), "Name", "") == "beta two.txt")
    names = [e["name"] for e in ax.controls(h, False, set(), 0)]; check("files can be clicked by name", "alpha one.txt" in names, names[:20])
    w.activate(h); time.sleep(0.6)
    if w.foreground() == h: check("the menu bar", {"File", "Edit", "View"} <= {e["name"] for e in ax._menus(h)[1]}, ax._menus(h)[1])
    else: print("skip the menu bar: another window stayed in front")
    t = time.time(); w.top(minimised=True); check("listing every window, minimised too, is quick", time.time() - t < 3.0, time.time() - t)
finally:
    if h: w._set(w.ax_window(h), "AXMinimized", False); w.close(h)
    shutil.rmtree(os.path.dirname(here), ignore_errors=True)
print("all passed" if not bad else f"{bad} failed"); sys.exit(bool(bad))
