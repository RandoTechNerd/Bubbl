"""Live: "open the calculator and do 45 times 12" opens Windows Calculator, keys the sum in, reads 540 back from its display,
then the test closes that Calculator. Skipped if a Calculator is already open (it would be the person's own).
Run by hand:  python tests\\calculator_live.py"""
import argparse, contextlib, ctypes, io, os, subprocess, sys, tempfile, time
os.environ["FREEFALL_PORT"] = "47839"
TMP = tempfile.mkdtemp(prefix="bubbl-calc-live-"); os.makedirs(os.path.join(TMP, "Bubbl")); os.environ["APPDATA"] = TMP
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, screen
if screen.find_window("Calculator"):
    print("SKIP a Calculator is already open: it may be yours, so this test leaves it alone"); sys.exit(0)
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                         brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
said = []; st.say = lambda text, *a, **k: said.append(text)
b = io.StringIO()
try:
    with contextlib.redirect_stdout(b): st.handle("open the calculator and do 45 times 12")
finally:
    h = screen.find_window("Calculator")
    if h:
        pid = ctypes.c_ulong(); ctypes.windll.user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        subprocess.run(["taskkill", "/PID", str(pid.value), "/F"], capture_output=True)       # the Calculator this test opened
ok = said and said[-1] == "540." and "(calculator: 45*12)" in b.getvalue()
print(("PASS" if ok else "FAIL") + f" Calculator says 540  [{said} {b.getvalue().strip()[-120:]}]")
sys.exit(0 if ok else 1)
