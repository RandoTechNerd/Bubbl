"""Where each request in a phrase file goes: done on the PC (and by which rule) or handed to a model. Nothing is carried out,
no window is opened or brought forward, and the bubble is left alone: safe to run while someone is using the PC.
Run: route_check.py [phrases file]

A line may start with the window in front, in brackets, and end with what must happen, after "=>":
    [PowerPoint Slide Show - deck.pptx] zoom a little more => presentation: add
    [BREPcode | CAD] make the tip look more like a cone => !turning cone
"=>" is a piece of the output that must be there; "!" in front means it must not. With any of those the run ends
with a PASS/FAIL count and exit code 1 if one failed. A bracketed window is the only window open for that line."""
import argparse, contextlib, io, os, re, sys, time, types
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")      # the pretend computer (platforms/fake.py) off Windows
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, hands, screen, zoomer, everyday, subprocess, webbrowser
done = []
for name in ("press", "type_text", "click", "right_click", "double_click", "scroll", "glide_to", "paste_text", "paste_image", "move_like_a_hand"):
    if hasattr(hands, name): setattr(hands, name, lambda *a, _n=name, **k: done.append(f"{_n} {' '.join(str(x) for x in a)[:30]}"))
for name in dir(zoomer):
    if not name.startswith("_") and callable(getattr(zoomer, name)): setattr(zoomer, name, lambda *a, **k: {"ok": True})
screen.activate = lambda *a, **k: True
freefall.window_words = lambda hwnd: []        # routing only: no screen reading (the stubbed subprocess above breaks the OCR's async machinery)
os.startfile = lambda p, *a: done.append(f"open {p}"); webbrowser.open = lambda u, *a, **k: done.append(f"browser {u}")
class _NotRun:
    """What a program that is not run looks like: nothing out, done at once (subprocess.run uses it as a context manager)."""
    pid, returncode, args, stdout, stderr = 0, 0, [], None, None
    def __init__(self, cmd): self.args = cmd
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def poll(self): return 0
    def wait(self, *a, **k): return 0
    def communicate(self, *a, **k): return ("", "")
    def kill(self): pass
    terminate = kill
subprocess.Popen = lambda cmd, *a, **k: (done.append(f"run {str(cmd)[:40]}"), _NotRun(cmd))[1]
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
asked = []; st.confirm = lambda what: (asked.append(what), False)[1]
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "tests", "navigation_phrases.txt")
tally = {}; slow = []; failed = []; checked = 0
real = (screen.foreground_window, screen.window_title, screen.list_windows)
for line in open(path, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#"): continue
    expect = None
    if " => " in line:
        line, expect = [x.strip() for x in line.split(" => ", 1)]
    screen.foreground_window, screen.window_title, screen.list_windows = real
    front = re.match(r"^\[([^\]]+)\]\s*(.+)$", line)
    if front:                    # pretend this window is in front, and the only one open
        title, line = front.group(1), front.group(2)
        screen.foreground_window = lambda *a, **k: 4242
        screen.window_title = lambda h, _t=title: _t if h == 4242 else ""
        screen.list_windows = lambda *a, _t=title, **k: [(4242, _t)]
    buf = io.StringIO(); done.clear(); asked.clear(); t0 = time.perf_counter()
    try:
        with contextlib.redirect_stdout(buf): st.forced = None; st.handle(line)
        out = " | ".join(l.strip() for l in buf.getvalue().splitlines() if l.strip())
    except Exception as e:
        out = f"CRASH {type(e).__name__}: {e}"
    ms = (time.perf_counter() - t0) * 1000
    kind = "CRASH" if out.startswith("CRASH") else "ASKS" if asked else "AI" if ("couldn't match" in out or "no model to ask" in out or "needs an AI" in out) else "LOCAL"
    tally[kind] = tally.get(kind, 0) + 1
    if expect:
        checked += 1
        seen = (out + " | " + " | ".join(done) + " | " + " | ".join(asked)).lower()
        ok = all((w[1:].lower() not in seen) if w.startswith("!") else (w.lower() in seen) for w in [x.strip() for x in expect.split(" && ")])
        if not ok: failed.append((line, expect, out))
        kind = ("PASS " if ok else "FAIL ")
    print(f"{kind:5} {ms:5.0f} ms  {line[:44]:<44} {out[:120]}" + (f"   {done[:3]}" if done and expect else ""))
print(tally)
if checked:
    print(f"\n{checked - len(failed)} of {checked} passed")
    for line, expect, out in failed:
        print(f"  FAIL  {line}\n        wanted: {expect}\n        got:    {out[:240]}")
    sys.exit(1 if failed else 0)
