"""How Bubbl deals with each of the 150 everyday requests in everyday_phrases.txt, with nothing really carried out.
Every way it could touch the PC is replaced by a note of what it would have done. Run: python tests/everyday_check.py"""
import sys, os, io, time, subprocess, tempfile, contextlib, argparse, builtins, webbrowser
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT); sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("FREEFALL_PORT", "47837")      # never the person's own Bubbl, even if something below is missed
import freefall, screen, zoomer, hands, apps, brepcode
for _name in dir(zoomer):                            # and nothing is shown at all: what it would show is not what this checks
    if not _name.startswith("_") and callable(getattr(zoomer, _name)) and _name not in ("readalong",): setattr(zoomer, _name, lambda *a, **k: {"ok": True})
zoomer._send = lambda *a, **k: {"ok": True}
done = []; note = lambda t: (done.append(t), None)[1]
hands.press = lambda k, *a, **kw: note(f"key {k}"); hands.click = lambda *a, **kw: note("click"); hands.type_text = lambda t, *a, **kw: note(f"type {t[:24]!r}")
hands.glide_to = lambda *a, **kw: None; hands.double_click = lambda *a, **kw: note("double-click"); hands.right_click = lambda *a, **kw: note("right-click"); hands.drag = lambda *a, **kw: note("drag"); hands.scroll = lambda n: note(f"scroll {n}")
webbrowser.open = lambda u, *a, **k: note(f"browser {u[:50]}"); builtins.input = lambda *a, **k: "n"; os.startfile = lambda p, *a: note(f"open {str(p)[-40:]}")
apps.start = lambda *a, **k: (note(f"start {a}"), True)[1]; brepcode.start = lambda *a, **k: False; freefall.save_settings = lambda d: note(f"setting {list(d)[:2]}")
screen.window_action = lambda h, what: note(f"window {what}"); _popen = subprocess.Popen
def no_run(cmd, *a, **k):
    if isinstance(cmd, (list, tuple)) and cmd and "test_pad" in " ".join(map(str, cmd)): return _popen(cmd, *a, **k)
    note(f"run {str(cmd)[:50]}"); raise OSError("not run in this check")
subprocess.Popen = no_run; subprocess.run = lambda cmd, *a, **k: (note(f"run {str(cmd)[:50]}"), types.SimpleNamespace(returncode=0, stdout="", stderr=""))[1]
import types
pad = _popen([sys.executable, os.path.join(ROOT, "tests", "test_pad.py"), os.path.join(tempfile.mkdtemp(), "p.log")]); time.sleep(2.0)
st = freefall.Steerer(argparse.Namespace(window="Bubbl Test Pad", dry_run=True, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None, record=False), None, None)
asked = []; st.confirm = lambda what: (asked.append(what), False)[1]; st.open_url = lambda u: note(f"browser {u[:50]}")
rows = []; section = ""; out_path = os.path.join(tempfile.gettempdir(), "ff_everyday.txt"); f = open(out_path, "w", encoding="utf-8")
try:
    for line in open(os.path.join(ROOT, "tests", "everyday_phrases.txt"), encoding="utf-8"):
        line = line.strip()
        if not line: continue
        if line.startswith("#"):
            section = line[1:].strip(); continue
        buf = io.StringIO(); done.clear(); asked.clear(); t0 = time.perf_counter()
        try:
            with contextlib.redirect_stdout(buf): st.forced = None; st.handle(line)
            text = " | ".join(l.strip() for l in buf.getvalue().splitlines() if l.strip() and not l.strip().startswith(("[", ">")))
        except Exception as e:
            text = f"CRASH {type(e).__name__}: {str(e)[:70]}"
        ms = (time.perf_counter() - t0) * 1000
        kind = "CRASH" if "CRASH" in text else "ASKS" if asked else "AI" if "couldn't match" in text or "needs AI" in text else "PART" if "(left for a model" in text else "LOCAL"
        rows.append((section, line, kind, ms, text[:110], list(done)[:4])); f.write(f"{kind:5} {ms:6.0f} ms  {line[:70]:<70}  {text[:100]}  {done[:4] if done else ''}\n"); f.flush()
finally:
    pad.terminate(); zoomer.spot_clear(); zoomer.bubble("", "idle", ttl=3); f.close()
tally = {}
for r in rows: tally.setdefault("multi" if r[0].startswith("MULTI") else "single", {}).setdefault(r[2], 0); tally["multi" if r[0].startswith("MULTI") else "single"][r[2]] += 1
print("results in", out_path); print(tally)
os._exit(0)
