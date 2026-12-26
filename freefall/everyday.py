"""Everyday requests, done by rote: the things people ask a PC for all day, said the many ways people say them.

Each rule is a pattern and what to do: press a key, open a Windows settings page, or run one of the small functions below.
No AI is involved and nothing leaves the PC. Anything that cannot be taken back (sleep, restart, shut down, emptying the
Recycle Bin, forcing an app to close) asks for a yes first, every time.
"""
import ctypes
import os
import re
import subprocess
from platforms import P
import time

import hands
import screen
import screenrec
import zoomer

# words people add that change nothing: "scroll down the page", "refresh this page for me", "zoom in on this webpage"
_T = (r"(?: (?:on |in |of |at |to )?(?:the |this |that |my |a )?(?:whole |entire |current |web ?)?"
      r"(?:page|webpage|website|site|window|document|doc|file|text|tab|screen|video|browser|here|there|it|one|thing|for me|please|now))*")
_N = {"once": 1, "twice": 2, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "a": 1, "an": 1, "one": 1}
_QUOTES = " '\"\u2018\u2019\u201c\u201d"


def _count(text, default=1):
    text = re.sub(r"\s*times$", "", str(text or "").strip().lower())
    return int(text) if text.isdigit() else _N.get(text, default)


def _g(m, *names):
    """The first of these named groups that matched."""
    return next((m.group(n) for n in names if m.groupdict().get(n)), "") or ""


SETTINGS = [  # (what people call it, the Windows settings page, the words on the switch to light up)
    (r"bluetooth", "ms-settings:bluetooth", "Bluetooth"), (r"wi-?fi|wireless network", "ms-settings:network-wifi", "Wi-Fi"),
    (r"night ?light", "ms-settings:nightlight", "Night light"), (r"do not disturb|dnd|focus assist", "ms-settings:notifications", "Do not disturb"),
    (r"dark mode|dark theme|light mode|light theme", "ms-settings:colors", "Choose your mode"),
    (r"audio output|sound output|speakers?|audio device", "ms-settings:sound", "Output"), (r"windows updates?|updates", "ms-settings:windowsupdate", "Check for updates"),
    (r"vpn", "ms-settings:network-vpn", "VPN"), (r"battery saver", "ms-settings:batterysaver", "Battery saver"), (r"storage", "ms-settings:storagesense", "Storage"),
    (r"display|resolution", "ms-settings:display", "Display"), (r"printers?", "ms-settings:printers", "Printers"),
    (r"airplane mode|flight mode", "ms-settings:network-airplanemode", "Airplane mode"), (r"mobile hotspot|hotspot", "ms-settings:network-mobilehotspot", "Mobile hotspot"),
    (r"notifications?", "ms-settings:notifications", "Notifications"), (r"default apps?", "ms-settings:defaultapps", "Default apps"),
    (r"accessibility", "ms-settings:easeofaccess", "Accessibility"), (r"date and time|time ?zone", "ms-settings:dateandtime", "Date & time"),
    (r"wallpaper|desktop background", "ms-settings:personalization-background", "Background"),
]
_SET = "|".join(k for k, _, _ in SETTINGS)
CITIES = {"london": "Europe/London", "paris": "Europe/Paris", "berlin": "Europe/Berlin", "madrid": "Europe/Madrid", "rome": "Europe/Rome", "dublin": "Europe/Dublin",
          "new york": "America/New_York", "boston": "America/New_York", "miami": "America/New_York", "chicago": "America/Chicago", "dallas": "America/Chicago",
          "denver": "America/Denver", "phoenix": "America/Phoenix", "los angeles": "America/Los_Angeles", "seattle": "America/Los_Angeles",
          "san francisco": "America/Los_Angeles", "honolulu": "Pacific/Honolulu", "toronto": "America/Toronto", "mexico city": "America/Mexico_City",
          "sao paulo": "America/Sao_Paulo", "tokyo": "Asia/Tokyo", "seoul": "Asia/Seoul", "beijing": "Asia/Shanghai", "shanghai": "Asia/Shanghai",
          "hong kong": "Asia/Hong_Kong", "singapore": "Asia/Singapore", "delhi": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "india": "Asia/Kolkata", "dubai": "Asia/Dubai",
          "sydney": "Australia/Sydney", "melbourne": "Australia/Melbourne", "auckland": "Pacific/Auckland", "cairo": "Africa/Cairo",
          "johannesburg": "Africa/Johannesburg", "moscow": "Europe/Moscow", "istanbul": "Europe/Istanbul", "utc": "UTC"}


def press(s, keys, times=1):
    times = max(1, min(60, times)); print(f"   (local: {keys}" + (f" x{times})" if times > 1 else ")"))
    if s.args.dry_run:
        return
    for _ in range(times):
        hands.press(keys); time.sleep(0.03)
    s.acted = True; zoomer.bubble("", "happy", ttl=15)


def key(keys, times=1):
    fn = lambda s, m: press(s, keys, times)
    fn.keys, fn.times = keys, times                     # so "page down three times" can press it three times
    return fn


BIN = P.bin


def show_file(path):
    """The file picked out in its folder: File Explorer, or Finder."""
    subprocess.Popen(["explorer", "/select,", path]) if P.name == "win" else P.reveal(path)


def _browser_front(s):
    h = s.window()
    return bool(h and screen.is_browser(h))


# ------------------------------------------------------------------ the small functions
def half(s, m):
    side = (m.group("side") or m.group("side2") or "left").strip().lower()
    print(f"   (the window in front: the {side} half of the screen)")
    if not s.args.dry_run:
        if P.name == "mac":
            h = s.window(); area = P.work_area(P.monitor_of(h)) if h else None
            if not area: s.say("There's no window in front to move.", "sad"); return
            l, t, r, b = area; mid = (l + r) // 2; P.move_window(h, *((l, t, mid - l, b - t) if side == "left" else (mid, t, r - mid, b - t))); s.acted = True
        else: hands.press("win+" + side); time.sleep(0.6); hands.press("escape"); s.acted = True     # Escape closes the "what goes on the other side" picker
    s.say(f"On the {side} half.", "happy")


def scroll(s, m):
    print(f"   (scroll {m.group('d')})")
    if not s.args.dry_run:
        hands.over(s.window(), lambda: hands.scroll(-4 if m.group("d").lower() == "down" else 4)); s.acted = True     # the window in front, wherever the pointer is


def zoom(s, m):
    press(s, "ctrl+plus" if m.group("d").lower() == "in" else "ctrl+minus")


def undo_many(s, m):
    press(s, "ctrl+z", _count(m.group("n"), 2))


def press_many(s, m):
    press(s, m.group("k").lower().replace(" ", ""), _count(m.group("n"), 2))


def volume_to(s, m):
    n = max(0, min(100, int(_g(m, "pct", "pct2")))); print(f"   (volume to {n} percent)")
    if P.name == "mac" and not s.args.dry_run:                 # set exactly: a Mac's volume key moves a sixteenth at a time
        import sysctl
        try:
            sysctl.set_volume(n)
        except OSError:
            s.say("This speaker's volume can't be changed from the Mac. Use its own buttons.", "sad"); return
        s.acted = True; s.say(f"Volume {n} percent.", "happy"); return
    if not s.args.dry_run:
        for _ in range(50):                                 # all the way down, then up to the number: each press is two percent
            hands.press("volumedown"); time.sleep(0.004)
        for _ in range(n // 2):
            hands.press("volumeup"); time.sleep(0.004)
        s.acted = True
    s.say(f"Volume {n} percent.", "happy")


def volume_nudge(s, m):
    press(s, "volumedown" if re.search(r"lower|down|quieter|reduce|decrease|softer", m.group(0), re.I) else "volumeup", 2)


def settings_page(s, m):
    text = m.group(0)
    if re.search(r"virus|\bscan\b|windows security|defender", text, re.I):
        print("   (Windows Security)")
        if not s.args.dry_run:
            os.startfile("windowsdefender://threat"); s.acted = True
        s.say("Privacy and Security settings are open. A Mac checks for malware by itself: there is no scan to start." if P.name == "mac" else
              "Windows Security is open on virus protection. Say click quick scan to start one.", "happy"); return
    found = next(((uri, label) for k, uri, label in SETTINGS if re.search(r"\b(?:" + k + r")\b", text, re.I)), None)
    if found is None:
        return False
    uri, label = found; on = re.match(r"^(?:turn|switch) (on|off)|^(enable|disable)", text, re.I); want = ((on.group(1) or on.group(2)).lower() if on else "")
    print(f"   (settings: {uri})")
    if not s.args.dry_run:
        os.startfile(uri); s.acted = True; time.sleep(1.8)
        h = screen.match_window("Settings") if P.name != "mac" else next((w for w in P.top_windows() if P.window_app(w) == "System Settings"), None)
        el = next((e for e in screen.read(h) if e["name"].lower().startswith(label.lower())), None) if h else None
        if el:                                              # the switch is lit up: turning it is one more word, and theirs to say
            zoomer.spot([{"rect": el["rect"], "text": label, "n": 0}], ttl=12)
    if P.name == "mac" and "colors" in uri:                 # a Mac shows three pictures there: Light, Dark, Auto
        label = "Appearance"; pick = "Dark" if (want in ("on", "enable")) == ("dark" in text.lower()) else "Light"
        s.say(f"{label} settings are open." + (f" Say click {pick} for {pick.lower()} mode." if want else ""), "happy"); return
    s.say(f"{label} settings are open." + (f" Say click {label} to turn it {'on' if want in ('on', 'enable') else 'off'}." if want else ""), "happy")


def incognito(s, m):
    print("   (a private browser window)")
    if s.args.dry_run:
        return
    if _browser_front(s):
        hands.press("ctrl+shift+n")
    else:
        if P.name == "mac":
            import appfind
            have = appfind.app_ids()
            app, flag = next(((a, f) for a, f in (("Google Chrome", "--incognito"), ("Microsoft Edge", "--inprivate"), ("Brave Browser", "--incognito"), ("Firefox", "-private-window")) if a in have), (None, None))
            if not app:
                s.say("I can open a private window in Chrome, Edge, Brave or Firefox. In Safari, open Safari first, then ask again.", "sad"); return
            subprocess.run(["/usr/bin/open", "-na", app, "--args", flag], timeout=15)
        for exe, flag in () if P.name == "mac" else ((r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--incognito"), (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "--inprivate")):
            if os.path.exists(exe):
                subprocess.Popen([exe, flag]); break
    s.acted = True; s.say("A private window is open.", "happy")


def find_text(s, m):
    what = _g(m, "q", "q2").strip(_QUOTES); print(f"   (find on the page: {what!r})")
    if not s.args.dry_run:
        hands.press("ctrl+f"); time.sleep(0.35); hands.type_text(what); time.sleep(0.1); hands.press("enter"); s.acted = True
    s.say(f"Finding {what}.", "happy")


def media_seek(s, m):
    back = bool(re.search(r"back|rewind", m.group(0), re.I)); secs = int(_g(m, "sec", "sec2") or 10); tube = "youtube" in screen.window_title(s.window() or 0).lower()
    press(s, ("j" if back else "l") if tube else ("left" if back else "right"), max(1, round(secs / (10 if tube else 5))))


def fullscreen(s, m):
    title = screen.window_title(s.window() or 0).lower()
    press(s, "f" if any(k in title for k in ("youtube", "netflix", "vimeo", "twitch", "prime video")) else "f11")


def pointer(s, m):
    kind = m.group("kind").lower().replace("-", " "); print(f"   ({kind} where the pointer is)")
    if not s.args.dry_run:
        {"double click": hands.double_click, "right click": hands.right_click}.get(kind, hands.click)(); s.acted = True
    zoomer.bubble("", "happy", ttl=15)


def pointer_to(s, m):
    v = (m.group("v") or "").lower().replace("upper", "top").replace("lower", "bottom"); h = (m.group("h") or "").lower()
    W, H = P.monitor_rect(P.monitor_at(0, 0))[2:] if P.name == "mac" else (ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1))
    x = 40 if h == "left" else W - 40 if h == "right" else W // 2; y = 40 if v == "top" else H - 60 if v == "bottom" else H // 2
    print(f"   (pointer to {v or 'middle'} {h or 'middle'})")
    if not s.args.dry_run:
        hands.glide_to(x, y, 0.3); s.acted = True
    zoomer.bubble("", "happy", ttl=15)


def hover(s, m):
    want = re.sub(r"^the | (?:menu|button|tab|link|icon)$", "", m.group("what").strip().lower()); h = s.window(); els = screen.read(h) if h else []
    el = next((e for e in els if e["name"].strip().lower() == want), None) or next((e for e in els if e["name"].lower().startswith(want)), None)
    if el is None:
        return False
    print(f"   (hover over {el['name'][:30]!r})")
    if not s.args.dry_run:
        l, t, r, b = el["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.25); s.acted = True
    zoomer.bubble("", "happy", ttl=15)


def open_menu(s, m):
    """"Open the File menu": the menu of that name in the window in front, clicked the way a person would, the lens on it
    first. No menu by that name there: it says so (never File Explorer for "the file menu")."""
    want = m.group("what").strip().lower(); h = s.window(); els = screen.read(h) if h else []
    el = next((e for e in els if e["role"] == "menuitem" and e["name"].replace("&", "").strip().lower() == want), None)
    if el is None and h:
        # A window read by its picture (no accessibility tree): the word itself, in the menu bar's strip at the top.
        top = screen._window_rect(h)[1]
        el = next((e for e in els if e["name"].strip().lower() == want and e["rect"][1] - top < 140 * (ctypes.windll.user32.GetDpiForWindow(h) / 96 if P.name == "win" else 1)), None)
    if el is None:
        print(f"   (no {want.capitalize()} menu in {screen.window_title(h)[:40] if h else 'the window in front'})")
        s.say(f"I can't see a {want.capitalize()} menu in this window.", "sad"); return True
    print(f"   (the {el['name']} menu)")
    if not s.args.dry_run:
        l, t, r, b = el["rect"]
        zoomer.focus(rect=el["rect"], label=f"Opening the {el['name']} menu", hold=3); hands.glide_to((l + r) // 2, (t + b) // 2)
        zoomer.lens_on(el["rect"]); hands.click(); s.acted = True
    zoomer.bubble("", "happy", ttl=15)


def _search_field(h):
    return next((e for e in (screen.read(h) if h else []) if e["role"] in ("edit", "combobox") and "search" in e["name"].lower() and "address" not in e["name"].lower()), None)


def search_box(s, m):
    el = _search_field(s.window()); print("   (the search box)")
    if s.args.dry_run:
        return
    if el:
        l, t, r, b = el["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.2); hands.click()
    else:
        hands.press("ctrl+l" if _browser_front(s) else "ctrl+f")
    s.acted = True; zoomer.bubble("", "happy", ttl=15)


def new_item(s, m):
    import freefall
    name = re.sub(r'[<>:"/\\|?*]', "", _g(m, "name", "name2").strip(_QUOTES))[:80]; place = _g(m, "place", "place2").lower().strip()
    is_file = bool(re.search(r"\btext file\b", m.group(0), re.I))
    if not name:
        return False
    front = screen.foreground_window(); here = freefall.explorer_at(front)[1] if front else None
    if place and place not in ("here", "this folder"):
        base = freefall.home_folder(re.sub(r"^(?:the |my )| folder$", "", place))
    else:
        base = here or getattr(s, "folder", None) or freefall.home_folder("desktop")
    path = os.path.join(base, name + (".txt" if is_file and not os.path.splitext(name)[1] else "")); print(f"   (new {'file' if is_file else 'folder'}: {path})")
    if not s.args.dry_run:
        if is_file:
            if not os.path.exists(path):
                open(path, "a", encoding="utf-8").close()
        else:
            os.makedirs(path, exist_ok=True); s.folder = path
        s.acted = True; s.last_made = path
    s.say(f"Made {name} in {os.path.basename(base.rstrip(chr(92))) or base}.", "happy")


def rename(s, m):
    name = m.group("name").strip(_QUOTES); print(f"   (rename to {name!r})")
    if P.name == "mac" and not s.args.dry_run:                # in a Finder window it has been done by now (steer/windows.py explorer_job)
        s.say("Bring up the folder it's in, click the file, then say that again.", "heard"); return
    if not s.args.dry_run:
        hands.press("f2"); time.sleep(0.3); hands.type_text(name); time.sleep(0.1); hands.press("enter"); s.acted = True
    s.say(f"Renamed to {name}.", "happy")


def search_pc(s, m):
    import urllib.parse
    q = _g(m, "q", "q2").strip(_QUOTES); where = "C:\\" if re.search(r"\bc drive\b|whole (?:computer|pc)|hard drive", m.group(0), re.I) else os.path.expanduser("~")
    print(f"   (search this {P.computer} for {q!r})")
    if not s.args.dry_run:
        if P.name == "mac":                                    # Spotlight, with the words typed in
            hands.press("win+space"); time.sleep(0.5); hands.type_text(q)
        else:
            os.startfile(f"search-ms:query={urllib.parse.quote(q)}&crumb=location:{urllib.parse.quote(where)}")
        s.acted = True
    s.say(f"Searching your files for {q}.", "happy")


def record_screen(s, m):
    """Record the screen (never the camera), started at once: screenrec.py."""
    print("   (screen recording: the screen only, no camera, no sound)")
    if s.args.dry_run:
        return
    state, words = screenrec.start()
    if state == "permission":
        zoomer.permissions()
    elif state == "snip":
        press(s, "win+shift+r")                          # no OpenCV: Snipping Tool's recorder, where the area is picked by hand
    s.acted = state in ("started", "snip")
    s.say(words, "happy" if state in ("started", "already") else "heard")


def stop_recording(s, m):
    named = bool(m.group(0) and re.search(r"screen|video", m.group(0), re.I))
    if not named and not screenrec.current() and not s.args.dry_run:
        return False                                     # "stop recording" with no screen recording: an app's own recorder, maybe
    print("   (stop the screen recording and save it)")
    if s.args.dry_run:
        return
    ok, words, path = screenrec.stop()
    if path:
        print(f"   (saved: {path})")
    s.acted = ok
    s.say(words, "happy" if ok else "heard")


def recording_now(s, m):
    now = screenrec.current()
    if now:
        s.say(f"Yes, recording the screen for {screenrec.how_long(time.time() - now['started'])} so far. Say stop recording to save it.", "heard")
    else:
        s.say("No, I'm not recording the screen.", "heard")


def open_recording(s, m):
    path = screenrec.last_path()
    if not path:
        s.say("I haven't saved a screen recording yet.", "heard"); return
    print(f"   (open {path})")
    if not s.args.dry_run:
        os.startfile(path); s.acted = True
    s.say("Here's your last screen recording.", "happy")


def recent_shot(s, m):
    home = os.path.expanduser("~")
    import extras
    spots = [extras.shot_dir()] + ([os.path.join(home, "Desktop")] if P.name == "mac" else []) + [os.path.join(home, "Pictures", "Screenshots"), os.path.join(home, "OneDrive", "Pictures", "Screenshots"), os.path.join(home, "Pictures", "Bubbl"), os.path.join(home, "Videos", "Captures")]
    files = [os.path.join(d, f) for d in spots if os.path.isdir(d) for f in os.listdir(d) if f.lower().endswith((".png", ".jpg", ".jpeg")) and (os.path.basename(d) != "Desktop" or f.startswith("Screenshot"))]
    if not files:
        s.say("I can't find any screenshots.", "sad"); return
    newest = max(files, key=os.path.getmtime); print(f"   (newest screenshot: {newest})")
    if not s.args.dry_run:
        os.startfile(newest); s.acted = True
    s.say("Here is your latest screenshot.", "happy")


def battery(s, m):
    import psutil
    b = psutil.sensors_battery()
    if b is None:
        s.say(f"This {P.computer} has no battery I can read.", "heard"); return
    if b.power_plugged:
        s.say(f"Battery is at {round(b.percent)} percent, plugged in.", "heard")
    elif b.secsleft in (None, -1, -2) or b.secsleft > 86400:
        s.say(f"Battery is at {round(b.percent)} percent.", "heard")
    else:
        s.say(f"Battery is at {round(b.percent)} percent, about {b.secsleft // 3600} hours {(b.secsleft % 3600) // 60} minutes left.", "heard")


def disk(s, m):
    import shutil
    d = (m.groupdict().get("d") or "c")[:1].upper()
    try:
        u = shutil.disk_usage(d + ":\\")
    except OSError:
        s.say(f"I can't read drive {d}.", "sad"); return
    s.say(f"Drive {d} has {u.free / 2 ** 30:.0f} gigabytes free of {u.total / 2 ** 30:.0f}.", "heard")


def time_in(s, m):
    import datetime
    city = _g(m, "city", "city2").strip().lower().rstrip("?")
    if not city or city == "here":
        s.say("It is " + datetime.datetime.now().strftime("%I:%M %p").lstrip("0") + ".", "heard"); return
    zone = CITIES.get(city)
    if not zone:
        return False                                        # a place this short list does not know: a model can answer it
    try:
        import zoneinfo
        now = datetime.datetime.now(zoneinfo.ZoneInfo(zone))
    except Exception:
        return False
    s.say(f"In {city.title()} it is {now.strftime('%I:%M %p').lstrip('0')} on {now.strftime('%A')}.", "heard")


def sums(s, m):
    a, b = float(_g(m, "a", "a2").replace(",", "")), float(_g(m, "b", "b2").replace(",", "")); op = _g(m, "op", "op2").lower()
    sign = "*" if op in ("multiply", "times", "multiplied by", "x") else "+" if op in ("add", "plus") else "-" if op in ("subtract", "minus", "take") else "/"
    if op in ("subtract", "take") and re.search(r"\bfrom\b", m.group(0), re.I):
        a, b = b, a
    if sign == "/" and b == 0:
        s.say("That would be dividing by zero.", "heard"); return
    v = {"*": a * b, "+": a + b, "-": a - b, "/": a / b if b else 0}[sign]; text = f"{v:,.10g}"; print(f"   ({a:g} {sign} {b:g} = {text})")
    if re.search(r"calculator", m.group(0), re.I) and not s.args.dry_run:      # they asked for the Calculator: the sum is keyed in there, so the answer is there to copy
        s.open_app("Calculator"); time.sleep(1.2); hands.type_text(f"{a:g}{sign}{b:g}="); s.acted = True
    word = {"*": "times", "+": "plus", "-": "minus", "/": "divided by"}[sign]
    try:
        import common
        common.LAST_CALC[0], common.LAST_CALC[1] = v, time.time()          # "and then times 2" goes on from here
        import zoomer
        zoomer.answer("Calculator", f"{a:g} {dict([('*', '×'), ('/', '÷')]).get(sign, sign)} {b:g} = {text}", "", "", "", ttl=20)    # the sum, as well as the answer (2026-12-20)
    except Exception:
        pass
    s.say(f"{a:g} {word} {b:g} is {text}.", "heard")


def timer(s, m):
    import threading
    raw = _g(m, "n", "n2"); n = float(raw) if raw.replace(".", "").isdigit() else float(_N.get(raw.lower(), 1)); unit = _g(m, "unit", "unit2").lower()
    secs = n * (1 if unit.startswith("s") else 3600 if unit.startswith("h") else 60); label = f"{n:g} {unit.rstrip('s')}{'' if n == 1 else 's'}"; print(f"   (timer: {secs:g} s)")
    if not s.args.dry_run:
        def ring():
            time.sleep(secs)
            for _ in range(3):
                (ctypes.windll.user32.MessageBeep(0x40) if P.name == "win" else P.beep(880, 180)); time.sleep(0.5)
            s.say(f"Time's up: your {label} timer is done.", "happy")
        threading.Thread(target=ring, daemon=True).start()
    s.say(f"Timer set for {label}.", "happy")


def recycle(s, m):
    if s.args.dry_run:
        print("   (would ask first: empty the Recycle Bin)"); return
    if not s.confirm(f"About to empty the {BIN}. That cannot be undone"):
        s.say("Okay, I left it.", "heard"); return
    if P.name == "win":
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x0001 | 0x0002 | 0x0004)
    else:
        try:
            P.empty_trash()
        except (OSError, subprocess.SubprocessError):
            s.say("The Mac didn't let me empty the Trash. It may be empty already, or it needs you to allow Bubbl to control Finder.", "sad"); return
    s.acted = True; s.say(f"The {BIN} is empty.", "happy")


def power(s, m):
    what = "sleep" if re.search(r"sleep|suspend", m.group(0), re.I) else "restart" if re.search(r"restart|reboot", m.group(0), re.I) else "shut down"
    if s.args.dry_run:
        print(f"   (would ask first: {what})"); return
    if not s.confirm(f"About to {what} this computer" + ("" if what == "sleep" else ". Unsaved work could be lost")):
        s.say("Okay, I left it.", "heard"); return
    if what == "sleep":
        s.say("Going to sleep.", "heard")
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]) if P.name == "win" else P.power("sleep")
    elif P.name == "mac":
        try:
            P.power(what); s.say(f"{'Restarting' if what == 'restart' else 'Shutting down'}. Apps with unsaved work will ask first.", "heard")
        except (OSError, subprocess.SubprocessError):
            s.say(f"The Mac didn't let me {what}. Use the Apple menu.", "sad"); return
    else:
        s.say(f"{'Restarting' if what == 'restart' else 'Shutting down'} in ten seconds. Say cancel the {what} to call it off.", "heard")
        subprocess.Popen(["shutdown", "/r" if what == "restart" else "/s", "/t", "10"]); s.pending_shutdown = True
    s.acted = True


def stop_power(s, m):
    if not getattr(s, "pending_shutdown", False):
        return False
    subprocess.Popen(["shutdown", "/a"]); s.pending_shutdown = False; s.say("Called off.", "happy")


def force_close(s, m):
    import psutil
    name = re.sub(r"[\s,]+(?:it'?s|it is|because|since|which is).*$", "", m.group("app").strip(" ,."), flags=re.I)
    import freefall
    h = freefall.find_app(name) or screen.match_window(name) or screen.guess_window(name)
    if not h:
        s.say(f"I can't find {name} running.", "sad"); return
    if s.args.dry_run:
        print(f"   (would ask first: force {name} to close)"); return
    if not s.confirm(f"About to force {name} to close. Anything unsaved in it will be lost"):
        s.say("Okay, I left it.", "heard"); return
    try:
        exe = psutil.Process(screen._pid(h)).name()
        for q in psutil.process_iter(["name"]):
            if q.info["name"] == exe:
                q.kill()
        s.acted = True; s.say(f"{name.title()} is closed.", "happy")
    except Exception as e:
        s.say(f"I couldn't close {name}: {type(e).__name__}.", "sad")


def inbox_search(s, m):
    h = s.window(); q = m.group("q").strip(_QUOTES)
    if not re.search(r"gmail|outlook|mail", screen.window_title(h or 0), re.I):
        return False                                        # no mailbox in front: a model can find and open one
    print(f"   (search the mailbox for {q!r})")
    if not s.args.dry_run:
        el = _search_field(h)
        if el:
            l, t, r, b = el["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.2); hands.click()
        else:
            hands.press("ctrl+e")
        time.sleep(0.3); hands.type_text(q); hands.press("enter"); s.acted = True
    s.say(f"Searching your mail for {q}.", "happy")


def about_me(s, m):
    """"What can you do?": a few words out loud, and the FAQ page for the rest. No model needed."""
    print("   (about Bubbl)")
    if not s.args.dry_run:
        try:
            import zoomer; zoomer.panel("faq")
        except Exception:
            pass
    s.say(f"I steer your {P.computer} by voice. Open apps and sites, click, scroll, type what you say, run slides, zoom in, draw shapes, and keep your status green. "
          "Most of it needs no AI. The FAQ has the full list.", "happy")


def switch_to(s, m):
    import aimodels
    import apps
    import freefall as _modes
    name = m.group("app").strip()
    whole = m.group(0).strip(" .!?")
    if any(rx.match(whole) for rx in (_modes.OUR_BASIC, _modes.OUR_AI, _modes.OUR_WAKEMODE, _modes.OUR_PTTMODE, _modes.OUR_BOTHMODE)):
        return False          # "switch to basic mode" is the mode, not a window that happens to say "basic mode" (2026-12-20)
    if aimodels.wanted(whole):
        return False                                        # "go back to opus" is the AI model, not a window that sounds a little like it ("Restore pages?", 2026-12-22)
    if re.search(r"\.[a-z]{2,4}\b|\b(?:website|web ?site|site|web ?page)\b", name, re.I):
        return False                                        # "go to claude.ai" is a website, not a window
    import freefall as _ff
    low = name.lower()
    if low not in _ff.SITES and any(re.search(r"\b" + re.escape(k) + r"\b", low) for k in _ff.SITES if len(k) > 3):
        return False                                        # "go to the Rando Tech Nerd YouTube": a place on a site, not a window that shares a word
    if s.go_to(name, loose=True):
        s.say(f"Here's {screen.window_title(s.forced)[:40]}.", "happy"); return
    if not apps.find(name):
        return False                                        # neither open nor an app known by name
    out = s.open_app(name); s.say(f"{name.title()} wasn't open, so I opened it." if not out.startswith("failed") else f"I couldn't find {name}.", "happy" if not out.startswith("failed") else "sad")


def explore(target, words):
    """Open a File Explorer view that has no ordinary path: Recent files, the Recycle Bin."""
    def go(s, m):
        print(f"   (File Explorer: {target})")
        if not s.args.dry_run:
            if P.name == "win": subprocess.Popen(["explorer", target])
            else:
                try: P.open_place(target)
                except OSError:
                    s.say("The Mac has no view for that. Try: find, and the file's name.", "sad"); return
            s.acted = True
        s.say(words, "happy")
    return go


def say_date(s, m):
    s.say(time.strftime("Today is %A, %B ") + str(int(time.strftime("%d"))) + time.strftime(", %Y."), "heard")


def not_dictating(s, m):
    s.say("Dictation is already off." if getattr(s, "dictating", None) is None else "Dictation off.", "heard")


def newest_download(s, m):
    """The newest thing in Downloads. A document or picture is opened; anything that would run (an installer, a script) is only shown."""
    folder = os.path.join(os.path.expanduser("~"), "Downloads")
    try:
        files = [os.path.join(folder, n) for n in os.listdir(folder) if not n.startswith(".") and not n.endswith((".crdownload", ".part", ".tmp"))]
        path = max(files, key=os.path.getmtime)
    except (OSError, ValueError):
        s.say("Your Downloads folder is empty.", "heard"); return
    runs = path.lower().endswith((".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".scr", ".lnk", ".appx", ".msix", ".dmg", ".pkg", ".app", ".command", ".sh"))
    print(f"   (newest download: {path}{' - shown, not run' if runs else ''})")
    if not s.args.dry_run:
        if runs or os.path.isdir(path): show_file(path)
        else: os.startfile(path)
        s.acted = True
    s.say(f"Here is {os.path.basename(path)}." + (" It's a program, so I've only shown it. Say open it to run it." if runs else ""), "happy")


def find_named(s, m):
    """"Find my resume": a file anywhere in this person's folders, by name, shown in File Explorer with it picked out."""
    import freefall
    name = m.group("name").strip(_QUOTES)
    docs = (".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".pptx", ".xlsx", ".csv", ".png", ".jpg", ".jpeg")    # what people mean by "my resume": a document, not code
    path = (freefall.find_place(name, s.roots(), folders=False, exts=docs) or freefall.recent_file(name, docs) or freefall.indexed_file(name, docs)
            or freefall.find_place(name, s.roots(), folders=False) or freefall.recent_file(name) or freefall.indexed_file(name))
    if not path:
        s.say(f"I couldn't find anything called {name}.", "sad"); return
    print(f"   (found: {path})")
    if not s.args.dry_run:
        show_file(path); s.acted = True
    s.say(f"Here it is, in {os.path.basename(os.path.dirname(path))}.", "happy")


def browser_only(keys, why="that"):
    """A browser key: pressed only when a browser is in front, since the same key means something else elsewhere (F12 saves in Word)."""
    def go(s, m):
        if not _browser_front(s):
            return False
        press(s, keys)
    return go


def in_app(table):
    """A key that depends on the app: {"word": keys, "docs": keys, "any": keys}. Returns False when the app in front has none."""
    def go(s, m):
        t = screen.window_title(s.window() or 0).lower()
        app = "docs" if "google docs" in t else "word" if t.endswith(" - word") or " - word" in t else "any"
        keys = table.get(app) or table.get("any")
        if not keys:
            return False
        for k in keys.split(","):
            press(s, k.strip())
    return go


def copy_address(s, m):
    if not _browser_front(s):
        return False
    print("   (the page address, to the clipboard)")
    if not s.args.dry_run:
        for k in ("ctrl+l", "ctrl+c", "escape"):
            hands.press(k); time.sleep(0.08)
        s.acted = True
    s.say("Copied the page address.", "happy")


def go_tab(s, m):
    n = _g(m, "n", "n2").lower()
    num = {"first": 1, "one": 1, "two": 2, "second": 2, "three": 3, "third": 3, "four": 4, "fourth": 4, "five": 5, "fifth": 5, "six": 6, "seven": 7, "eight": 8}.get(n, int(n) if n.isdigit() else 9)
    press(s, f"ctrl+{9 if n == 'last' else max(1, min(8, num))}")


def hush(s, m):
    print("   (stop talking)")
    if getattr(s, "mouth", None) is not None:
        s.mouth.hush()
    zoomer.bubble("", "happy", ttl=10)


def ip_address(s, m):
    import socket
    try:
        k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); k.connect(("10.255.255.255", 1)); ip = k.getsockname()[0]; k.close()     # no packet is sent
    except OSError:
        ip = socket.gethostbyname(socket.gethostname())
    s.say(f"This {P.computer}'s address on your network is {ip}.", "heard")


def memory(s, m):
    import psutil
    v = psutil.virtual_memory()
    s.say(f"{v.available / 2**30:.1f} gigabytes of memory free, of {v.total / 2**30:.0f}. {v.percent:.0f} percent in use.", "heard")


def _proc_times():
    """{(pid, name): user + kernel time in 100 ns units} for every process, in ONE call to Windows. Opening each process
    in turn (what psutil does) takes about five seconds on a busy PC; this takes a few milliseconds. None if it fails."""
    import ctypes
    import struct
    size = 1 << 20
    for _ in range(6):
        buf = ctypes.create_string_buffer(size); need = ctypes.c_ulong(0)
        st = ctypes.windll.ntdll.NtQuerySystemInformation(5, buf, size, ctypes.byref(need)) & 0xFFFFFFFF
        if st == 0xC0000004:                                     # too small: try again with room to spare
            size = max(size * 2, need.value + 65536); continue
        if st != 0:
            return None
        out, off, raw = {}, 0, buf.raw
        while True:
            nxt = struct.unpack_from("<I", raw, off)[0]
            user, kern = struct.unpack_from("<qq", raw, off + 40)
            ln = struct.unpack_from("<H", raw, off + 56)[0]; ptr = struct.unpack_from("<Q", raw, off + 64)[0]
            pid = struct.unpack_from("<Q", raw, off + 80)[0]
            name = ctypes.wstring_at(ptr, ln // 2) if ptr and ln else ""
            out[(pid, name)] = user + kern
            if not nxt:
                return out
            off += nxt
    return None


def cpu_hogs(s, m):
    import psutil
    zoomer.bubble("Checking what is busy", "working", ttl=10)
    try:
        a = _proc_times() if P.name == "win" else None; t0 = time.perf_counter(); time.sleep(0.5); b = _proc_times(); wall = time.perf_counter() - t0
    except Exception:
        a = b = None
    if a and b:
        use = {}
        for k, v in b.items():
            if k in a and k[1]:
                use[k[1]] = use.get(k[1], 0.0) + (v - a[k]) / 1e7 / wall / psutil.cpu_count() * 100.0
        top = [(n, v) for n, v in sorted(use.items(), key=lambda kv: -kv[1]) if n.lower() not in ("system idle process", "idle")][:3]
        s.say("Using the most processor right now: " + ", ".join(f"{n.removesuffix('.exe')} {v:.0f} percent" for n, v in top) + ".", "heard")
        return
    if P.name == "mac":                                          # one question to the system: psutil may not ask about other people's processes
        import subprocess
        use = {}
        for line in subprocess.run(["/bin/ps", "-Aceo", "pcpu=,comm="], capture_output=True, text=True, timeout=10).stdout.splitlines():
            v, _, n = line.strip().partition(" ")
            try: use[n.strip()] = use.get(n.strip(), 0.0) + float(v) / psutil.cpu_count()
            except ValueError: pass
        top = sorted(((n, v) for n, v in use.items() if n and n != "ps"), key=lambda kv: -kv[1])[:3]
        s.say("Using the most processor right now: " + ", ".join(f"{n} {v:.0f} percent" for n, v in top) + ".", "heard"); return
    procs = list(psutil.process_iter(["name"]))
    for p in procs:
        try: p.cpu_percent(None)
        except Exception: pass
    time.sleep(0.6)
    use = {}
    for p in procs:
        try: use[p.info["name"]] = use.get(p.info["name"], 0.0) + p.cpu_percent(None) / psutil.cpu_count()
        except Exception: pass
    top = [(n, v) for n, v in sorted(use.items(), key=lambda kv: -kv[1]) if n and n.lower() not in ("system idle process", "idle")][:3]
    s.say("Using the most processor right now: " + ", ".join(f"{n.removesuffix('.exe')} {v:.0f} percent" for n, v in top) + ".", "heard")


def again(words):
    """Said a longer way, it is one of Bubbl's own commands: hand it on in the plain form."""
    return lambda s, m: s.handle(words)


def printing(s, m):
    if s.args.dry_run:
        print("   (would ask first: print)"); return
    if not s.confirm("About to open the print window for this"):
        s.say("Okay, I left it.", "heard"); return
    hands.press("ctrl+p"); s.acted = True; s.say("The print window is open. Check it, then say click print.", "happy")


def open_made(s, m):
    path = getattr(s, "last_made", None)
    if not path:
        return False                                        # nothing was just made: "open it" is about something on screen
    print(f"   (open what was just made: {path})")
    if not s.args.dry_run:
        os.startfile(path); s.acted = True
    zoomer.bubble("", "happy", ttl=15)


def new_blank(s, m):
    app = m.group("app").strip(); print(f"   ({app}: a new blank one)")
    if not s.args.dry_run:
        s.open_app(app); time.sleep(2.5); hands.press("escape"); time.sleep(0.2); hands.press("ctrl+n"); s.acted = True
    s.say(f"A new blank one in {app.title()}.", "happy")


_Q = r"['\"\u2018\u201c]?(?P<q>.+?)['\"\u2019\u201d]?"
_Q2 = _Q.replace("<q>", "<q2>")
_PLACE = r"(?:the |my )?(?:desktop|documents?|downloads|pictures|music|videos)(?: folder)?"
_UNIT = r"seconds?|secs?|minutes?|mins?|hours?"
_HOWMANY = r"\d+(?:\.\d+)?|a|an|one|two|three|five|ten"

RULES = [(re.compile(p, re.I), f) for p, f in [
    # ---- browser and documents, the keys every browser and editor share
    (r"^(?:go to|click(?: on| in)?|focus(?: on)?|select|jump to) (?:the )?(?:address|url|location|search) bar$", key("ctrl+l")),
    (r"^copy (?:the |this )?(?:link|url|address|page'?s? (?:address|link|url)|web ?address)(?: (?:of|to) (?:this|the) (?:page|site|tab))?$|^copy this page'?s (?:address|link|url)$", copy_address),
    (r"^(?:go to|open) (?:my |the )?home ?page$", key("alt+home")),
    (r"^(?:go to|switch to|show|open) (?:the )?(?:tab (?P<n>\d|one|two|three|four|five|six|seven|eight)|(?P<n2>first|second|third|fourth|fifth|last) tab)$", go_tab),
    (r"^stop (?:loading|the page loading)$", key("escape")),
    (r"^(?:open|show)(?: me)? (?:my |the )?bookmarks(?: manager)?$", browser_only("ctrl+shift+o")),
    (r"^(?:view|show|open) (?:the )?(?:page )?source(?: code)?(?: of (?:this|the) page)?$", browser_only("ctrl+u")),
    (r"^(?:open|show) (?:the )?(?:developer|dev) tools$|^inspect (?:the )?page$", browser_only("f12")),
    (r"^(?:make|open|create|start)(?: me)? (?:a )?new (?:file|document|doc|blank document|page)$", key("ctrl+n")),
    (r"^(?:insert|add|start|make)(?: a)? (?:bullet(?:ed|s)?|bullet ?point) list$", in_app({"word": "ctrl+shift+l", "docs": "ctrl+shift+8"})),
    (r"^(?:insert|add|start|make)(?: a)? (?:numbered|number) list$", in_app({"docs": "ctrl+shift+7"})),
    (r"^(?:indent|increase (?:the )?indent(?: of)?)(?: that| this| it)?$", in_app({"word": "ctrl+m", "docs": "ctrl+]"})),
    (r"^(?:align|justify) (?:it |that |this |the text )?left$", in_app({"word": "ctrl+l", "docs": "ctrl+shift+l"})),
    (r"^(?:align|justify) (?:it |that |this |the text )?right$", in_app({"word": "ctrl+r", "docs": "ctrl+shift+r"})),
    (r"^(?:check|run) (?:the )?spelling(?: and grammar)?$|^spell ?check(?: this| it)?$", in_app({"word": "f7"})),
    (r"^select (?:the |this )?(?:whole |entire )?line$", in_app({"any": "home, shift+end"})),
    (r"^(?:go|jump|move) to (?:the )?end of (?:the |this )?line$", key("end")),
    (r"^(?:go|jump|move) to (?:the )?(?:start|beginning) of (?:the |this )?line$", key("home")),
    (r"^copy (?:the |this )?(?:whole|entire) (?:document|page|thing|text|file)$|^copy everything$|^copy all(?: of it)?$", in_app({"any": "ctrl+a, ctrl+c"})),
    (r"^(?:stop|quit|shut up|be quiet|enough) (?:reading|talking|speaking)?(?: (?:it|that|out loud|aloud))?$|^stop reading(?: it| that)?(?: out loud| aloud)?$", hush),
    # ---- media without numbers
    (r"^(?:skip|jump|go) (?:ahead|forward)(?: a bit| a little)?$|^fast ?forward$", again("skip forward 10 seconds")),
    (r"^(?:rewind|go back a bit|skip back|jump back)(?: a bit| a little)?$", again("rewind 10 seconds")),
    # ---- Windows' own panels
    (r"^(?:open|show)(?: me)? (?:the |my )?clipboard(?: history)?$", key("win+v")),
    (r"^(?:open|show)(?: the)? (?:emoji|emoji keyboard|emoji picker|emoji panel)$|^(?:insert|add) an emoji$", key("win+.")),
    (r"^paste (?:the )?(?:last thing|what) i (?:just )?copied$", key("ctrl+v")),
    (r"^(?:open|show)(?: me)? (?:the |my )?notifications?(?: center| centre)?$|^what are my notifications$", key("win+n")),
    (r"^(?:open|show)(?: the)? quick settings$|^(?:open|show)(?: the)? action cent(?:er|re)$", key("win+a")),
    (r"^(?:switch|change) (?:the )?(?:keyboard|input) (?:language|layout)$", key("win+space")),
    # ---- what is this PC doing
    (r"^what(?:'s| is) (?:my|this pc'?s|this computer'?s|the) (?:ip|i p)(?: address)?\??$|^(?:show|tell) me my ip(?: address)?$", ip_address),
    (r"^how much (?:memory|ram)(?: is| do i have)?(?: free| left| available| in use)?\??$|^(?:check|show) (?:my )?(?:memory|ram)(?: use| usage)?$", memory),
    (r"^what(?:'s| is) (?:using|eating|hogging|taking) (?:up )?(?:all |most |the most )?(?:of )?(?:my |the )?(?:cpu|processor)\??$|^what(?:'s| is) (?:slowing|bogging) (?:down )?(?:my |this )?(?:pc|mac|computer)(?: down)?\??$", cpu_hogs),
    # ---- windows and desktop
    (r"^(?:make|turn)(?: this| the| that| my)?(?: window)? (?:bigger|full ?size|as big as it goes|fill the screen)$|^(?:fill|take up) the (?:whole )?screen$", again("maximize this window")),
    (r"^(?:make|turn)(?: this| the| that| my)?(?: window)? smaller$|^(?:un-?maximi[sz]e|shrink)(?: this| the| that)?(?: window)?$", again("restore this window")),
    (r"^(?:show|see)(?: me)?(?: all)?(?: of)?(?: my| the)?(?: open)? windows(?: i have open)?$|^what(?: windows)? (?:do i have|is) open$", key("win+tab")),
    (r"^(?:go|switch|flip|jump)(?: back)? to (?:the )?(?:last|previous|other) (?:window|app|program)$|^(?:the )?other window$", key("alt+tab")),
    (r"^save (?:it |this |the file )?as(?: a new file| a copy)?$", key("f12")),
    (r"^new paragraph$", key("enter", 2)),
    (r"^delete (?:that|this|the|the last|the previous) word$|^(?:scratch|remove) (?:that|the last) word$", key("ctrl+backspace")),
    (r"^(?:stop|end|finish) (?:typing|dictating|dictation)$|^dictation off$", not_dictating),
    (r"^(?:open|show)(?: me)? (?:my |the )?(?:most recent|latest|last|newest) (?:download|downloaded file|file i downloaded)$|^(?:open|show) what i (?:just )?downloaded$", newest_download),
    (r"^(?:open|show)(?: me)? (?:my |the )?recent(?:ly opened)? (?:files|documents|things)$|^what (?:files )?(?:did i|have i) (?:open|opened|use|used) (?:recently|lately)$", explore("shell:recent", "Here are your recent files.")),
    (r"^(?:open|show)(?: me)? (?:the |my )?(?:recycle|recycling) bin$|^(?:open|show)(?: me)? (?:the )?(?:trash|bin)$", explore("shell:RecycleBinFolder", "Here's the Recycle Bin.")),
    (r"^(?:what(?:'s| is) (?:the |today'?s )?date(?: today)?|what day is (?:it|today)|what(?:'s| is) today|today'?s date)\??$", say_date),
    (r"^(?:find|locate|where(?:'s| is)|show me where)(?: is)? (?:my|the) (?P<name>(?!(?:word|text|button|link|box|source code|code)\b)[\w '.-]{2,40}?)(?: file| document| doc)?(?: is| are)?$", find_named),
    (r"^(?:minimi[sz]e|hide) (?:everything|all(?: the| my)?(?: open)? windows|all)(?: and show(?: me)? (?:the |my )?desktop)?$|^show(?: me)? (?:the |my )?desktop$", key("win+d")),
    (r"^(?:open|launch|show|bring up|start) (?:the )?(?:windows )?settings(?: app)?$", key("win+i")),
    (r"^(?:open|launch|show|bring up|start) (?:the )?task manager$", key("ctrl+shift+escape")),
    (r"^(?:open|start|show)(?: the)? (?:snipping tool|screen ?snip)$|^(?:snip|clip) (?:the |my )?screen$", key("win+shift+s")),
    # ---- screen recordings: the screen, never the camera (screenrec.py)
    (r"^(?:start|begin|make|take|do|turn on)(?: a| the| my)?(?: new)? screen[- ]?record(?:ing)?(?: now)?$|^screen[- ]?record(?: this)?$"
     r"|^(?:start |begin )?record(?:ing)? (?:a video of |video of )?(?:the |my |this )?(?:whole |entire )?(?:screen|desktop|computer screen)(?: now| for me)?$"
     r"|^(?:start|begin) (?:a )?(?:video )?recording (?:of )?(?:the |my |this )?(?:whole |entire )?(?:screen|desktop)$"
     r"|^(?:make|take) (?:a )?(?:video )?recording of (?:the |my |this )?(?:whole |entire )?(?:screen|desktop)$"
     r"|^(?:capture|film) (?:the |my )?(?:whole |entire )?screen (?:as a |on |in )?video$", record_screen),
    (r"^(?:stop|end|finish|cancel|save|turn off)(?: the| my| this| that)?(?: screen[- ]?)?(?: video)? ?recording(?: (?:of )?(?:the |my )?screen)?(?: now)?$"
     r"|^stop recording (?:the |my )?(?:screen|desktop)$|^(?:i'?m|we'?re) done recording(?: the screen)?$", stop_recording),
    (r"^(?:am i|are you|is it|is bubbl|is bubble) (?:still )?recording (?:the |my )?screen\??$|^is (?:the |my )?screen (?:still )?being recorded\??$"
     r"|^is (?:the |a )?screen recording (?:still )?(?:on|going|running)\??$", recording_now),
    (r"^(?:open|show|play|watch)(?: me)? (?:my |the )?(?:last |latest |newest |most recent )?screen[- ]?recording$", open_recording),
    # ---- browser
    (r"^(?:slowly )?scroll (?:slowly )?(?P<d>down|up)(?: a (?:little )?(?:bit|little)| some| more| further| again| slowly)*" + _T + r"$", scroll),
    (r"^(?:slowly )?scroll (?:slowly )?(?:all the way |right )(?:back )?up" + _T + r"$|^(?:slowly )?scroll up(?: slowly)?(?: and keep (?:scrolling|going))?(?: all the way)? (?:un)?til (?:you (?:get|are) (?:to|at) )?the top.*$", key("ctrl+home")),
    (r"^(?:slowly )?scroll (?:slowly )?(?:all the way |right )down" + _T + r"$|^(?:slowly )?scroll down(?: slowly)?(?: and keep (?:scrolling|going))?(?: all the way)? (?:un)?til (?:you (?:get|are) (?:to|at) )?the (?:bottom|end).*$", key("ctrl+end")),
    (r"^(?:put|make|snap|move|set|fit|shrink)(?: this| the| that| it)?(?: browser| chrome| edge)?(?: window)?(?: to| on| onto| into| only| take up| fill| be| to be| so it(?:'s| is)(?: only)?)*(?: the)? (?P<side>left |right )?half(?: of)?(?: the| my)?(?: screen)?(?: on the (?P<side2>left|right))?$", half),
    (r"^(?:scroll|go)(?: all the way)?(?: back)?(?: up)? to (?:the )?(?:very )?(?:top|start|beginning)" + _T + r"$", key("ctrl+home")),
    (r"^(?:scroll|go)(?: all the way)?(?: down)? to (?:the )?(?:very )?(?:bottom|end)" + _T + r"$", key("ctrl+end")),
    (r"^(?:click|press|hit|tap) (?:the )?back(?: button| arrow)?" + _T + r"$|^go back(?: a page| one page)?" + _T + r"$", key("alt+left")),
    (r"^(?:click|press|hit|tap) (?:the )?forward(?: button| arrow)?" + _T + r"$|^go forward(?: a page)?" + _T + r"$", key("alt+right")),
    (r"^(?:re-?open|restore|bring back)(?: the| that| my)?(?: last| closed)*(?: tab)?(?: (?:that )?i (?:just )?closed)?$|^undo clos(?:e|ing)(?: the| that)? tab$", key("ctrl+shift+t")),
    (r"^(?:bookmark|favou?rite)(?: this| that| the)?(?: page| website| site| tab)?$|^add (?:this|it)(?: page| site)? to (?:my )?(?:bookmarks|favou?rites)$", key("ctrl+d")),
    (r"^(?:open|start|new)(?: an?| a new)? (?:incognito|private|in ?private)(?: browsing)?(?: window| tab| mode)?$", incognito),
    (r"^zoom (?P<d>in|out)(?: a (?:bit|little))?" + _T + r"$", zoom),
    (r"^(?:reset|normal|actual) (?:the )?zoom$|^zoom (?:back )?to (?:normal|100(?: percent)?)$", key("ctrl+0")),
    (r"^(?:find|look for)(?: the)?(?: word| words| text| phrase)? " + _Q + r" (?:in|on|within) (?:this|the|that)(?: web)? ?(?:page|document|doc|file|text|site|pdf)$"
     r"|^search (?:this|the) (?:page|document|doc|file) for " + _Q2 + r"$", find_text),
    (r"^(?:open )?find and replace$", key("ctrl+h")),
    (r"^(?:put|make|show|play)(?: this| the| that| it)?(?: youtube)?(?: video| movie)?(?: in| into| to)? full ?screen$|^(?:go |enter |exit |leave )?full ?screen(?: mode)?$", fullscreen),
    (r"^(?:skip|jump|go|fast ?forward)(?: forward| ahead)? (?P<sec>\d+) seconds?(?: forward| ahead)?$|^(?:skip back|jump back|go back|rewind)(?:ward)? (?P<sec2>\d+) seconds?$", media_seek),
    (r"^(?:turn (?:on|off)|show|hide|enable|disable|toggle)(?: the)? (?:closed )?(?:captions?|subtitles?|cc)$|^(?:captions?|subtitles?) (?:on|off)$", key("c")),
    (r"^search (?:my |the )?(?:inbox|mail|e-?mail|mailbox)(?: for)? " + _Q + r"$", inbox_search),
    # ---- text and clipboard
    (r"^(?:select|highlight) (?:all|everything|the (?:whole|entire) (?:document|page|text|thing))(?: of)?(?: the| this)?(?: text| of it)?(?: here| in here)?" + _T + r"$", key("ctrl+a")),
    (r"^copy(?: that| this| it| the selection| the selected text)?$", key("ctrl+c")),
    (r"^cut(?: that| this| it| them| the selection)?$", key("ctrl+x")),
    (r"^paste(?: it| that| this| them)?(?: in| here| there)?(?: what i (?:just )?copied)?(?: here)?$", key("ctrl+v")),
    (r"^undo(?: that| it| this)?(?: the)?(?: last)?(?: thing| action| change| step)?(?: i (?:just )?did)?$", key("ctrl+z")),
    (r"^undo (?:the )?last (?P<n>\d+|two|three|four|five) (?:things|actions|changes|steps)$", undo_many),
    (r"^redo(?: that| it)?$", key("ctrl+y")),
    (r"^save(?: this| the| it| that)?(?: file| document| doc| changes| the changes| work| my work)?$", key("ctrl+s")),
    (r"^(?:make (?:it|that|this) |turn (?:it|that|this) )?bold(?: it| that| this)?$|^bold (?:the selection|the selected text)$", key("ctrl+b")),
    (r"^(?:make (?:it|that|this) )?italic(?:s|ize)?(?: it| that| this)?$", key("ctrl+i")),
    (r"^(?:make (?:it|that|this) )?underlined?(?: it| that| this)?$", key("ctrl+u")),
    (r"^(?:center|centre)(?: it| that| this| the text)$", key("ctrl+e")),
    (r"^delete (?:the )?last word$", key("ctrl+backspace")),
    (r"^(?:press|hit|tap) (?P<k>enter|tab|escape|space|backspace|delete|up|down|left|right|page ?down|page ?up|home|end)(?: key)? (?P<n>twice|three times|four times|five times|\d+ times)$", press_many),
    # ---- files
    (r"^(?:create|make|add|new)(?: me)?(?: a| an)?(?: new)? (?:folder|directory)(?: (?:on|in|inside|under) (?P<place>" + _PLACE + r"|here|this folder))? (?:called|named|name it) (?P<name>.+)$"
     r"|^(?:create|make|add|new)(?: me)?(?: a| an)?(?: new)? text file (?:called|named) (?P<name2>.+?)(?: (?:on|in) (?P<place2>" + _PLACE + r"))?$", new_item),
    (r"^rename (?:this|that|it|the)(?: file| folder| one)?(?: to| as) (?P<name>.+)$", rename),
    (r"^search (?:my |the |this )?(?:computer|pc|files|c drive|hard drive|whole computer|laptop)(?: for)? " + _Q + r"$"
     r"|^find (?:the |a )?file(?: called| named)? " + _Q2 + r"(?: on (?:my |this )?(?:computer|pc))?$", search_pc),
    (r"^(?:open|show)(?: me)? (?:the |my )?(?:most recent|latest|last|newest) screen ?shot(?: i took)?$", recent_shot),
    (r"^empty (?:the |my )?(?:recycle|recycling) bin$|^empty (?:the )?(?:trash|bin)$", recycle),
    # ---- pointer
    (r"^(?P<kind>double[- ]click|right[- ]click|click)(?:(?: on)?(?: right)? (?:here|there|this|that|it|that folder|this folder|that file|this file|where (?:the|my) (?:pointer|mouse|cursor) is))?$", pointer),
    (r"^move (?:the |my )?(?:mouse|pointer|cursor) (?:to|into) (?:the )?(?P<v>top|bottom|upper|lower|middle|centre|center)?(?: ?(?P<h>left|right|middle|centre|center))?(?: hand)?(?: corner| edge| side| of the screen)*$", pointer_to),
    (r"^hover (?:over|on)(?: the)? (?P<what>.+)$", hover),
    (r"^(?:open|show|click(?: on)?|pull down|drop down)(?: up)? (?:the |my )?(?P<what>file|edit|view|insert|format|tools|help|window|options|image|layout|history|bookmarks|run|terminal|selection|go) menu$", open_menu),
    (r"^click (?:on |in )?(?:the )?search (?:bar|box|field)$", search_box),
    # ---- sound
    (r"^(?:turn|set|put|change|bring|lower|raise|drop)(?: the| my)? (?:system )?(?:volume|sound|audio)(?: up| down)?(?: to| at) (?P<pct>\d{1,3})(?: ?percent| ?%)?$|^volume(?: to)? (?P<pct2>\d{1,3})(?: ?percent| ?%)?$", volume_to),
    (r"^(?:lower|raise|turn (?:up|down)|reduce|decrease|increase|bump(?: up)?)(?: the| my)? (?:volume|sound|audio)(?: up| down)?(?: just)? (?:a (?:little|tiny|wee)(?: bit)?|a bit|slightly|a touch|a notch)$"
     r"|^(?:turn|make) (?:it|that|the (?:volume|sound)) (?:up|down|louder|quieter)(?: just)? (?:a (?:little|tiny)(?: bit)?|a bit|slightly)$", volume_nudge),
    (r"^(?:mute|unmute|silence)(?: the| my)?(?: system)? (?:audio|sound|volume|speakers?)$", key("volumemute")),
    (r"^(?:play|skip to)(?: the)? next (?:song|track|one|video)$|^next (?:song|track)$|^skip(?: this)?(?: song| track)$", key("nexttrack")),
    (r"^(?:play|go (?:back )?to)(?: the)? (?:previous|last) (?:song|track)$|^previous (?:song|track)$", key("prevtrack")),
    (r"^(?:pause|resume|play|stop)(?: the| this| my)?(?: youtube)? (?:video|music|song|movie|audio|podcast|playback)$", key("playpause")),
    # ---- settings pages: opened, with the switch lit up
    (r"^(?:turn|switch) (?:on|off) (?:the |my )?(?:" + _SET + r")$|^(?:enable|disable)(?: the| my)? (?:" + _SET + r")$|^(?:open|show|go to)(?: the| my)? (?:" + _SET + r")(?: settings)?$"
     r"|^check for (?:windows )?updates$|^(?:switch|change)(?: the| my)? (?:audio|sound) output(?: to .+)?$|^(?:switch|change|connect)(?: my)? wi-?fi(?: to .+)?$|^disconnect (?:from )?(?:my |the )?vpn$"
     r"|^run (?:a )?(?:quick |full )?(?:virus |security )?scan(?: (?:with|in|using) windows (?:security|defender))?$", settings_page),
    # ---- facts and small tools
    (r"^(?:check |tell me |what(?:'s| is) )?(?:how much )?(?:the |my )?battery(?: (?:level|life|percentage|charge))?(?: (?:is|do i have)(?: left)?| left| i have left)?\??$|^how much battery(?: do i have(?: left)?| is left)?\??$", battery),
    (r"^(?:check |tell me |what(?:'s| is) )?how much (?:free )?(?:space|storage|room)(?: is)?(?: left| free)?(?: is)?(?: there)? (?:on|in) (?:my |the )?(?P<d>[a-z])(?: drive|:)(?: has)?\??$|^how much (?:disk|free) space(?: do i have| is left)?\??$", disk),
    (r"^(?:check |tell me )?what(?:'s| is)? ?(?:the )?time(?: it)?(?: is)?(?: is it)?(?: right now)?(?: in (?P<city>[a-z .]+?))?\??$|^what time is it(?: in (?P<city2>[a-z .]+?))?\??$", time_in),
    (r"^(?:open (?:the )?calculator and )?(?:what(?:'s| is) )?(?P<op>multiply|add|subtract|divide|take) (?P<a>[\d,.]+) (?:by|and|to|from|with) (?P<b>[\d,.]+)\??$"
     r"|^(?:what(?:'s| is) |calculate )?(?P<a2>[\d,.]+) (?P<op2>times|multiplied by|plus|minus|divided by|over|x) (?P<b2>[\d,.]+)\??$", sums),
    (r"^(?:set|start|put on|give me)(?: a| an)? (?:(?P<n>" + _HOWMANY + r") ?(?P<unit>" + _UNIT + r") timer|timer for (?P<n2>" + _HOWMANY + r") ?(?P<unit2>" + _UNIT + r"))$", timer),
    # ---- power and force-closing: always asks
    (r"^(?:put|send)(?: the| my| this)? (?:pc|computer|laptop|machine)(?: to)? (?:sleep|to sleep)$|^(?:go to )?sleep(?: mode)?$|^sleep (?:the |my )?(?:pc|computer|laptop)$", power),
    (r"^(?:restart|reboot)(?: the| my| this)? (?:pc|computer|laptop|machine|windows)$", power),
    (r"^(?:shut ?down|power off|turn off)(?: the| my| this)? (?:pc|computer|laptop|machine|windows)$", power),
    (r"^(?:cancel|abort|call off)(?: the)? (?:restart|shut ?down)$", stop_power),
    (r"^(?:force (?:close|quit|stop)|kill|end task(?: on| for)?)(?: the)? (?P<app>.+?)(?: (?:app|process|task|program))?$", force_close),
    (r"^(?:(?:please |just |so |okay |ok |(?:can|could|would|will) you )*(?:tell me|show me|explain)(?: a (?:little|little bit|bit)| quickly)?(?: (?:more )?about)?(?: like)? )?what (?:(?:can|could|do|will) you|you (?:can|could|will)) (?:do|help (?:me )?with)(?: for me)?\??$"
     r"|^(?:tell me|talk) about (?:yourself|freefall|bubbl|bubble|what you do)$|^what are you(?: able to do| good at)?\??$|^how (?:can|do) (?:you|i) (?:help|use you)(?: me)?\??$|^(?:help|what can i (?:say|ask)(?: you)?)\??$", about_me),
    (r"^(?:switch|jump|flip|go)(?: over| back)? to (?:the |my )?(?P<app>[\w .+-]{2,30}?)(?: app| window)?$", switch_to),
    (r"^(?:take|grab|capture|snap)(?: a| me a)? (?:screen ?shot|screen capture|picture)(?: of (?:the |my )?(?:whole |entire |full )?(?:screen|desktop|display))$", again("take a screenshot")),
    (r"^print(?: out)?(?: this| the| it| that)?(?: document| page| file| doc)?$", printing),
    (r"^open (?:it|that|the (?:new )?(?:folder|file))(?: up)?$", open_made),
    # ---- starting something blank
    (r"^(?:open|launch|start) (?:microsoft )?(?P<app>word|excel|powerpoint|notepad) and (?:start|create|make|open)(?: a| an)?(?: new)?(?: blank| empty)? (?:document|doc|spreadsheet|workbook|presentation|deck|file|one|page)$", new_blank),
]]


def match(text):
    """The rule for this request, as (function, match), or None."""
    for rx, fn in RULES:
        m = rx.match(text)
        if m:
            return fn, m
    return None


def whole(text):
    if match(text) is not None:
        return True
    t = _TIMES.match(text)
    return bool(t and match(t.group("what")) and getattr(match(t.group("what"))[0], "keys", None))


_TIMES = re.compile(r"^(?P<what>.+?),? (?P<n>\d+|once|twice|two|three|four|five|six|seven|eight|nine|ten) (?:more )?times?$", re.I)
_WORDS = {"once": 1, "twice": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def handle(s, plain, command):
    """Carry out an everyday request. True if it was one (done, refused, or asked about); False to let the rest of Bubbl try."""
    hit = match(plain)
    t = _TIMES.match(plain) if not hit else None
    if t:                                               # "page down three times", "undo that twice": a key rule, pressed that many times
        again_hit = match(t.group("what"))
        if again_hit and getattr(again_hit[0], "keys", None):
            n = int(t.group("n")) if t.group("n").isdigit() else _WORDS[t.group("n").lower()]
            print(f"\n> {command}"); press(s, again_hit[0].keys, again_hit[0].times * n); return True
    if not hit:
        return False
    fn, m = hit
    print(f"\n> {command}")
    return fn(s, m) is not False
