"""Live: sums of the numbers on screen, the second paragraph magnified, and an arrow at Save As, in Bubbl's own Edit Pad and
Test Pad (never the person's own windows). Nothing is typed or clicked: the caret is put on a line through accessibility, and
the lens and marks go to a test port no lens listens on. Run by hand:  python tests\\numbers_live.py"""
import argparse, contextlib, io, os, subprocess, sys, tempfile, time
os.environ["FREEFALL_PORT"] = "47839"
TMP = tempfile.mkdtemp(prefix="bubbl-numbers-live-"); os.makedirs(os.path.join(TMP, "Bubbl")); os.environ["APPDATA"] = TMP
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, screen, edits

TEXT = "Groceries\n12  4.50  3\n7   1.25  9\n\nThe second paragraph: rent 900 and power $120.50, paid on 12/20/2026.\n\nThe third paragraph has no sums."
tf = os.path.join(TMP, "pad.txt"); open(tf, "w", encoding="utf-8").write(TEXT)
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

procs = []
def open_window(args, title, env=None):
    procs.append(subprocess.Popen([sys.executable] + args, env={**os.environ, **(env or {})}))
    for _ in range(60):
        time.sleep(0.2); h = screen.find_window(title)
        if h: return h
    return None

st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                         brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.say = lambda *a, **k: None
def run(line):
    b = io.StringIO()
    with contextlib.redirect_stdout(b): st.forced = None; st.handle(line)
    return b.getvalue()
try:
    pad = open_window([os.path.join(HERE, "edit_pad.py"), os.path.join(TMP, "state.json")], "Bubbl Edit Pad", {"BUBBL_EDIT_PAD_TEXT": tf})
    check("the Edit Pad opened", bool(pad))
    screen.activate(pad); time.sleep(0.6)
    box = edits.Box.focused()
    check("its text is readable", box is not None and "Groceries" in (box.text() or ""))
    at = TEXT.index("1.25"); box.select(at, at); time.sleep(0.2)
    out = run("add up the numbers in this line")
    check("this line: 7 + 1.25 + 9 = 17.25", "= 17.25" in out, out.strip()[-160:])
    box.select(0, 0); time.sleep(0.2)
    out = run("average the numbers")
    check("average of all, the date left out", "Average of 8 numbers" in out and "12/20/2026 (date)" in out, out.strip()[-220:])
    at = TEXT.index("4.50") + 1; box.select(at, at); time.sleep(0.2)
    out = run("add the numbers in this column and divide by the number of items")
    check("this column: 4.5 + 1.25 = 5.75, ÷ 2 = 2.875", "= 5.75; ÷ 2 (the number of items) = 2.875" in out, out.strip()[-200:])
    out = run("magnify the second paragraph")
    check("the second paragraph found and magnified", "(magnify: 'second paragraph' at (" in out, out.strip()[-160:])
    test_pad = open_window([os.path.join(HERE, "test_pad.py")], "Bubbl Test Pad")
    screen.activate(test_pad); time.sleep(0.6)
    out = run("put an arrow pointing at Save As")
    check("an arrow at Save As", "(marks: arrow" in out and "Save As)" in out, out.strip()[-160:])
finally:
    for p in procs:
        p.kill()
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
