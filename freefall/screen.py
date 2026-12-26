"""Reads what is on screen as structure, not pixels: the controls of a window, as the platform's accessibility layer
reports them (UI Automation on Windows: one cached FindAll per window, a single cross-process call instead of a
screenshot and a vision model). The platform reads; which window is meant and what is worth keeping is decided here.
"""
import time

from platforms import P

P.set_dpi_aware()                # rectangles in raw pixels
P.prepare_reading()

# UI Automation property ids, for the places that still talk to the Windows client directly (_client)
P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_OFFSCREEN, P_VALUE = 30001, 30003, 30005, 30010, 30019, 30022, 30045

MAX_ELEMENTS = 300


def _client():
    return P.ui_client()


def window_title(hwnd):
    return P.window_title(hwnd)


def _pid(hwnd):
    return P.window_pid(hwnd)


def _top_windows(minimised=False):
    return P.top_windows(minimised)  # top of the z-order first


TERMINALS = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow", "mintty", "VirtualConsoleClass",
             "com.apple.Terminal", "com.googlecode.iterm2", "dev.warp.Warp-Stable", "com.mitchellh.ghostty", "net.kovidgoyal.kitty",
             "org.alacritty", "io.alacritty", "com.github.wez.wezterm")      # a Mac's window "class" is its app's bundle id


def _class(hwnd):
    return P.window_class(hwnd)


def foreground_window(behind=False):
    """The window the person is working in. With behind=True (typed mode), a terminal in front is skipped,
    because that is just where the command was typed. Any other window in front is the target as it stands:
    guessing "the one behind" once sent keystrokes to the wrong app."""
    fg = P.foreground_window()
    in_terminal = behind and fg and _class(fg) in TERMINALS
    if fg and not in_terminal and not ours(window_title(fg)):
        return fg
    for hwnd in _top_windows():
        if hwnd != fg and window_title(hwnd) and not ours(window_title(hwnd)) and _class(hwnd) not in TERMINALS:
            return hwnd
    return fg


def under_mouse(x=None, y=None):
    """(rect, name) of the control under the mouse pointer, or (None, ""): "magnify this button", "point at this"."""
    try:
        if x is None:
            x, y = P.cursor_pos()
        hit = P.element_at(int(x), int(y))
        if not hit:
            return (x - 40, y - 20, x + 40, y + 20), ""
        (l, t, rr, b), name = hit
        if rr - l < 4 or b - t < 4 or (rr - l) * (b - t) > 1600 * 1000:       # nothing, or the whole window: just the spot under the pointer
            return (x - 40, y - 20, x + 40, y + 20), ""
        return (l, t, rr, b), str(name or "").strip()[:60]
    except Exception:
        return ((x - 40, y - 20, x + 40, y + 20), "") if x is not None else (None, "")


def ours(title):
    """Bubbl's own: its overlays, and the windows it builds (pages.py), which are never what "click Save" is about."""
    return title in OURS or title.endswith(" - Bubbl window")


def find_window(title_part):
    want = title_part.lower()
    for hwnd in _top_windows():
        if want in window_title(hwnd).lower():
            return hwnd
    for hwnd in _top_windows(minimised=True):          # a minimised one counts too (activating it brings it back)
        if want in window_title(hwnd).lower():
            return hwnd
    return None


OURS = ("Bubbl Bubble", "Bubbl Menu", "OKZoomerLive", "OK Zoomer Live Settings", "Bubbl Settings", "About Bubbl", "Program Manager", "Windows Input Experience", "Search", "Start",
        "ScreenRecorderWindow", "TargetScreenIndicatorWindow", "Click to Do", "Snipping Tool Overlay", "Bubbl Answer", "Bubbl Clips",
        "Bubbl Spotlight", "Bubbl Carrier", "Bubbl Annotations", "Bubbl Sticky Note", "Bubbl Timer", "Bubbl Stop Dictation", "Bubbl Link", "Bubbl Eye Target",
        "Bubbl Gaze", "Bubbl Close Answer", "Bubbl Choices", "Bubbl Skip Setup", "Bubbl microphone", "Bubbl needs your OK")    # overlays, never the target


def list_windows():
    """Titles of the windows a person would call 'open', front to back."""
    out = []
    for hwnd in _top_windows(minimised=True):      # a minimised app is still "open" to the person asking for it
        t = window_title(hwnd)
        if t and not ours(t) and t not in [x[1] for x in out]:
            out.append((hwnd, t))
    return out


def twins(hwnds):
    """These windows, and every other one with the same title from the same program (list_windows names each title once: five
    Finder windows on one folder are one there)."""
    same = {(_pid(h), window_title(h)) for h in hwnds}
    return list(hwnds) + [h for h in _top_windows(minimised=True) if h not in hwnds and (_pid(h), window_title(h)) in same]


BROWSERS = ("Google Chrome", "Microsoft Edge", "Mozilla Firefox", "Brave", "Opera", "Vivaldi") + ((" - Safari",) if P.name == "mac" else ())


def is_browser(hwnd):
    t = window_title(hwnd) if hwnd else ""
    return bool(t) and t.replace("\u200b", "").rstrip().endswith(BROWSERS)


def browser_window():
    """The web browser nearest the front, or None."""
    return next((hwnd for hwnd, _ in list_windows() if is_browser(hwnd)), None)


def raise_browser(before, wait=6.0):
    """After a page was sent to the browser: find the window it landed in and bring it to the front. A browser that was
    behind something (or minimised) opens the tab where nobody can see it otherwise. `before` is {hwnd: title} from just
    before the page was opened: the window that is new, or whose title changed, is the one."""
    import time
    end = time.time() + wait; hit = None
    while time.time() < end and hit is None:
        time.sleep(0.25)
        for hwnd, title in list_windows():
            if is_browser(hwnd) and before.get(hwnd) != title:
                hit = hwnd; break
    hit = hit or browser_window()                  # same title as before (the same page again): the front-most browser
    if hit:
        activate(hit)
    return hit


# Names the speech recogniser gets wrong. Only tried when nothing on screen matches what it wrote.
HEARD_AS = {"clod": "claude", "cloud": "claude", "claud": "claude", "clawed": "claude", "clawd": "claude", "clode": "claude", "klaud": "claude", "cloth": "claude",
            "crome": "chrome", "krome": "chrome", "prep code": "brepcode", "brep code": "brepcode", "breb code": "brepcode", "rep code": "brepcode", "bread code": "brepcode", "prepcode": "brepcode", "note pad": "notepad", "out look": "outlook", "bamboo": "bambu", "bamboo studio": "bambu studio"}


def match_window(name):
    """The open window someone means by a spoken name ('claude', 'chrome', 'notepad'), or None."""
    want = "".join(ch for ch in name.lower() if ch.isalnum() or ch == " ").strip()
    hit = _match_window(want)
    if hit is None and want in HEARD_AS:
        hit = _match_window(HEARD_AS[want])
    return hit


def _bones(word):
    """A word boiled down to how it sounds: "claude", "clod", "cloud" and "declod" all come out much alike."""
    w = "".join(ch for ch in word.lower() if ch.isalpha())
    for a, b in (("ph", "f"), ("ck", "k"), ("qu", "k"), ("q", "k"), ("c", "k"), ("z", "s"), ("x", "ks"), ("w", "")):
        w = w.replace(a, b)
    out = ""
    for ch in w:
        if ch not in "aeiouyh" and (not out or out[-1] != ch):
            out += ch
    return out


def guess_window(spoken):
    """The open window a mangled name most likely meant ("Declod", "quad", "the cloud prompt" -> Claude), or None.
    Each word said is compared, by sound, with the first word of every open window's title."""
    import difflib
    said = [w for w in "".join(ch if ch.isalnum() else " " for ch in spoken.lower()).split() if len(w) >= 3]
    best, top, second = None, 0.0, 0.0
    for hwnd, title in list_windows():
        words = "".join(ch if ch.isalnum() else " " for ch in title.lower()).split()
        names = {w for w in (words[:1] + words[-1:]) if len(w) >= 4}          # "Claude", or the "Chrome" in "... - Google Chrome"
        score = 0.0
        for name in names:
            nb = _bones(name)
            for w in said:
                wb = _bones(w)
                if len(nb) < 2 or len(wb) < 2:
                    continue
                s = max(difflib.SequenceMatcher(None, w, name).ratio(), difflib.SequenceMatcher(None, wb, nb).ratio() * 0.95, 0.86 if (len(nb) >= 3 and nb in wb) else 0.0)
                score = max(score, s)
        if score > top:
            best, top, second = hwnd, score, top
        elif score > second:
            second = score
    return best if top >= 0.72 and top - second >= 0.04 else None


def _match_window(want):
    return window_score(want)[0]


def window_score(want):
    """(window, how well its title fits the name: 1 exact, 0.9 a whole word, down to 0.6 for just the first word, 0 none)."""
    want = "".join(ch for ch in want.lower() if ch.isalnum() or ch == " ").strip()
    if len(want) < 2:
        return None, 0.0
    best, score = None, 0.0
    for hwnd, title in list_windows():
        t = title.lower(); words = "".join(ch if ch.isalnum() else " " for ch in t).split()
        app = P.window_app(hwnd).lower()                       # a Mac: System Settings' window is titled with its page
        if t == want: s = 1.0
        elif app and app == want: s = 0.95
        elif want in words: s = 0.9 - 0.001 * len(words)      # a whole word of the title; shorter titles win ties
        elif app and want in app.split(): s = 0.85            # "code" for Visual Studio Code, "davinci" for DaVinci Resolve
        elif t.startswith(want) or t.endswith(want): s = 0.8
        elif len(want) >= 4 and want in t: s = 0.7
        elif len(want.split()[0]) >= 4 and want.split()[0] in words: s = 0.6     # "claude code" still finds the window titled "Claude"
        else: s = 0.0
        if s > score:
            best, score = hwnd, s
    return best, score


def activate(hwnd):
    """Bring a window to the front. True if it got there."""
    return P.activate(hwnd)


def bring_here(hwnd, force=False):
    """Make sure a window is actually on a screen the person can see. force=True moves it to the screen the mouse
    is on even if it was fine where it was ("bring Chrome here"). Returns True if it had to move."""
    if P.is_minimised(hwnd):
        P.show_window(hwnd, "restore")
    here = P.monitor_at(*P.cursor_pos())                               # nearest monitor to the mouse
    wl, wt, wr, wb = P.work_area(here) or (0, 0, 0, 0)
    l, t, r, b = _window_rect(hwnd)
    seen = max(0, min(r, wr) - max(l, wl)) * max(0, min(b, wb) - max(t, wt))       # how much of it is on this screen
    elsewhere = P.monitor_of(hwnd) != here
    lost = seen < 0.25 * max(1, (r - l) * (b - t)) and P.monitor_of(hwnd, nearest=False) is None   # off every screen
    if not (lost or (force and (elsewhere or seen < 0.6 * max(1, (r - l) * (b - t))))):
        return False
    was_max = P.is_maximised(hwnd)
    if was_max:
        P.show_window(hwnd, "restore")
        l, t, r, b = _window_rect(hwnd)
    w, h = min(r - l, wr - wl), min(b - t, wb - wt)
    P.move_window(hwnd, wl + (wr - wl - w) // 2, wt + (wb - wt - h) // 2, w, h)   # centred on this screen
    if was_max:
        P.show_window(hwnd, "maximize")
    return True


RECENTLY_CLOSED = []          # (time, title, was a browser) for "open that back up": newest last, a handful kept


def still_open(hwnd):
    return bool(hwnd) and P.is_window(hwnd)


def window_action(hwnd, what):
    """minimize / maximize / restore / close a window."""
    if what == "close":
        RECENTLY_CLOSED.append((time.time(), window_title(hwnd), is_browser(hwnd))); del RECENTLY_CLOSED[:-8]
        P.close_window(hwnd)                       # as its own close button: the app still gets to ask about unsaved work
    else:
        P.show_window(hwnd, what)


def main_textbox(elements):
    """Where typing should go in an app: the box named like a message field, else the biggest text field."""
    boxes = [e for e in elements if e["role"] == "edit"] or [e for e in elements if e["role"] == "document" and e["name"]]
    if not boxes:
        return None
    # A browser's own address bar is never where a message goes: the page's box is.
    page = [e for e in boxes if not any(w in e["name"].lower() for w in ("address and search bar", "address bar", "search or enter", "search tabs", "url"))] or boxes
    for words in (("message body", "prompt", "message", "reply", "chat", "write", "compose", "how can i help"), ("ask", "type"), ("search",)):      # a box named for writing beats one named for asking, which beats one for searching
        for e in page:
            if any(w in e["name"].lower() for w in words):
                return e
    return max(page, key=lambda e: (e["rect"][2] - e["rect"][0]) * (e["rect"][3] - e["rect"][1]))


def off_screen(rect):
    """Is any of this rectangle (raw pixels) outside the work area of the screen it is mostly on?"""
    l, t, r, b = rect
    work = P.work_area(P.monitor_at((l + r) // 2, (t + b) // 2))                     # the nearest screen
    if not work:
        return False
    wl, wt, wr, wb = work
    return l < wl or t < wt or r > wr or b > wb


def into_view(hwnd):
    """Slide a window that hangs off its screen back onto it (keeping its size if it fits). True if it moved."""
    l, t, r, b = _window_rect(hwnd)
    work = P.work_area(P.monitor_of(hwnd))
    if not work:
        return False
    wl, wt, wr, wb = work
    w, h = min(r - l, wr - wl), min(b - t, wb - wt)
    x, y = max(wl, min(l, wr - w)), max(wt, min(t, wb - h))
    if (x, y, w, h) == (l, t, r - l, b - t):
        return False
    P.move_window(hwnd, x, y, w, h)                                       # no z-order change, no activation
    import hands
    hands.ACTS[0] += 1                                                    # everything read from it before has moved: read it afresh
    return True


def _window_rect(hwnd):
    return P.window_rect(hwnd)


def _read_one(hwnd, out, seen, rich=False):
    room = MAX_ELEMENTS - len(out); texts = sum(1 for e in out if e["role"] == "text")
    if room <= 0:
        return
    got = P.controls(hwnd, rich, seen, texts)
    if len(got) > room:
        got = _most_useful(got, room, _focus_box(hwnd))
    for e in got:
        e["id"] = len(out); out.append(e)


def _focus_box(hwnd):
    """The panel the keyboard is in, when that is a part of the window and not the whole of it: a compose box, a dialog, a side
    panel. (l, t, r, b), or None."""
    try:
        if foreground_window() != hwnd:
            return None                                         # the keyboard is in some other window
        return P.focus_box(hwnd)
    except Exception:
        return None


ROWS = ("dataitem", "listitem", "row", "cell", "treeitem", "text")


def _most_useful(els, room, box):
    """Too many controls to keep them all (an inbox, a long feed): keep the ones a person would be asking about. First whatever
    is in the panel that has the keyboard (the message being written), then the page's own buttons, boxes, tabs and links, and
    only then the rows of a long list, top to bottom. The order on screen is kept."""
    seen = {}
    for e in els:
        seen[e["name"]] = seen.get(e["name"], 0) + 1
    def rank(e):
        l, t, r, b = e["rect"]; cx, cy = (l + r) / 2, (t + b) / 2
        if box and box[0] <= cx <= box[2] and box[1] <= cy <= box[3]: return 0
        if e["role"] in ("edit", "combobox"): return 1
        if e["role"] in ROWS or seen[e["name"]] >= 4: return 3          # a row, or the same small button on every row ("Not starred")
        return 2
    order = sorted(range(len(els)), key=lambda i: (rank(els[i]), i))[:room]
    return [els[i] for i in sorted(order)]


def _read_window(hwnd):
    """The controls of one window, by itself."""
    out, seen = [], set()
    _read_one(hwnd, out, seen, False)
    return out


def popups(hwnd):
    """Other windows the same program has open over this one: dialogs, prompts, "what's new" boxes. [(handle, title)]"""
    pid = _pid(hwnd); order = _top_windows(); ml, mt, mr, mb = _window_rect(hwnd); out = []
    mine = order.index(hwnd) if hwnd in order else len(order)
    for i, h in enumerate(order):
        if h == hwnd or _pid(h) != pid:
            continue
        l, t, r, b = _window_rect(h)
        if r - l < 60 or b - t < 40:
            continue
        owned = P.window_owner(h) == hwnd                                            # a dialog this very window put up
        dialog = P.is_dialog(h)
        # Otherwise it only counts if it sits in front of the window, inside it, and is clearly smaller: a second document
        # window, a slide show, or a tool palette of the same program is not a pop-up, and must never be "dismissed".
        small_on_top = i < mine and (r - l) * (b - t) < 0.5 * max(1, (mr - ml) * (mb - mt)) and ml <= (l + r) / 2 <= mr and mt <= (t + b) / 2 <= mb
        if owned or dialog or small_on_top:
            out.append((h, window_title(h)))
    return out[:4]


VISION = False            # see-and-click mode: ignore what apps say about themselves and work from the picture alone


def sees_nothing(elements):
    """True when a window has told Windows next to nothing about what is in it (a remote desktop, a canvas)."""
    return sum(1 for e in elements if e["role"] != "ocr" and e["name"].strip().lower() not in ("minimize", "maximize", "close", "restore", "system")) < 8


_WARM = {}          # hwnd -> (when, actions so far, controls): the window read ahead, while the person was still talking
_WARMING = {}       # hwnd -> Event, set when a read ahead of time has finished
WARM_FOR = 6.0      # seconds a reading stays good, if Bubbl has pressed nothing since

def _fresh(hwnd):
    import hands
    w = _WARM.get(hwnd)
    if w and time.time() - w[0] < WARM_FOR and w[1] == hands.ACTS[0] and foreground_window() == hwnd:
        return w[2]
    return None

def warm(hwnd=None):
    """Read the window in front now, in the background, so the request that is being spoken finds it already read.
    Nothing leaves the PC: this is the same reading every request starts with, done a second or two sooner."""
    import threading
    hwnd = hwnd or foreground_window()
    if not hwnd or hwnd in _WARMING or _fresh(hwnd) is not None:
        return
    done = threading.Event(); _WARMING[hwnd] = done
    def go():
        import hands
        P.thread_init()
        try:
            acts = hands.ACTS[0]; got = _read(hwnd, False)
            _WARM[hwnd] = (time.time(), acts, got)
        except Exception:
            pass
        finally:
            done.set(); _WARMING.pop(hwnd, None)
    threading.Thread(target=go, daemon=True).start()

def read(hwnd, rich=False):
    """Controls of the window plus any popup (menu, dropdown, dialog) its process has open.
    rich=True also returns the readable text on the page, for questions like "what chats are open"."""
    if not rich and not VISION:
        busy = _WARMING.get(hwnd)
        if busy is not None:
            busy.wait(4.0)                                   # it is being read right now: wait for that rather than read it twice
        got = _fresh(hwnd)
        if got is not None:
            return [dict(e) for e in got]
    out = _read(hwnd, rich)
    if not rich and not VISION:
        import hands
        _WARM[hwnd] = (time.time(), hands.ACTS[0], out)
    return out

def _read(hwnd, rich=False):
    if VISION:
        import vision
        return vision.elements(hwnd)
    out, seen = [], set()
    pid = _pid(hwnd)
    ml, mt, mr, mb = _window_rect(hwnd); area = max(1, (mr - ml) * (mb - mt)); popups = []
    for h in _top_windows():
        if h == hwnd or _pid(h) != pid:
            continue
        l, t, r, b = _window_rect(h); mine = P.window_owner(h) == hwnd          # something this window put up
        apart = bool(window_title(h)) and not mine and ((r - l) * (b - t) > 0.35 * area or r <= ml or l >= mr or b <= mt or t >= mb)
        if not apart:              # another whole window of the same program (a second browser window, a second document) is not part of this one
            popups.append(h)
    popups = popups[:4]
    for h in popups + [hwnd]:  # popups first: an open menu is what the next command is about
        _read_one(h, out, seen, rich)
    if not rich and sees_nothing(out):
        # Nothing to go on (a remote desktop, a drawn interface): read the picture, so "click Orders" still has something to click.
        # The few real controls stay, first: a small window with a text box and a handful of buttons is still typed into
        # (2026-12-20: the Bubbl Demo stage's text box was lost, "I can't see anywhere to type").
        try:
            import vision
            have = {e["name"].strip().lower() for e in out}
            for e in vision.elements(hwnd):
                if e["name"].strip().lower() not in have:
                    e["id"] = len(out); out.append(e)
        except Exception:
            pass
    if rich and sum(1 for e in out if e["role"] != "button") < 25:
        # The app tells Windows very little about itself (3D tools, slicers, canvases): read the pixels instead.
        try:
            import ocr
            have = {e["name"].lower() for e in out}
            for line in ocr.read_rect(_window_rect(hwnd)):
                if line["text"].lower() not in have and len(out) < MAX_ELEMENTS + 160:
                    out.append({"id": len(out), "role": "ocr", "name": line["text"][:200], "rect": line["rect"], "value": ""})
        except Exception:
            pass
    return out


def focused_text(limit=3000):
    """The words in whatever has the keyboard right now (a message box, a document), for reading back. Never a password."""
    try:
        return P.focused_text(limit)
    except Exception:
        return ""


def as_text(elements):
    lines = []
    for e in elements:
        l, t, r, b = e["rect"]
        extra = f' value="{e["value"]}"' if e["value"] else ""
        lines.append(f'{e["id"]} {e["role"]} "{e["name"]}"{extra} at ({(l + r) // 2},{(t + b) // 2})')
    return "\n".join(lines)
