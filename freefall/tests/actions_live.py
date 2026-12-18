"""Live: the numbered everyday actions (actions_checks.txt and the r5..r8 rounds) carried out for real, each in a window
this script opens itself, through its own lens on a test port, with BUBBL_TEST_SYSTEM_OFF=1 (sound, media and brightness
keys, the microphone, audio devices and radios are reported, never changed). route_check.py proves the route; this
proves the action happens on a real window without an error, in time.

    lines written for Notepad       -> the Bubbl Edit Pad
    lines written for Chrome        -> a Chrome window on a throwaway profile, showing a local page (closed at the end)
    lines written for File Explorer -> left to route_check.py (an Explorer window a test opens cannot be closed cleanly)

Run: python tests\\actions_live.py OUTDIR

Left out on purpose: the Windows key and its shortcuts, Alt+Tab, Task Manager, lock, sleep, restart, shut down, the
Recycle Bin, Wi-Fi and Bluetooth, Windows Settings, other apps, the clipboard (it is the person's), anything that
deletes, and mail, calls and the calendar (they need the person's own accounts).
"""
import ctypes, json, os, re, shutil, subprocess, sys, tempfile, time, winreg
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="bubbl_actions_")
os.makedirs(OUT, exist_ok=True)
os.environ["FREEFALL_PORT"] = "47918"; os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.makedirs(os.path.join(os.environ["APPDATA"], "Bubbl"), exist_ok=True)
os.environ["BUBBL_TEST_SYSTEM_OFF"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)); FF = os.path.dirname(HERE); ROOT = os.path.dirname(FF); sys.path.insert(0, FF); os.chdir(FF)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import zoomer, screen, hands
U = ctypes.windll.user32; PY = sys.executable; KEY = r"Software\RTN\OK_Zoomer_Supreme_V3_port47918"
SECTIONS = ("1-10", "11-19", "20-30", "31-40", "41-50", "51-60", "61-70", "71-80", "81-90", "91-100")
SKIP = re.compile(r"win|alt\+tab|ctrl\+shift\+escape|force quit|calculator|search this pc|the other (?:monitor|screen)|desktop"
                  r"|ctrl\+(?:shift\+)?[cxv]\b|\bcopy\b|\bcut\b|\bpaste"                       # the clipboard is the person's
                  r"|lock|sleep|restart|shut down|recycle|wi-?fi|bluetooth|open settings|\bsettings$|delete"
                  r"|inbox|email|reply|send it|\bcall\b|calendar|event|downloads|documents|explorer$", re.I)
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                           os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")) if os.path.exists(p)), None)


def cases():
    out, on = [], False
    for f in ("actions_checks.txt", "r5_checks.txt", "r6_checks.txt", "r7_checks.txt", "r8_checks.txt"):
        for line in open(os.path.join(HERE, f), encoding="utf-8"):
            line = line.rstrip("\n")
            if line.startswith("# ---"):
                on = any(f"# --- {s} " in line + " " for s in SECTIONS); continue
            m = re.match(r"^\[(?P<win>[^\]]+)\] (?P<said>.+?) => (?P<exp>.+)$", line)
            if not (on and m) or SKIP.search(m.group("exp") + " " + m.group("said")):
                continue
            w = m.group("win")
            kind = "edit" if "Notepad" in w else "browser" if "Chrome" in w else None     # File Explorer lines stay with route_check: its windows cannot be closed cleanly after
            if kind == "browser" and not CHROME: continue
            if kind: out.append((kind, m.group("said"), m.group("exp").split(" && ")[0].strip()))
    return out


def main():
    before = sorted(t for _, t in screen.list_windows())
    sysfile = os.path.join(OUT, "system_before.json")
    subprocess.run([PY, os.path.join(HERE, "system_state.py"), "save", sysfile], capture_output=True)
    shots = os.path.join(OUT, "shots"); os.makedirs(shots, exist_ok=True)
    json.dump({"setup_done": True, "welcomed": True, "ai": False, "speak": False, "pace": "fast", "shot_dir": shots, "keep_shots": True},
              open(os.path.join(os.environ["APPDATA"], "Bubbl", "settings.json"), "w"))
    lens = subprocess.Popen([PY, os.path.join(ROOT, "magnifier.py"), "--tray"], cwd=ROOT)
    state = os.path.join(OUT, "edit.json"); procs = {}; rows = []
    folder = os.path.normpath(os.path.join(OUT, "r5test"));       # a real Windows path: with forward slashes Explorer opens Documents instead os.makedirs(folder, exist_ok=True); open(os.path.join(folder, "r5 note.txt"), "w").write("a note")
    page = os.path.normpath(os.path.join(OUT, "Bubbl Browser Pad - YouTube.html"))      # Chrome may show the file name as the title
    open(page, "w", encoding="utf-8").write("<title>Bubbl Browser Pad - YouTube</title><h1>Bubbl Browser Pad</h1>" + "<p>line</p>" * 200)   # titled like YouTube, so its video keys are chosen; nothing loads
    profile = os.path.join(OUT, "chrome-profile")

    opened = {}

    def window(kind):
        title = {"edit": "Bubbl Edit Pad", "browser": "Bubbl Browser Pad", "explorer": "r5test"}[kind]
        if opened.get(kind) and U.IsWindow(opened[kind]):
            return opened[kind], screen.window_title(opened[kind])[:60]          # ours, by its handle (a new tab changes its title)
        h = next((h for h, t in screen.list_windows() if t.startswith(title)), None)
        if h: opened[kind] = h; return h, title
        if kind == "edit": procs["edit"] = subprocess.Popen([PY, os.path.join(HERE, "edit_pad.py"), state])
        elif kind == "browser": procs["browser"] = subprocess.Popen([CHROME, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--new-window", page])
        elif not getattr(window, "tried_explorer", False):
            window.tried_explorer = True; subprocess.Popen(["explorer.exe", folder])     # once only: a failed open must never pile up windows
        else:
            return None, title
        for _ in range(80):
            h = next((h for h, t in screen.list_windows() if t.startswith(title)), None)
            if h: time.sleep(0.8); opened[kind] = h; return h, title
            time.sleep(0.15)
        return None, title

    try:
        for _ in range(60):
            if zoomer.ping(): break
            time.sleep(0.2)
        for kind, said, exp in cases():
            h, title = window(kind)
            if not h:
                rows.append({"said": said, "ok": False, "why": f"could not open the {kind} window"}); print(f"FAIL  {said}: no {kind} window"); continue
            for _ in range(6):
                screen.activate(h); time.sleep(0.2)
                if U.GetForegroundWindow() == h: break
            if U.GetForegroundWindow() != h:
                rows.append({"said": said, "ok": False, "why": "our window would not come to the front, so nothing was sent"}); continue
            r = screen._window_rect(h); U.SetCursorPos((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)     # the pointer over our own window for the mouse ones
            t0 = time.monotonic()
            p = subprocess.run([PY, os.path.join(FF, "freefall.py"), "--quiet", "--once", said, "--window", title, "--no-llm"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=60, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            secs = time.monotonic() - t0; out = (p.stdout + p.stderr).strip()
            if U.GetForegroundWindow() == h: hands.press("escape")       # a menu, a find box or a dialog left open: closed before the next one
            norm = lambda t: re.sub(r"\((?:key|local): ", "(", t.lower().replace("'", ""))
            asked = exp.lower().startswith("would ask first") or "would ask first" in exp.lower()
            plain = lambda t: t.lower().replace("'", "")
            ok = (norm(exp) in norm(out) or plain(exp) in plain(out) or (asked and ("confirm?" in out.lower() and "left it" in out.lower()))) and "Traceback" not in out and "went wrong" not in out   # live: it asks, the test says no
            rows.append({"kind": kind, "said": said, "expect": exp, "ok": ok, "secs": round(secs, 1), "out": out[-160:]})
            print(f"{'PASS' if ok else 'FAIL'}  {kind:8} {secs:4.1f}s  {said:42} {('' if ok else '<< expected ' + exp + ' | ' + out[-90:].replace(chr(10), ' / '))}", flush=True)
    finally:
        for k, p in procs.items():
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)    # our Edit Pad, and the throwaway-profile Chrome (its own process)
        if opened.get("explorer") and U.IsWindow(opened["explorer"]):
            U.PostMessageW(opened["explorer"], 0x0010, 0, 0)                     # our scratch-folder Explorer window, by its handle
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(lens.pid)], capture_output=True)
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        except OSError: pass
        json.dump(rows, open(os.path.join(OUT, "actions.json"), "w"), indent=1)
        time.sleep(1.5)
        after = sorted(t for _, t in screen.list_windows())
        print("\nwindows before == after:", before == after, "| new:", sorted(set(after) - set(before))[:5], "| gone:", sorted(set(before) - set(after))[:5])
        chk = subprocess.run([PY, os.path.join(HERE, "system_state.py"), "check", sysfile], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(chk.stdout.strip())
        if chk.returncode: os._exit(2)
    bad = [r for r in rows if not r["ok"]]
    print(f"{len(rows) - len(bad)} of {len(rows)} passed, median {sorted(r.get('secs', 0) for r in rows)[len(rows) // 2] if rows else 0}s each")
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
