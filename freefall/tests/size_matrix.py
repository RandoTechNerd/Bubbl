"""Live: the basic tasks at different window sizes, bubble sizes and screen work areas. Moves the real mouse and types,
but only into the two windows it opens itself (the Bubbl Test Pad and the Bubbl Edit Pad), on its own lens (a test port,
its own settings and registry scope), never the person's own Bubbl.

    python tests\\size_matrix.py OUTDIR                 the whole grid
    python tests\\size_matrix.py OUTDIR --quick         medium window, bubble 100%, the real work area only

For each task: did it work, was the lens on the target before a click, did the bubble's card stay inside the work area
and off the target, and how long it took. A grid is printed at the end and written to OUTDIR/grid.json.
"""
import ctypes, ctypes.wintypes as wt, json, os, subprocess, sys, tempfile, time, winreg
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp(prefix="bubbl_matrix_")
QUICK = "--quick" in sys.argv
os.makedirs(OUT, exist_ok=True)
os.environ["FREEFALL_PORT"] = "47913"; os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.makedirs(os.path.join(os.environ["APPDATA"], "Bubbl"), exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__)); FF = os.path.dirname(HERE); ROOT = os.path.dirname(FF); sys.path.insert(0, FF); os.chdir(FF)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import zoomer, screen
PY = sys.executable; U = ctypes.windll.user32
KEY = r"Software\RTN\OK_Zoomer_Supreme_V3_port47913"
SETTINGS = os.path.join(os.environ["APPDATA"], "Bubbl", "settings.json")


def save(d):
    cur = json.load(open(SETTINGS, encoding="utf-8")) if os.path.exists(SETTINGS) else {}
    cur.update(d); json.dump(cur, open(SETTINGS, "w", encoding="utf-8"))


def work_raw():
    r = wt.RECT(); U.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0); return r.left, r.top, r.right, r.bottom   # SPI_GETWORKAREA, raw pixels


def place(hwnd, how):
    l, t, r, b = work_raw(); W, H = r - l, b - t
    U.ShowWindow(hwnd, 9); time.sleep(0.2)                                     # restore first
    if how == "max": U.ShowWindow(hwnd, 3)
    else:
        x, y, w, h = {"small": (l + 120, t + 120, 500 * 3 // 2, 400 * 3 // 2), "medium": (l + 80, t + 60, 1000 * 3 // 2, 700 * 3 // 2),
                      "left": (l, t, W // 2, H), "offscreen": (r - 520, t + 200, 1000 * 3 // 2 // 1, 700 * 3 // 2)}[how]
        U.SetWindowPos(hwnd, 0, x, y, min(w, W), min(h, H), 0x0040)
    time.sleep(0.5)


def ff(phrase, window, timeout=60):
    """Run one request against one window; watch the lens and the bubble while it runs."""
    p = subprocess.Popen([PY, os.path.join(FF, "freefall.py"), "--quiet", "--once", phrase, "--window", window, "--no-llm"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    t0 = time.monotonic(); lens, cards = [], []
    while p.poll() is None and time.monotonic() - t0 < timeout:
        g = zoomer.ping() or {}
        if g.get("lens"): lens.append((time.monotonic(), g["lens"]))
        if g.get("bubble_card"): cards.append(g["bubble_card"])
        time.sleep(0.02)
    if p.poll() is None: p.kill()
    return p.stdout.read(), time.monotonic() - t0, lens, cards


def inside(rc, area, slack=3):
    return rc[0] >= area[0] - slack and rc[1] >= area[1] - slack and rc[2] <= area[2] + slack and rc[3] <= area[3] + slack


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def main():
    before = sorted(t for _, t in screen.list_windows())
    sysfile = os.path.join(OUT, "system_before.json")         # the PC's own settings (brightness, sound, radios...): checked again at the end
    subprocess.run([PY, os.path.join(HERE, "system_state.py"), "save", sysfile], capture_output=True)
    k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY); winreg.CloseKey(k)
    save({"setup_done": True, "welcomed": True, "ai": False, "speak": False, "pace": "show", "bubble": "dark", "bubble_size": 100})
    lens_p = subprocess.Popen([PY, os.path.join(ROOT, "magnifier.py"), "--tray"], cwd=ROOT)
    padlog = os.path.join(OUT, "pad.log"); open(padlog, "w").close(); state = os.path.join(OUT, "edit.json")
    pad = subprocess.Popen([PY, os.path.join(HERE, "test_pad.py"), padlog]); ed = subprocess.Popen([PY, os.path.join(HERE, "edit_pad.py"), state])
    grid, shots = [], []; current = {"how": "medium"}
    try:
        for _ in range(100):
            if zoomer.ping() and screen.find_window("Bubbl Test Pad") and screen.find_window("Bubbl Edit Pad"): break
            time.sleep(0.2)
        hp, he = screen.find_window("Bubbl Test Pad"), screen.find_window("Bubbl Edit Pad")
        def S():
            for _ in range(20):
                try:
                    with open(state, encoding="utf-8") as f: return json.load(f)
                except (OSError, ValueError): time.sleep(0.05)
            raise RuntimeError("the Edit Pad's state could not be read")
        def pad_click(name):
            def go(how):
                place(hp, how); U.ShowWindow(he, 6); time.sleep(0.3)          # the Test Pad alone (it stays on top, so it would cover the Edit Pad)
                el = next(e for e in screen.read(hp) if e["name"] == name); before_log = open(padlog, encoding="utf-8").read()
                out, secs, lens, cards = ff(f"click {name.lower()}", "Bubbl Test Pad")
                after = open(padlog, encoding="utf-8").read()[len(before_log):]
                import hands; hands.ACTS[0] += 1                                        # our own cached read is stale once the window moved
                moved = next((e for e in screen.read(hp) if e["name"] == name), el)          # where it is now (a window off the screen is brought back first)
                def near(rc): l, t, r, b = rc; return any(abs(ln["at"][0] - (l + r) / 2) <= max(12, (r - l) / 4) and abs(ln["at"][1] - (t + b) / 2) <= max(12, (b - t) / 4) for _, ln in lens)
                on = near(el["rect"]) or near(moved["rect"])
                return f"CLICK {name}" in after, secs, on, cards, moved["rect"], out
            return go
        def front(h):
            """Our own window in front, or nothing is sent at all: keys and scrolls go to whatever is in front."""
            if h == he and not U.IsIconic(hp): U.ShowWindow(hp, 6); time.sleep(0.2)     # the Test Pad out of the way: it stays on top
            if U.IsIconic(h): place(h, current["how"])
            for _ in range(6):
                screen.activate(h); time.sleep(0.25)
                if U.GetForegroundWindow() == h: return True
            return False
        def edit_task(phrase, check, prep=None):
            def go(how):
                if prep: prep()
                if not front(he): raise RuntimeError("the Edit Pad would not come to the front, so nothing was sent")
                s0 = S(); out, secs, lens, cards = ff(phrase(s0) if callable(phrase) else phrase, "Bubbl Edit Pad"); time.sleep(0.4); s1 = S()
                out += f"  [scroll {s0['scroll']}->{s1['scroll']}, menu {s0['menu']!r}->{s1['menu']!r}, front {U.GetForegroundWindow() == he}]"
                return bool(check(s0, s1, out)), secs, None, cards, None, out
            return go
        def note_task(phrase, check):
            def go(how):
                if not front(he): raise RuntimeError("the Edit Pad would not come to the front, so nothing was sent")
                out, secs, lens, cards = ff(phrase, "Bubbl Edit Pad"); return bool(check(out)), secs, None, cards, None, out
            return go
        def reset_task(how):
            if not front(he): raise RuntimeError("the Edit Pad would not come to the front, so nothing was sent")
            out, secs, lens, cards = ff("put the bubble back", "Bubbl Edit Pad"); time.sleep(0.3)
            v = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY), "home_dx")[0]
            return v == "-420", secs, None, cards, None, out          # a test copy's own home spot, off to one side of the person's
        def to_start(): U.SetForegroundWindow(he); time.sleep(0.2)
        TASKS = [
            ("click", pad_click("Save As")),
            ("type @", edit_task("type hello rando at gmail dot com", lambda a, b, o: b["text"].count("rando@gmail.com") > a["text"].count("rando@gmail.com"))),
            ("select word", edit_task("select the last word", lambda a, b, o: b["sel"].strip(" .") in ("dog",))),
            ("delete word", edit_task("delete the word quick", lambda a, b, o: b["text"].count("quick") == a["text"].count("quick") - 1)),
            ("replace word", edit_task("replace lazy with sleepy", lambda a, b, o: b["text"].count("sleepy") > a["text"].count("sleepy"))),
            ("undo", edit_task("undo", lambda a, b, o: b["text"] != a["text"])),
            ("scroll", edit_task(lambda s0: "scroll up" if s0["scroll"] > 0 else "scroll down", lambda a, b, o: b["scroll"] != a["scroll"])),     # up if it is already at the bottom
            ("open menu", edit_task("open the file menu", lambda a, b, o: b["menu"] == "File")),
            ("close menu", edit_task("close the menu", lambda a, b, o: b["menu"] == "")),
            ("sticky note", note_task("make a sticky note that says buy milk", lambda o: os.path.exists(os.path.join(os.environ["APPDATA"], "Bubbl", "stickies.json")) and "buy milk" in open(os.path.join(os.environ["APPDATA"], "Bubbl", "stickies.json"), encoding="utf-8").read().lower())),
            ("quick note", note_task("make a note buy oat milk", lambda o: "note" in o.lower() and "couldn't" not in o.lower())),
            ("what time", note_task("what time is it", lambda o: ":" in o and ("AM" in o or "PM" in o))),
            ("snap window", edit_task("snap this window to the left half", lambda a, b, o: b["x"] <= 10 and (a["x"], a["w"]) != (b["x"], b["w"]))),
            ("read back", edit_task("read that back", lambda a, b, o: "couldn't" not in o.lower() and len(o.strip()) > 10)),
            ("reset bubble", reset_task),
        ]
        sizes = ["medium"] if QUICK else ["small", "medium", "max", "left", "offscreen"]
        bubbles = [100] if QUICK else [100, 60, 200]
        works = [None] if QUICK else [None, "small"]
        for work in works:
            if work:
                l, t, r, b = work_raw(); d = ctypes.windll.user32.GetDpiForSystem() / 96.0
                zoomer._send({"cmd": "resense", "work": [int(l / d), int(t / d), int(l / d + (r - l) / d * 0.6), int(t / d + (b - t) / d * 0.7)]}); time.sleep(0.6)
            for pct in bubbles:
                if work and pct != 100: continue
                save({"bubble_size": pct}); zoomer.bubble(f"Bubble size {pct}%.", "happy", ttl=30); time.sleep(0.8)
                for how in sizes:
                    if (pct != 100 or work) and how not in ("medium", "max", "offscreen"): continue
                    place(hp, how); place(he, how); current["how"] = how
                    for name, go in TASKS:
                        if pct != 100 or work:
                            if name not in ("click", "type @", "what time", "sticky note", "reset bubble"): continue
                        try:
                            ok, secs, on, cards, target, out = go(how)
                        except Exception as e:
                            ok, secs, on, cards, target, out = False, 0.0, None, [], None, f"CRASH {type(e).__name__}: {e}"
                        area = (cards[-1]["work"] if cards else work_raw())
                        settled = cards[-5:]                     # once it has popped up (it rises out of the taskbar on the way)
                        onscreen = all(inside(c["card"], c["work"]) for c in settled) if settled else None
                        covers = any(overlap(c["card"], target) for c in cards[len(cards) // 3:]) if (cards and target) else None
                        row = {"card": cards[-1] if cards else None, "work": work or "real", "bubble": pct, "window": how, "task": name, "ok": ok, "lens_on": on, "bubble_on_screen": onscreen,
                               "bubble_covers_target": covers, "secs": round(secs, 1), "out": out.strip()[-140:]}
                        grid.append(row)
                        bad = (not ok) or on is False or onscreen is False or covers
                        if bad and len(shots) < 12:
                            from PIL import ImageGrab
                            p = os.path.join(OUT, f"fail_{len(shots):02d}_{name.replace(' ', '_')}_{how}_{pct}.png")
                            box = (cards[-1]["card"] if cards else None)
                            try:
                                l, t, r, b = work_raw(); c = box or [l, t, r, b]; tg = target or c      # just the bubble and the target, not the rest of the screen
                                ImageGrab.grab(bbox=(max(l, min(c[0], tg[0]) - 60), max(t, min(c[1], tg[1]) - 60), min(r, max(c[2], tg[2]) + 60), min(b, max(c[3], tg[3]) + 60)), all_screens=True).save(p); shots.append(p)
                            except Exception:
                                pass
                        print(f"{row['work']:5} {pct:3}% {how:9} {name:12} {'PASS' if not bad else 'FAIL'}  works={ok} lens={on} onscreen={onscreen} covers={covers} {secs:4.1f}s  {row['out'][-70:]!r}", flush=True)
            if work:
                zoomer._send({"cmd": "resense", "work": []}); time.sleep(0.5)
    finally:
        for p in (pad, ed):
            p.terminate()
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(lens_p.pid)], capture_output=True)
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        except OSError: pass
        json.dump(grid, open(os.path.join(OUT, "grid.json"), "w"), indent=1)
        after = sorted(t for _, t in screen.list_windows())
        chk = subprocess.run([PY, os.path.join(HERE, "system_state.py"), "check", sysfile], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(chk.stdout.strip())
        if chk.returncode: os._exit(2)
        print("\nwindows before == after:", before == after, "| new:", sorted(set(after) - set(before))[:5], "| gone:", sorted(set(before) - set(after))[:5])
    fails = [r for r in grid if not r["ok"] or r["lens_on"] is False or r["bubble_on_screen"] is False or r["bubble_covers_target"]]
    print(f"{len(grid) - len(fails)} of {len(grid)} passed")
    print("screenshots:", *shots, sep="\n  ")
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
