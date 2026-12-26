"""See and click: working an app from its picture alone.

Some windows tell the computer nothing about what is in them: a remote desktop (Citrix, RDP), a game, a 3D tool. There Bubbl
reads the words off the screen with the text reader built into Windows, and clicks where the words are. Nothing here uses
an AI model and no picture leaves the PC.

survey() is "map this app" for such a window: it clicks the things that look like navigation (short labels along the top
and down the left), keeps a picture of every screen that turns up, and notes the column headings left to right.
"""
import os
import re
import time

import hands
import mapper
import ocr
import screen
from platforms import P


def _owner(x, y):
    """The top-level window that is really showing at this spot on screen."""
    if P.name != "win":
        return P.window_at(int(x), int(y))
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32; u.WindowFromPoint.restype = wintypes.HWND; u.GetAncestor.restype = wintypes.HWND
    h = u.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    return u.GetAncestor(h, 2) if h else None                # GA_ROOT


def grab(hwnd):
    from PIL import ImageGrab
    return P.screen_grab(bbox=screen._window_rect(hwnd), all_screens=True).convert("RGB")


def changed(a, b):
    """How much of the picture is different, 0 to 1 (compared small and in grey, so a blinking cursor does not count)."""
    from PIL import ImageChops
    if a is None or b is None or a.size != b.size:
        return 1.0
    d = ImageChops.difference(a.convert("L").resize((240, 150)), b.convert("L").resize((240, 150)))
    return sum(d.histogram()[28:]) / (240.0 * 150.0)


def settle(hwnd, tries=10):
    """Wait until the window stops changing, then return its picture."""
    last = grab(hwnd)
    for _ in range(tries):
        time.sleep(0.3)
        now = grab(hwnd)
        if changed(last, now) < 0.004:
            return now
        last = now
    return last


def phrases(hwnd):
    """The words on the window, grouped the way a person reads them: words close together are one label, a wide gap starts the
    next one. [{"text", "rect"}], top to bottom, left to right."""
    out = []
    for line in ocr.read_rect(screen._window_rect(hwnd), max_lines=400):
        words = line.get("words") or [(line["text"], line["rect"])]
        cur = []
        for text, r in words:
            if cur and r[0] - cur[-1][1][2] > 1.5 * max(8, r[3] - r[1]):       # a gap wider than the letters are tall: a new label
                out.append(cur); cur = []
            cur.append((text, r))
        if cur:
            out.append(cur)
    res = []
    for group in out:
        text = " ".join(t for t, _ in group).strip()
        if text:
            rect = (min(r[0] for _, r in group), min(r[1] for _, r in group), max(r[2] for _, r in group), max(r[3] for _, r in group))
            # Only words that are on this window itself. The picture is of the screen, so the taskbar, a pop-up or another
            # window lying over this one would otherwise be read as part of it, and clicked.
            if _owner((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2) == hwnd:
                res.append({"text": text, "rect": rect})
    res.sort(key=lambda p: (round(p["rect"][1] / 12.0), p["rect"][0]))
    return res


def elements(hwnd):
    """The same labels as controls Bubbl can be told to click: [{"id", "role": "ocr", "name", "rect", "value"}]."""
    return [{"id": i, "role": "ocr", "name": p["text"][:80], "rect": p["rect"], "value": ""} for i, p in enumerate(phrases(hwnd)[:300])]


def _label(text):
    words = text.split()
    return 1 <= len(words) <= 4 and 2 <= len(text) <= 30 and re.search(r"[A-Za-z]{2,}", text) and not mapper.SKIP.search(text) and not re.fullmatch(r"[\W\d_]+", text)


def columns(labels, box=None):
    """Column headings, left to right: the row with the most short labels side by side. box limits where to look."""
    rows = {}
    for p in labels:
        l, t, r, b = p["rect"]
        if box and not (box[0] <= (l + r) / 2 <= box[2] and box[1] <= (t + b) / 2 <= box[3]):
            continue
        if len(p["text"].split()) <= 4 and len(p["text"]) <= 28:
            rows.setdefault(round(((t + b) / 2) / 14.0), []).append(p)
    best = max(rows.values(), key=lambda row: (len(row), -row[0]["rect"][1]), default=[])
    return [p["text"] for p in sorted(best, key=lambda p: p["rect"][0])] if len(best) >= 3 else []


def survey(hwnd, out_dir, halt=lambda: False, say=lambda text: None, limit=60):
    """Walk a window that can only be seen. Returns (path to map.md, number of screens recorded)."""
    os.makedirs(out_dir, exist_ok=True)
    title = screen.window_title(hwnd); wl, wt, wr, wb = screen._window_rect(hwnd); W = wr - wl
    screens, pictures, count = [], [], [0]

    def record(path_names, img, labels, extra=None):
        count[0] += 1
        file = f"{count[0]:03d}_{mapper._safe('-'.join(path_names) or 'start')}.png"
        img.save(os.path.join(out_dir, file)); pictures.append(img)
        info = {"path": list(path_names), "picture": file, "tiles": [], "tabs": [], "columns": [], "entries": [], "buttons": []}
        info.update(extra or {}); screens.append(info)
        return info

    def press(p):
        if screen.foreground_window() != hwnd:
            screen.activate(hwnd); time.sleep(0.3)
        l, t, r, b = p["rect"]
        if _owner((l + r) // 2, (t + b) // 2) != hwnd:
            return False                                           # something else is over that spot now: never click through to it
        hands.glide_to((l + r) // 2, (t + b) // 2, 0.12); time.sleep(0.05); hands.click()
        return True

    def find(text, labels):
        return next((p for p in labels if p["text"] == text), None)

    def rows_of(labels, top, bottom=None):
        """Labels gathered into rows, top to bottom, between two heights. Only rows of words (numbers alone are data, not headings)."""
        rows = {}
        for p in labels:
            cy = (p["rect"][1] + p["rect"][3]) / 2
            if cy > top and (bottom is None or cy < bottom) and _label(p["text"]):
                rows.setdefault(round(cy / 16.0), []).append(p)
        return [sorted(r, key=lambda p: p["rect"][0]) for _, r in sorted(rows.items())]

    def same_words(a, b):
        return sorted(p["text"] for p in a) == sorted(p["text"] for p in b)

    start_img = settle(hwnd); start = phrases(hwnd); top = wt + 44
    rows = rows_of(start, top)
    nav = next((r for r in rows if len(r) >= 2), rows[0] if rows else [])            # the first row of labels under the title bar: the way round
    # A menu down the left side: three or more labels stacked there, each alone on its line (a label with neighbours to its right
    # is the start of a row of tabs or columns, not a menu entry).
    alone = [r[0] for r in rows if len(r) == 1 and r[0]["rect"][2] < wl + 0.17 * W and r[0] not in nav and r[0]["rect"][1] > (nav[0]["rect"][3] if nav else top)]
    side = alone if len(alone) >= 3 else []
    record([], start_img, start, {"tiles": [p["text"] for p in nav + side]})
    nav_bottom = max((p["rect"][3] for p in nav), default=top)
    for stop in nav + side:
        if halt() or count[0] >= limit:
            break
        now = phrases(hwnd); here = find(stop["text"], now)
        if here is None:
            hands.press("escape"); time.sleep(0.5); now = phrases(hwnd); here = find(stop["text"], now)      # something is in the way: step back once
            if here is None:
                continue
        before = grab(hwnd); say(stop["text"][:60])
        if not press(here):
            continue
        img = settle(hwnd)
        if screen.foreground_window() != hwnd:                   # it opened something of its own: picture it, close it, carry on
            hands.press("escape"); time.sleep(0.5); screen.activate(hwnd); time.sleep(0.3); continue
        if changed(before, img) < 0.012 and stop is not (nav + side)[0]:
            continue                                              # a label, not a link: nothing happened
        if any(changed(img, old) < 0.006 for old in pictures[1:]):
            continue                                              # the same screen as one already kept
        labels = phrases(hwnd); under = rows_of(labels, nav_bottom + 2) if stop in nav else rows_of(labels, top)
        under = [r for r in under if not any(p["text"] == q["text"] for p in r for q in side)] if stop in nav else under
        tabs = []
        if under and len(under[0]) >= 2:
            # Is the first row under the way round a row of tabs? Click its second label: tabs change what is shown, and
            # a column heading at most re-sorts the same words.
            probe = under[0][1]; b2 = grab(hwnd)
            if press(probe):
                i2 = settle(hwnd); l2 = phrases(hwnd)
                if changed(b2, i2) >= 0.008 and not same_words(labels, l2):
                    tabs = under[0]
                    back = find(tabs[0]["text"], l2)
                    if back: press(back); img = settle(hwnd); labels = phrases(hwnd)
                elif changed(b2, i2) >= 0.008:
                    press(find(probe["text"], l2) or probe); img = settle(hwnd); labels = phrases(hwnd)      # it re-sorted: put it back
        heads = rows_of(labels, (tabs[0]["rect"][3] if tabs else nav_bottom) + 2)
        heads = [r for r in heads if not tabs or r[0]["rect"][1] > tabs[0]["rect"][3]]
        cols = next(([p["text"] for p in r] for r in heads if len(r) >= 2), [])
        record([stop["text"]], img, labels, {"tabs": [p["text"] for p in tabs], "columns": [cols] if cols else []})
        for tab in tabs[1:]:
            if halt() or count[0] >= limit:
                break
            cur = find(tab["text"], phrases(hwnd))
            if cur is None or not press(cur):
                continue
            i2 = settle(hwnd)
            if any(changed(i2, old) < 0.006 for old in pictures[1:]):
                continue
            l2 = phrases(hwnd); h2 = [r for r in rows_of(l2, cur["rect"][3] + 2) if len(r) >= 2]
            say(f"{stop['text']} > {tab['text']}"[:60])
            record([stop["text"], tab["text"]], i2, l2, {"columns": [[p["text"] for p in h2[0]]] if h2 else []})
    return mapper.write(title, screens, out_dir, how="by sight (reading the picture)"), len(screens)
