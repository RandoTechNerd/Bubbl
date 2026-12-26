"""A beta lives beside the Bubbl a person already has (mag/stage.py): its own settings folder, lens port, registry settings and lock,
and it waits while the other Bubbl is running. The installer never touches the other one. Run: python tests/beta_check.py"""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); REPO = os.path.dirname(ROOT); sys.path[:0] = [ROOT, REPO]
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if not ok else "")); ok or bad.append(name)

home = tempfile.mkdtemp(prefix="bubbl_beta_"); os.makedirs(os.path.join(home, "Bubbl")); os.makedirs(os.path.join(home, "FreeFall"))
theirs = os.path.join(home, "Bubbl", "settings.json"); open(theirs, "w", encoding="utf-8").write('{"name": "theirs"}')
ASK = r"""
import sys, os; sys.path[:0] = [%r, %r]; sys.frozen = True
from mag import stage; stage.BUBBL_STAGE = %r; stage.live_beside()
from platforms import P
import appdir, settingsfile, zoomer
from mag import base
settingsfile.update(os.path.join(appdir.DIR, "settings.json"), {"name": "mine"})
print("|".join([P.data_root(), str(zoomer.PORT), str(base.REMOTE_PORT), base.SETTINGS_SCOPE[1], os.environ.get("FREEFALL_INSTANCE", "")]))
"""
def places(stage, **more):
    env = {k: v for k, v in os.environ.items() if k not in ("FREEFALL_PORT", "FREEFALL_INSTANCE", "BUBBL_DATA", "FREEFALL_LOG")}; env.update(APPDATA=home, PYTHONIOENCODING="utf-8", **more)
    r = subprocess.run([sys.executable, "-c", ASK % (ROOT, REPO, stage)], capture_output=True, text=True, encoding="utf-8", env=env)
    return r.stdout.strip().split("|") if r.returncode == 0 else [r.stderr[-300:]] * 5

if sys.platform == "win32":
    from mag import stage
    got = places(" beta")
    check("the beta keeps its settings in a folder of its own", got[0] == os.path.join(home, "Bubbl beta") and os.path.isfile(os.path.join(got[0], "Bubbl", "settings.json")), got)
    check("their settings are as they were", open(theirs, encoding="utf-8").read() == '{"name": "theirs"}' and os.listdir(os.path.join(home, "Bubbl")) == ["settings.json"], os.listdir(os.path.join(home, "Bubbl")))
    check("nothing of theirs is copied into it", not [f for f in os.listdir(os.path.join(got[0], "Bubbl")) if not f.startswith("settings.json")] if os.path.isdir(got[0]) else False)
    check("its own port, the same for the lens, and its own registry settings", got[1] == got[2] == stage.BETA_PORT != "47800" and got[3].endswith("_beta"), got)
    check("a test that chose its own port keeps it", places(" beta", FREEFALL_PORT="47966")[1] == "47966")
    full = places(""); check("a full release is where it always was", full[0] == home and full[1] == "47800" and full[3] == "OK_Zoomer_Supreme_V3" and full[4] == "", full)

    from platforms import P
    stage.MAIN_LOCK = "Bubbl.beta_check.%d" % os.getpid(); os.environ["FREEFALL_INSTANCE"] = stage.BETA_INSTANCE; asked = []
    check("no other Bubbl: it starts without asking", stage.wait_for_turn(lambda: asked.append(1)) and not asked)
    lock = P.claim_single(stage.MAIN_LOCK)
    check("another Bubbl is running: it asks, and Cancel means it doesn't start", stage.wait_for_turn(lambda: bool(asked.append(1))) is False and len(asked) == 1, asked)
    def quit_it():
        asked.append(1); P.release_single(lock); return True
    check("once that one is quit, Retry starts it", stage.wait_for_turn(quit_it) is True and len(asked) == 2, asked)
    os.environ["FREEFALL_INSTANCE"] = ""; lock = P.claim_single(stage.MAIN_LOCK)
    check("a full release never asks", stage.wait_for_turn(lambda: asked.append(1)) and len(asked) == 2, asked)

nsi = open(os.path.join(ROOT, "installer.nsi"), encoding="utf-8").read()
def as_built(beta):
    out, keep = [], [True]
    for line in nsi.splitlines():
        s = line.strip()
        if s.startswith("!ifdef BETA"): keep.append(beta)
        elif s.startswith("!ifndef BETA"): keep.append(not beta)
        elif s == "!else": keep[-1] = not keep[-1]
        elif s == "!endif": keep.pop()
        elif all(keep) and not s.startswith(";"): out.append(line.split("   ;")[0])
    return "\n".join(out).replace("${APP}", "Bubbl beta" if beta else "Bubbl")
b, f = as_built(True), as_built(False)
check("the beta's installer closes only the beta", set(re.findall(r'taskkill /F /IM "?([^"\']+?)"?\'', b)) == {"Bubbl beta.exe"}, re.findall(r"taskkill.*", b))
check("and never names FreeFall or Bubbl's own folder, shortcut or uninstall entry", "FreeFall" not in b and not re.search(r"(?:\\|\")Bubbl(?:\\|\"|\.exe|\.lnk|-Setup)", b), re.findall(r".*(?:FreeFall|\\Bubbl(?:\\|\"|\.)).*", b))
check("the full installer still replaces the old copy", "FreeFall.exe" in f and '"$LOCALAPPDATA\\Programs\\Bubbl"' in f and "Bubbl-Setup.exe" in f)
print("FAILED: " + "; ".join(bad) if bad else "ALL PASS"); sys.exit(1 if bad else 0)
