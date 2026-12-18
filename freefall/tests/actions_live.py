"""Live: the numbered everyday actions (actions_checks.txt and the r5..r8 rounds) carried out for real, but only on the
Bubbl Edit Pad this script opens, through its own lens on a test port. route_check.py proves the route; this proves the
action happens on a real window without an error, in time.

Run: python tests\\actions_live.py OUTDIR

Left out on purpose (they reach beyond the Edit Pad): the Windows key and its shortcuts (show the desktop, snap,
virtual desktops, the Start menu), Alt+Tab, Task Manager and force quit, opening other apps, searching the PC,
copy, cut and paste (the clipboard is the person's), and every line written for a browser, Gmail or File Explorer.
"""
import ctypes, json, os, re, subprocess, sys, tempfile, time, winreg
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="bubbl_actions_")
os.makedirs(OUT, exist_ok=True)
os.environ["FREEFALL_PORT"] = "47918"; os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.makedirs(os.path.join(os.environ["APPDATA"], "Bubbl"), exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__)); FF = os.path.dirname(HERE); ROOT = os.path.dirname(FF); sys.path.insert(0, FF); os.chdir(FF)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import zoomer, screen, hands
U = ctypes.windll.user32; PY = sys.executable; KEY = r"Software\RTN\OK_Zoomer_Supreme_V3_port47918"
SECTIONS = ("1-10", "11-19", "31-40", "41-50", "91-100")
SKIP = re.compile(r"win|alt\+tab|ctrl\+shift\+escape|force quit|calculator|search this pc|the other (?:monitor|screen)|desktop"
                  r"|ctrl\+(?:shift\+)?[cxv]\b|\bcopy\b|\bcut\b|\bpaste", re.I)        # and the clipboard: it is the person's


def cases():
    out, on = [], False
    for f in ("actions_checks.txt", "r5_checks.txt", "r6_checks.txt", "r7_checks.txt", "r8_checks.txt"):
        for line in open(os.path.join(HERE, f), encoding="utf-8"):
            line = line.rstrip("\n")
            if line.startswith("# ---"):
                on = any(f"# --- {s} " in line + " " for s in SECTIONS); continue
            m = re.match(r"^\[(?P<win>[^\]]+)\] (?P<said>.+?) => (?P<exp>.+)$", line)
            if on and m and "Notepad" in m.group("win") and not SKIP.search(m.group("exp") + " " + m.group("said")):
                out.append((m.group("said"), m.group("exp").split(" && ")[0].strip()))
    return out


def main():
    before = sorted(t for _, t in screen.list_windows())
    sysfile = os.path.join(OUT, "system_before.json")         # the PC's own settings (brightness, sound, radios...): checked again at the end
    subprocess.run([PY, os.path.join(HERE, "system_state.py"), "save", sysfile], capture_output=True)
    json.dump({"setup_done": True, "welcomed": True, "ai": False, "speak": False, "pace": "fast"}, open(os.path.join(os.environ["APPDATA"], "Bubbl", "settings.json"), "w"))
    lens = subprocess.Popen([PY, os.path.join(ROOT, "magnifier.py"), "--tray"], cwd=ROOT)
    state = os.path.join(OUT, "edit.json"); pad = [None]
    def open_pad():
        pad[0] = subprocess.Popen([PY, os.path.join(HERE, "edit_pad.py"), state])
        for _ in range(60):
            h = screen.find_window("Bubbl Edit Pad")
            if h: time.sleep(0.6); return h
            time.sleep(0.1)
    rows = []
    try:
        for _ in range(60):
            if zoomer.ping(): break
            time.sleep(0.2)
        h = open_pad()
        for said, exp in cases():
            if not screen.find_window("Bubbl Edit Pad"): h = open_pad()     # "close this window" closed it: a fresh one
            for _ in range(6):
                screen.activate(h); time.sleep(0.2)
                if U.GetForegroundWindow() == h: break
            if U.GetForegroundWindow() != h:
                rows.append({"said": said, "ok": False, "why": "the Edit Pad would not come to the front, so nothing was sent"}); continue
            r = screen._window_rect(h); U.SetCursorPos((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)     # the pointer over our own window for the mouse ones
            t0 = time.monotonic()
            p = subprocess.run([PY, os.path.join(FF, "freefall.py"), "--quiet", "--once", said, "--window", "Bubbl Edit Pad", "--no-llm"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=60, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            secs = time.monotonic() - t0; out = (p.stdout + p.stderr).strip()
            if U.GetForegroundWindow() == h or screen.find_window("Bubbl Edit Pad") == U.GetForegroundWindow():
                hands.press("escape")                                   # a context menu or a find box left open: closed before the next one
            norm = lambda t: re.sub(r"\((?:key|local): ", "(", t.lower().replace("'", ""))      # a key is a key, whichever rule pressed it
            ok = norm(exp) in norm(out) and "Traceback" not in out and "went wrong" not in out
            rows.append({"said": said, "expect": exp, "ok": ok, "secs": round(secs, 1), "out": out[-160:]})
            print(f"{'PASS' if ok else 'FAIL'}  {secs:4.1f}s  {said:42} {('' if ok else '<< expected ' + exp + ' | ' + out[-90:].replace(chr(10), ' / '))}", flush=True)
    finally:
        if pad[0]: pad[0].terminate()
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(lens.pid)], capture_output=True)
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        except OSError: pass
        json.dump(rows, open(os.path.join(OUT, "actions.json"), "w"), indent=1)
        after = sorted(t for _, t in screen.list_windows())
        chk = subprocess.run([PY, os.path.join(HERE, "system_state.py"), "check", sysfile], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(chk.stdout.strip())
        if chk.returncode: os._exit(2)
        print("\nwindows before == after:", before == after, "| new:", sorted(set(after) - set(before))[:5], "| gone:", sorted(set(before) - set(after))[:5])
    bad = [r for r in rows if not r["ok"]]
    print(f"{len(rows) - len(bad)} of {len(rows)} passed, median {sorted(r.get('secs', 0) for r in rows)[len(rows) // 2] if rows else 0}s each")
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
