"""A test copy keeps its settings inside its own folder (BUBBL_DATA). "Improve yourself" must not take them for source: not back
them up, not show them to a coding tool, and not copy the folder into itself. Run: python tests/testcopy_check.py"""
import os, sys, tempfile
home = os.path.realpath(tempfile.mkdtemp(prefix="bubbl_testcopy_")); repo = os.path.join(home, "Bubbl-test"); data = os.path.join(repo, "data")
def put(rel, text="x"):
    p = os.path.join(repo, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(text)
for rel in ("magnifier.py", "freefall/freefall.py", "freefall/data/kept.json", "data/Bubbl/settings.json", "data/Bubbl/clips/1.txt", "settings-as-they-were/settings.json"): put(rel)
os.environ["BUBBL_DATA"] = os.environ["APPDATA"] = data
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import selfedit
selfedit.REPO = repo; bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if not ok else "")); ok or bad.append(name)
want = ["freefall/data/kept.json", "freefall/freefall.py", "magnifier.py"]
check("the settings are not source", sorted(selfedit._files()) == want, sorted(selfedit._files()))
back = selfedit.files_in(selfedit.snapshot()); check("nor in a backup of the source", sorted(back) == want, sorted(back))
folder = selfedit.open_workshop()[0]
got = sorted(os.path.relpath(os.path.join(d, f), folder).replace("\\", "/") for d, _, fs in os.walk(folder) for f in fs)
check("nor in the copy a coding tool works in, and the copy ends", not [g for g in got if g.startswith(("data/", "settings"))] and set(want) <= set(got), got)
check("everything it writes is in the test copy", os.path.realpath(folder).startswith(data), folder)
selfedit.close_workshop()
print("FAILED: " + "; ".join(bad) if bad else "ALL PASS"); sys.exit(1 if bad else 0)
