"""Practice mode (dry run) must never touch the real PC. Every phrase file is routed the way route_check.py does it,
with traps on everything that acts: keys and clicks (hands._send), the pointer (SetCursorPos), brightness, sound,
radios and audio devices (sysctl), opening apps, files and web pages. A trapped call is blocked and reported with the
phrase that made it. (Found 2026-12-18: brightness changed in practice mode, so every test run dimmed his screen.)

Run: python tests\\dryrun_leaks.py            exit code 1 if anything leaked
"""
import contextlib, io, os, re, sys, traceback, argparse, glob
os.environ.setdefault("FREEFALL_PORT", "47839")
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")      # the pretend computer (platforms/fake.py) off Windows
os.environ.setdefault("GEMINI_API_KEY", "stub-not-a-real-key")       # so the picture paths are routed too (and must not call out)
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, hands, zoomer, sysctl, apps, webbrowser, subprocess

for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
leaks, now = [], {"phrase": ""}


def trap(name):
    def f(*a, **k):
        where = next((f"{os.path.basename(fr.filename)}:{fr.lineno}" for fr in reversed(traceback.extract_stack()[:-1]) if "dryrun_leaks" not in fr.filename), "?")
        leaks.append((now["phrase"], name, where)); raise RuntimeError(f"blocked in practice mode: {name}")
    return f


hands._send = trap("keys or clicks"); hands._set_cursor = trap("the pointer (set_cursor_pos)")       # every key, click and pointer move goes through these two
freefall.brightness = trap("brightness")
for n in ("set_radio", "set_default", "set_mic_mute", "set_volume", "set_mute"):
    if hasattr(sysctl, n): setattr(sysctl, n, trap(f"sysctl.{n}"))
apps.start = trap("open an app"); webbrowser.open = trap("open a web page"); os.startfile = trap("open a file")
import http.client
_request = http.client.HTTPConnection.request
def _net(self, *a, **k):
    if self.host in ("127.0.0.1", "localhost", "::1"):
        return _request(self, *a, **k)                                   # BREPcode and the lens on this PC: asking, not acting
    return trap(f"the network ({self.host})")()
http.client.HTTPConnection.request = _net                         # HTTPS too: a model, Gemini, a look-up
_popen = subprocess.Popen
def popen(cmd, *a, **k):
    s = " ".join(map(str, cmd)) if isinstance(cmd, (list, tuple)) else str(cmd)
    if re.search(r"powershell|/bin/mdfind |/bin/ps |Get-|query|reg(?:\.exe)? query|tasklist|where", s, re.I) and not re.search(r"Set-|Start-Process|Stop-|Remove-", s):
        return _popen(cmd, *a, **k)                                         # reading the PC is fine
    return trap(f"run {s[:40]}")()
subprocess.Popen = popen

st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=True, no_llm=True, model=None, model_given=False,
                                         brain_url=None, brain_model=None, brain_key_env=None, record=False), None, None)
st.confirm = lambda *a, **k: False
hands.DRY[0] = False             # the hands' own practice-mode net off: this check is there to see any path that would act without it
n = 0
for f in sorted(glob.glob(os.path.join(HERE, "*.txt"))):
    if re.search(r"page_sample|images_checks_notes|speech_model", f): continue
    for line in open(f, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=>" not in line: continue
        said = re.sub(r"^\[[^\]]*\]\s*", "", line.split(" => ")[0]).strip()
        now["phrase"] = f"{os.path.basename(f)}: {said}"; n += 1
        try:
            with contextlib.redirect_stdout(io.StringIO()): st.forced = None; st.handle(said)
        except Exception:
            pass
seen = {}
for phrase, what, where in leaks: seen.setdefault((what, where), phrase)
for (what, where), phrase in seen.items(): print(f"LEAK  {what:20} at {where:28} from {phrase[:80]}")
print(f"{n} phrases in practice mode, {len(seen)} kinds of leak")
os._exit(1 if seen else 0)
