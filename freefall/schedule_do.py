"""Carrying out a job that was set for later, on the screen: a chat message, an email with a file, and telling when an export is done.

Everything here checks before it acts, and stops with a question (Hold) when the screen is not what was agreed to: another
person's chat, a changed email, words already in the box, a locked screen. It never picks somebody with a similar name, and
Send is pressed once at most. It reads through screen.py and acts through hands.py, so it is the same on Windows and the Mac.
"""
import os
import re
import sys
import time

import hands
import mailfields
import screen
import zoomer

SLEEP = [time.sleep]            # the tests run these on a sped-up clock
CLOCK = [time.time]
TICK = [time.monotonic]


class Hold(Exception):
    """Not as agreed: ask, and leave it. `ask` is said out loud. `go`: what a yes changes (a dict merged into the job), or None
    when a yes means "look again, with every check"."""
    def __init__(self, ask, why="", go=None):
        super().__init__(ask); self.ask, self.why, self.go = ask, why or ask, go


class Stopped(Exception):
    """The person said stop, or took the mouse."""


# ---------------------------------------------------------------- the computer: locked, and is someone using it
def locked():
    """Is the screen locked (or the sign-in screen up)? Nothing can be clicked then. False when it can't be told."""
    if os.environ.get("BUBBL_PLATFORM") == "fake":
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            u = ctypes.windll.user32; u.OpenInputDesktop.restype = ctypes.c_void_p
            h = u.OpenInputDesktop(0, False, 0x0100)              # the lock screen is a desktop of its own that no app may open
            if not h:
                return True
            u.CloseDesktop(ctypes.c_void_p(h))
            return screen.window_title(u.GetForegroundWindow()) == "Windows Default Lock Screen"
        if sys.platform == "darwin":
            import subprocess
            out = subprocess.run(["ioreg", "-n", "Root", "-d1", "-w0"], capture_output=True, text=True, timeout=4).stdout
            return bool(re.search(r'"?CGSSessionScreenIsLocked"?\s*=\s*(?:Yes|1|true)', out, re.I))
    except Exception:
        pass
    return False


def hands_off(quiet=1.5):
    """True when nobody is typing or moving the mouse just now."""
    import freefall as ff
    try:
        return ff.idle_seconds() >= quiet
    except Exception:
        pass
    x, y = hands.cursor(); SLEEP[0](quiet)
    return hands.cursor() == (x, y)


def check(st):
    if st.stopped():
        raise Stopped("voice")


def pause(st, seconds):
    end = TICK[0]() + seconds
    while TICK[0]() < end:
        check(st); SLEEP[0](min(0.1, seconds))


def tap(st, rect, label):
    """Click the middle of rect: the lens lands on it first, and stop or a grab of the mouse calls it off."""
    check(st)
    l, t, r, b = rect; cx, cy = (l + r) // 2, (t + b) // 2
    zoomer.focus(rect=rect, label=label[:60], hold=3.0)
    hands.glide_to(cx, cy); zoomer.lens_on(rect)
    end = TICK[0]() + 0.4
    while TICK[0]() < end:
        SLEEP[0](0.03); check(st)
        x, y = hands.cursor()
        if abs(x - cx) + abs(y - cy) > 20:
            raise Stopped("mouse")
    hands.click(); SLEEP[0](0.15)


# ---------------------------------------------------------------- names
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_STATUS = re.compile(r"(?:\s*[,(\[\u2022\u00b7|:-]\s*|\s+)(?:active(?: now| [\w ]*ago)?|online|offline|away|busy|available|in a (?:call|meeting)|do not disturb|last seen.*|typing.*|dm|direct message|"
                     r"you|mobile|pinned|muted|external|unread|has a status.*)\s*[)\]]?$", re.I)
_ROWLEAD = re.compile(r"^(?:\(?\d+\)?\s+(?:unread|new)?\s*(?:messages?)?\s*(?:from|in)?\s*|(?:unread|new|pinned|muted)\s+|(?:chat|conversation|direct message|dm|messages?|thread|open chat)\s+(?:with|from)\s+)+", re.I)
ROW_ROLES = ("listitem", "treeitem", "dataitem", "row", "cell", "link", "button", "tab", "option", "menuitem", "item")


def plain(name):
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", name or "").replace("\u00a0", " ")).strip()


def same(a, b):
    return bool(a) and plain(a).casefold() == plain(b).casefold()


def same_person(label, name):
    """Is this label exactly that person (a status like "Active now" after it is fine)? "Miriam Chen" is not "Miriam Lopez", and
    "Miriam Lopez, Dana" is a group."""
    a = plain(label)
    for _ in range(3):
        if same(a, name):
            return True
        b = _STATUS.sub("", a).strip()
        if b == a:
            return False
        a = b
    return same(a, name)


def is_group(label, name):
    """The person and somebody else in one label: "Miriam Lopez, Dana Reed", "Miriam Lopez and 2 others", "Miriam Lopez & Sam"."""
    a = plain(label)
    m = re.match(re.escape(plain(name)) + r"\s*(?:,|&|\+|and\b)\s*(.+)$", a, re.I) or re.match(r"(.+?)\s*(?:,|&|\+|\band)\s*" + re.escape(plain(name)) + r"$", a, re.I)
    if not m:
        return False
    other = m.group(1).strip()
    return len(a) < 90 and not _STATUS.search(", " + other) and bool(re.match(r"\d+\b|[A-Z\u00c0-\u00de][\w'-]*(?: [A-Z\u00c0-\u00de][\w'-]*){0,2}(?:$|\s*(?:,|&|and\b))", other))


def starts_with(name, who):
    a, b = plain(name).casefold().split(), plain(who).casefold().split()
    return bool(b) and a[:len(b)] == b


def row_person(label, who):
    """The person a row of a chat list is about, from what it says ("Miriam Lopez, See you there, 2:14 PM"), when the name
    begins with `who`; else ''."""
    a = _ROWLEAD.sub("", plain(label))
    if not starts_with(re.split(r"[,;:(\u2022\u00b7|]", a)[0], who):
        return ""
    a = re.split(r"\s*(?:[,;:(\u2022\u00b7|\u2013\u2014]|\s-\s|\d)", a)[0].strip()
    out = []
    for i, w in enumerate(a.split()):
        if i >= len(who.split()) and not (w[:1].isupper() or w.lower() in ("de", "da", "van", "von", "der", "la", "bin", "al")):
            break
        out.append(w)
    return " ".join(out[:4])


def rows_like(els, who):
    """[(name, element)] for the people in a window whose name begins with `who`. A label that is only a name beats a guess at
    where the name ends in a longer row; both are kept when they are different people."""
    pure, rows = [], []
    for e in els:
        if e["role"] in ("edit", "document", "combobox"):
            continue
        n = plain(e["name"])
        if not n or len(n) > 400:
            continue
        got = row_person(n, who)
        if not got:
            continue
        core = _ROWLEAD.sub("", n)
        (pure if same_person(core, got) and len(got.split()) <= 4 else rows).append((got, e))
    names = [p for p, _ in pure]
    out = list(pure)
    for got, e in rows:
        full = next((n for n in names if starts_with(got, n)), None)
        out.append((full or got, e))
    return out


def inside(a, b):
    """Is rectangle a in rectangle b?"""
    return a[0] >= b[0] - 2 and a[1] >= b[1] - 2 and a[2] <= b[2] + 2 and a[3] <= b[3] + 2


# ---------------------------------------------------------------- chats
CHAT_APPS = (("WhatsApp", r"whats ?app"), ("Messenger", r"messenger"), ("Slack", r"\bslack\b"), ("Microsoft Teams", r"\bteams\b"), ("Discord", r"\bdiscord\b"), ("Telegram", r"\btelegram\b"),
             ("Signal", r"\bsignal\b"), ("Google Chat", r"google chat|\bchat - google\b"), ("Instagram", r"\binstagram\b"), ("LinkedIn", r"\blinkedin\b"), ("Skype", r"\bskype\b"),
             ("Messages", r"\b(?:i?messages)\b"), ("Zoom", r"\bzoom\b"))


def app_of(title):
    """What to call the app behind a window: "WhatsApp" for a WhatsApp tab in Chrome, else the last part of its title."""
    t = plain(title)
    for name, rx in CHAT_APPS:
        if re.search(rx, t, re.I):
            return name
    parts = [p.strip() for p in re.split(r"\s+[-|\u2013\u2014]\s+", t) if p.strip()]
    return parts[-1][:40] if parts else t[:40]


def chat_windows(app=""):
    """Open windows that hold chats, front first: the app named, or every chat app that is open plus the window in front."""
    wins = screen.list_windows()
    if app:
        rx = next((r for n, r in CHAT_APPS if re.search(r, app, re.I)), re.escape(app))
        return [(h, t) for h, t in wins if re.search(rx, t, re.I)]
    import freefall as ff
    front = screen.foreground_window(); known = lambda t: any(re.search(r, t, re.I) for _, r in CHAT_APPS)
    out = []
    for h, t in wins:
        if known(t):
            out.append((h, t))
        elif h == front and not ff.MAIL_WINDOWS.search(t):            # another app in front counts only when it has a message box
            box = chat_box(screen.read(h, rich=True))
            if box and re.search(r"\b(?:message|chat|reply)\b", box["name"], re.I): out.append((h, t))
    return sorted(out, key=lambda x: x[0] != front)[:6]


def chat_box(els):
    """The message box of a chat, or None. Never a search box."""
    good = [e for e in els if e["role"] in ("edit", "document") and not re.search(r"\b(?:search|find|filter|address|url)\b", e["name"], re.I)]
    return screen.main_textbox(good) if good else None


_BOXNAME = re.compile(r"^(?:type(?: (?:a )?message)?|send (?:a )?message|write (?:a )?message|message|write|reply|chat|text)(?: to| with)?\s+[@#]?(?P<who>.+?)[\s.\u2026]*$", re.I)
_NOT_WHO = re.compile(r"^(?:(?:a|an|the|your|my|new|text|chat|in)\b\s*)*(?:(?:message|reply|comment|body|box|here|input|field|text|something|compose|editor|thread|anything|sms)\b.*|\W.*|)$", re.I)


def open_chat(els, title, name, box=None):
    """Whose chat is open? ("yes" | "group" | "other" | "unknown", what was seen). The message box's own name decides when it
    names someone, then the window title, then the heading over the messages."""
    box = box or chat_box(els)
    if box:
        m = _BOXNAME.match(plain(box["name"]))
        who = m.group("who") if m else ""
        if who and not _NOT_WHO.match(who):
            return ("yes" if same_person(who, name) else "group" if is_group(who, name) else "other"), who
    seen = ""
    segs = [s for s in re.split(r"\s+[-|\u2013\u2014\u2022\u00b7]\s+|\s*\|\s*", re.sub(r"^\(\d+\)\s*", "", plain(title))) if s]
    for s in segs:
        if is_group(s, name):
            return "group", s
    if any(same_person(s, name) for s in segs):
        return "yes", name
    if box:
        l, t, r, b = box["rect"]
        tops = [e for e in els if e["role"] in ("text", "heading", "header", "button", "link", "group", "ocr") and e["rect"][3] <= t and e["rect"][2] > l and e["rect"][0] >= l - 90 and e["rect"][0] < r]
        if tops:
            y0 = min(e["rect"][1] for e in tops)
            tops = [e for e in tops if e["rect"][1] <= y0 + max(90, 0.16 * (t - y0))]          # the strip over the messages, not the messages
            for e in tops:
                if is_group(e["name"], name):
                    return "group", plain(e["name"])
            if any(same_person(e["name"], name) for e in tops):
                return "yes", name
            seen = next((plain(e["name"]) for e in sorted(tops, key=lambda e: (e["rect"][1], e["rect"][0])) if 1 < len(plain(e["name"])) < 40), "")
    return ("other" if seen else "unknown"), seen


def in_messages(e, box):
    """Is this one of the messages of the open chat (which can mention anybody), rather than the list or the heading?"""
    if not box or e["role"] not in ("text", "ocr", "group", "listitem", "dataitem"):
        return False
    l, t, r, b = box["rect"]
    return e["rect"][0] >= l - 24 and e["rect"][3] <= t + 4 and e["rect"][1] > 0.25 * t


def box_text(hwnd, box):
    """What is typed in the message box now ("" for its own hint), or None when it can't be read."""
    v = plain(box.get("value", ""))
    hint = {plain(box["name"]).casefold(), "type a message", "message", "aa", "write a message...", ""}
    if v:
        return "" if v.casefold() in hint else v
    try:
        if screen.foreground_window() == hwnd:
            t = plain(screen.focused_text())
            if t:
                return "" if t.casefold() in hint else t
    except Exception:
        pass
    return "" if "value" in box else None


def norm_text(t):
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", t or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')).strip()


def bring(st, hwnd, app):
    """The window in front, or a Hold."""
    screen.bring_here(hwnd); screen.activate(hwnd); SLEEP[0](0.4)
    if screen.foreground_window() != hwnd:
        SLEEP[0](0.6); screen.activate(hwnd); SLEEP[0](0.4)
    if screen.foreground_window() != hwnd:
        raise Hold(f"I couldn't bring {app} to the front. Click on it, then say go ahead.")


def send_button(els, box):
    """The one button that sends this message: named exactly Send, the nearest to the box. Never Send later or Send a file."""
    hit = [e for e in els if e["role"] in ("button", "splitbutton") and re.fullmatch(r"(?:send|send message|send now|send \(.{1,20}\)|press enter to send)", plain(e["name"]), re.I)]
    if not hit:
        return None
    l, t, r, b = box["rect"]
    return min(hit, key=lambda e: abs(e["rect"][1] - t) + abs(e["rect"][0] - r))


def send_chat(st, job, spend):
    """The chat message that was agreed to. spend() is called just before Send is pressed: it writes down that the yes is used."""
    name, app, text = job["who"], job["app"], job["text"]
    wins = chat_windows(app)
    hwnd = next((h for h, t in wins if h == job.get("hwnd") and app_of(t) == app), None) or (wins[0][0] if len(wins) == 1 else None)
    if not hwnd and wins:
        hits = [h for h, t in wins if open_chat(screen.read(h, rich=True), t, name)[0] == "yes"]
        hwnd = hits[0] if len(hits) == 1 else None
        if not hwnd:
            raise Hold(f"There are {len(wins)} {app} windows open, and I can't tell which one to use for {name}. Close the others or open the right chat, then say go ahead.")
    if not hwnd:
        raise Hold(f"I can't find {app} open, so I haven't messaged {name}. Open the chat, then say go ahead.")
    bring(st, hwnd, app); check(st)
    els = screen.read(hwnd, rich=True); box = chat_box(els)
    how, seen = open_chat(els, screen.window_title(hwnd), name, box)
    if how == "group":
        raise Hold(f"The chat that's open is a group, {seen[:50]}, not {name} alone. I haven't sent anything. Open the right chat, then say go ahead.")
    if how != "yes":
        rows = [(n, e) for n, e in rows_like(els, name) if same(n, name)]
        rowish = [x for x in rows if x[1]["role"] in ROW_ROLES] or rows
        if box:                                              # the name over the messages is not a row of the list
            left = [x for x in rowish if x[1]["rect"][2] <= box["rect"][0] + 24]
            rowish = left or [x for x in rowish if x[1]["role"] in ROW_ROLES]
        rowish = [x for i, x in enumerate(rowish) if not any(j != i and inside(x[1]["rect"], y[1]["rect"]) and (x[1]["rect"] != y[1]["rect"] or j < i) for j, y in enumerate(rowish))]
        if any(is_group(_ROWLEAD.sub("", plain(e["name"])), name) for _, e in rowish):
            rowish = [x for x in rowish if not is_group(_ROWLEAD.sub("", plain(x[1]["name"])), name)]
        if not rowish:
            near = sorted({n for n, _ in rows_like(els, name.split()[0]) if not same(n, name)})
            if job.get("unseen") and len(near) == 1 and starts_with(near[0], name):      # only the name as said was known when it was set
                raise Hold(f"In {app} I see {near[0]}. Is that who you mean? I'd send: {text}", go={"who": near[0], "unseen": False})
            also = f" I do see {near[0]}, but that's not the same name." if near else ""
            raise Hold(f"I can't see a chat with {name} in {app}, so I haven't sent anything.{also} Open the chat, then say go ahead.")
        if len(rowish) > 1:
            raise Hold(f"There are {len(rowish)} chats called {name} in {app}. Open the right one, then say go ahead.")
        tap(st, rowish[0][1]["rect"], f"Chat with {name}")
        end = TICK[0]() + 6
        while True:
            pause(st, 0.4); els = screen.read(hwnd, rich=True); box = chat_box(els)
            how, seen = open_chat(els, screen.window_title(hwnd), name, box)
            if how == "yes" or TICK[0]() > end:
                break
        if how != "yes":
            raise Hold((f"The chat that opened says {seen[:50]}, not {name}." if seen else f"I can't tell whose chat is open.") + " I haven't sent anything. Open the right one, then say go ahead.")
    if box is None:
        raise Hold(f"I can't see where to type in {app}. I haven't sent anything to {name}.")
    now = box_text(hwnd, box)
    if job.get("typed_there"):                                # "send this in 10 minutes": the words are already in the box
        if norm_text(now) != norm_text(text):
            raise Hold(f"The message to {name} has changed since you said yes, so I haven't sent it." + (f" It now says: {now[:160]}. Should I send that?" if now else " The box is empty now."),
                       go={"text": now} if now else None)
    elif norm_text(now) != norm_text(text):
        if now:
            raise Hold(f"There's already something typed to {name}: {now[:80]}. I left it alone and sent nothing. Clear it, then say go ahead.")
        tap(st, box["rect"], f"Message to {name}"); check(st)
        if screen.foreground_window() != hwnd:
            raise Hold(f"Another window came to the front, so I haven't typed to {name}. Say go ahead to try again.")
        hands.paste_text(text)
        got = None
        for _ in range(8):
            pause(st, 0.25)
            box = chat_box(screen.read(hwnd, rich=True)) or box; got = box_text(hwnd, box)
            if norm_text(got) == norm_text(text):
                break
        if norm_text(got) != norm_text(text):
            raise Hold(f"I typed to {name}, but what I read back isn't what you said" + (f": {got[:120]}." if got else ", or I can't read that box.") + " I haven't sent it. Check it, and press Send yourself if it's right.")
    if not job.get("send"):
        return f"It's typed to {name}, and I left it for you to send."
    # The last look, right before Send: same window, same person, same words, nobody at the mouse.
    check(st); els = screen.read(hwnd, rich=True); box = chat_box(els) or box
    if locked() or screen.foreground_window() != hwnd or open_chat(els, screen.window_title(hwnd), name, box)[0] != "yes" or norm_text(box_text(hwnd, box)) != norm_text(text):
        raise Hold(f"Something changed on the screen right before I sent it, so I haven't messaged {name}. Say go ahead to try again.")
    btn = send_button(els, box)
    if btn:
        press_once(st, btn["rect"], "Send", spend)
    else:
        spend(); hands.press("enter")
    for _ in range(16):
        SLEEP[0](0.25); b2 = chat_box(screen.read(hwnd, rich=True))
        if b2 is not None and norm_text(box_text(hwnd, b2)) != norm_text(text):
            return f"Sent to {name}: {text}"
    return f"?I pressed Send, but the words to {name} are still in the box, so I can't tell if it went. Please check it."


def press_once(st, rect, label, spend):
    """The Send click: the yes is marked used after the last chance to stop, and before the button goes down."""
    l, t, r, b = rect; cx, cy = (l + r) // 2, (t + b) // 2
    zoomer.focus(rect=rect, label=label, hold=3.0); hands.glide_to(cx, cy); zoomer.lens_on(rect)
    end = TICK[0]() + 0.6
    while TICK[0]() < end:
        SLEEP[0](0.03); check(st); x, y = hands.cursor()
        if abs(x - cx) + abs(y - cy) > 20:
            raise Stopped("mouse")
    spend(); hands.click()


# ---------------------------------------------------------------- email
class Draft:
    """The email being written in a window, read by the names of its fields. On Windows mailfields.Compose reads it (recipients
    as the page keeps them); anywhere else, or when that finds nothing, the controls screen.read() gives."""
    def __init__(self, hwnd, c=None, els=None, body=None):
        self.hwnd, self.c, self.els, self._body = hwnd, c, els, body

    @classmethod
    def find(cls, hwnd):
        c = mailfields.Compose.find(hwnd)
        els = screen.read(hwnd, rich=True)
        if c:
            return cls(hwnd, c, els)
        bodies = [e for e in els if e["role"] in ("edit", "document") and re.match(r"message body|body$|page 1 content|mail body", plain(e["name"]), re.I)]
        if not bodies and any(re.match(r"subject", plain(e["name"]), re.I) and e["role"] == "edit" for e in els):
            subj = next(e for e in els if re.match(r"subject", plain(e["name"]), re.I) and e["role"] == "edit")
            under = [e for e in els if e["role"] in ("edit", "document") and e["rect"][1] >= subj["rect"][3] - 4]
            bodies = [max(under, key=lambda e: (e["rect"][2] - e["rect"][0]) * (e["rect"][3] - e["rect"][1]))] if under else []
        if not bodies:
            return None
        d = cls(hwnd, None, els, max(bodies, key=lambda e: e["rect"][0])); d.count = len(bodies)
        return d

    count = 1

    def _field(self, which):
        for n in mailfields.FIELD_NAMES[which]:
            hit = [e for e in self.els if e["role"] in ("edit", "combobox", "group", "document") and (plain(e["name"]).lower().rstrip(":") == n or len(n) > 3 and plain(e["name"]).lower().startswith(n))]
            l, r = self._body["rect"][0] - 80, self._body["rect"][2] + 80
            hit = [e for e in hit if e["rect"][0] >= l and e["rect"][2] <= r]
            if hit:
                return hit[0]
        return None

    def people(self, which):
        """The recipients on a line, as shown. [] for nobody, None when the line is there but can't be read."""
        if self.c:
            return [plain(x) for x in self.c.chips(which)]
        f = self._field(which)
        if f is None:
            return None if which == "to" else []
        l, t, r, b = f["rect"]; bl, br = self._body["rect"][0] - 80, self._body["rect"][2] + 80; out = []
        skip = re.compile(r"^(?:to|cc|bcc|from|subject|recipients?|add .*|remove .*|delete .*|show .*|hide .*|expand.*|collapse.*|contacts?|\W*)$|recipients$", re.I)
        for e in self.els:
            el, et, er, eb = e["rect"]; cy = (et + eb) / 2
            if e is f or e["role"] in ("edit", "document", "combobox") or not (t - 6 <= cy <= b + 6 and el >= bl and er <= br):
                continue
            n = plain(e["name"])
            if n and not skip.match(n) and not any(same(n, o) for o in out):
                out.append(n)
        out = [n for n in out if not any(n != o and n.casefold() in o.casefold() for o in out)]        # a chip and the words inside it
        v = plain(f.get("value", ""))
        if v and not out and v.casefold() != plain(f["name"]).casefold():
            out = [x.strip() for x in re.split(r"[;,]\s*", v) if x.strip()]
        return out

    def unfold(self, st):
        """Gmail folds the To, Cc and Bcc lines into one line of names above Subject while the cursor is in the message. A click
        on that line opens them again. (mailfields.Compose does its own.) The draft as it is then."""
        if self.c or self._field("to") is not None or self._field("subject") is None:
            return self
        l, t, r, b = self._field("subject")["rect"]
        up = [e for e in self.els if e["role"] in ("text", "button", "link", "group", "listitem") and abs(e["rect"][0] - l) < 40 and 0 < t - e["rect"][1] < 120 and plain(e["name"])]
        if not up:
            return self
        e = max(up, key=lambda e: e["rect"][1]); el, et, er, eb = e["rect"]; back = screen.foreground_window()
        if back != self.hwnd:
            bring(st, self.hwnd, "your email")
        tap(st, (el, et, min(er, el + 60), eb), "Who it's to"); SLEEP[0](0.5)
        d = Draft.find(self.hwnd) or self
        if back and back != self.hwnd and screen.still_open(back):
            screen.activate(back)
        return d

    def subject(self):
        if self.c:
            return plain(self.c.value("subject"))
        f = self._field("subject"); v = plain(f.get("value", "")) if f else ""
        return "" if f and v.casefold() == plain(f["name"]).casefold() else v

    def body(self):
        if self.c:
            return norm_text(self.c.value("body"))
        v = norm_text(self._body.get("value", ""))
        return "" if v.casefold() == plain(self._body["name"]).casefold() else v

    def body_rect(self):
        return tuple(self.c.body_rect) if self.c else self._body["rect"]

    def snapshot(self):
        return {"to": self.people("to"), "cc": self.people("cc"), "bcc": self.people("bcc"), "subject": self.subject(), "body": self.body()}

    def shows(self, filename):
        """Is the file on the message?"""
        n = filename.casefold()
        return any(n in plain(e["name"]).casefold() and e["role"] not in ("edit", "document") for e in screen.read(self.hwnd, rich=True))

    def send_rect(self):
        if self.c:
            b = self.c.button("send", exact=True) or self.c.button("send \u202a", "send (", "send")
            if b is None or re.match(r"send (?:later|options|feedback|a )", (b.CurrentName or "").lower()):
                return None
            r = b.CurrentBoundingRectangle
            return (r.left, r.top, r.right, r.bottom)
        l, r = self._body["rect"][0] - 160, self._body["rect"][2] + 80
        hit = [e for e in self.els if e["role"] in ("button", "splitbutton") and re.fullmatch(r"send(?: \(.{1,24}\)| now| message| e-?mail)?", plain(e["name"]), re.I) and l <= e["rect"][0] <= r]
        return hit[0]["rect"] if len(hit) == 1 else None


def mail_windows():
    import freefall as ff
    front = screen.foreground_window(); wins = screen.list_windows()
    return [h for h, t in wins if h == front and ff.MAIL_WINDOWS.search(t)] + [h for h, t in wins if h != front and ff.MAIL_WINDOWS.search(t)]


def find_draft():
    """(draft, problem). The email that is open now, in the mail window nearest the front."""
    for h in mail_windows()[:4]:
        d = Draft.find(h)
        if d:
            return (d, "") if d.count == 1 else (None, "There's more than one email open. Close the others, so I use the right one.")
    return None, ""


def people_words(snap):
    line = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
    return line(snap["to"]) + (f", copied to {line(snap['cc'])}" if snap["cc"] else "") + (f", blind copied to {line(snap['bcc'])}" if snap["bcc"] else "")


def mail_changed(ok, now):
    """What is different about the email since the yes, in words, or ''."""
    out = []
    for k, w in (("to", "who it's to"), ("cc", "who's copied"), ("bcc", "who's blind copied")):
        if sorted(x.casefold() for x in ok[k] or []) != sorted(x.casefold() for x in now[k] or []):
            out.append(w)
    if norm_text(ok["subject"]) != norm_text(now["subject"]): out.append("the subject")
    if norm_text(ok["body"]) != norm_text(now["body"]): out.append("the words")
    return " and ".join([", ".join(out[:-1]), out[-1]] if len(out) > 1 else out)


BIG = 24 * 1024 * 1024          # Gmail and most others stop at 25 MB, and put a link to the file in its place


def send_mail(st, job, spend):
    """The email that was agreed to, with the file put on it. Every recipient, the subject and the words are compared with what
    was read back when the yes was given."""
    ok = job["mail"]; path = job.get("path") or ""; name = os.path.basename(path)
    who = people_words(ok)
    if job.get("attach"):
        if not path or not os.path.isfile(path):
            raise Hold(f"I can't find the file{' ' + name if name else ''} for the email to {who}, so I haven't sent it. Put it back, then say go ahead.")
        size = os.path.getsize(path)
        if size > BIG and not job.get("big_ok"):
            raise Hold(f"{name} is {size / 1048576:.0f} megabytes, and most email stops at 25. Your mail app may refuse it, or send a link instead. Should I try anyway?", go={"big_ok": True})
    d = None
    for h in ([job["hwnd"]] if job.get("hwnd") in [h for h, _ in screen.list_windows()] else []) + mail_windows():
        d = Draft.find(h)
        if d: break
    if not d:
        raise Hold(f"The email to {who} isn't open any more, so I haven't sent anything. Open it, then say go ahead.")
    if d.count > 1:
        raise Hold(f"There's more than one email open, so I haven't sent anything. Close all but the one to {who}, then say go ahead.")
    bring(st, d.hwnd, "your email"); check(st)

    def agreed(final=False):
        now = Draft.find(d.hwnd)
        if now is None:
            raise Hold(f"The email to {who} closed while I was working on it. I didn't press Send.")
        now = now.unfold(st); snap = now.snapshot()
        if not snap["to"]:
            raise Hold(f"I can't read who that email is to, so I haven't sent it. It should be {who}.")
        diff = mail_changed(ok, snap)
        if diff:
            raise Hold(f"That email has changed since you said yes: {diff}. It now goes to {people_words(snap)}, subject {snap['subject'] or 'none'}, saying {snap['body'][:140] or 'nothing'}. Should I still send it?",
                       go={"mail": snap})
        return now
    d = agreed()
    if job.get("attach") and not d.shows(name):
        rect = d.body_rect(); l, t, r, b = rect
        tap(st, (l + 4, t + 4, min(r, l + 260), min(b, t + 40)), f"Attaching {name}")
        if screen.foreground_window() != d.hwnd:
            raise Hold("Another window came to the front, so I haven't attached the file. Say go ahead to try again.")
        hands.paste_files([path])                                # as if copied and pasted: mail apps take it as an attachment
        end = TICK[0]() + 90 + os.path.getsize(path) / 250000.0; there = 0
        while there < 3:
            pause(st, 1.0); els = screen.read(d.hwnd, rich=True)
            busy = any(re.search(r"\b(?:uploading|attaching|scanning for viruses)\b|\b\d{1,2}\s?%", plain(e["name"]), re.I) for e in els if e["role"] not in ("edit", "document"))
            stuck = next((plain(e["name"]) for e in els if re.search(r"too large|exceeds|size limit|larger than|couldn'?t (?:attach|upload)|upload failed|drive link|share (?:it|the file)", plain(e["name"]), re.I)
                          and e["role"] not in ("edit", "document")), "")
            if stuck:
                raise Hold(f"The mail app says: {stuck[:120]}. I haven't sent the email to {who}. Have a look, then say go ahead.")
            there = there + 1 if d.shows(name) and not busy else 0
            if TICK[0]() > end:
                raise Hold(f"I tried to attach {name}, but I can't see it on the email to {who}. I haven't sent it. Attach it, then say go ahead.")
    if not job.get("send"):
        return (f"{name} is on the email to {who}" if job.get("attach") else f"The email to {who} is ready") + ", and I left it for you to send."
    d = agreed()
    if job.get("attach") and not d.shows(name):
        raise Hold(f"{name} isn't on the email any more, so I haven't sent it to {who}.")
    rect = d.send_rect()
    if locked() or screen.foreground_window() != d.hwnd or not rect:
        raise Hold(f"I can't find that email's Send button, so it's still here as a draft to {who}. Press Send yourself, or say go ahead to try again.")
    press_once(st, rect, "Send", spend)
    for _ in range(20):
        SLEEP[0](0.4); now = Draft.find(d.hwnd)
        if now is None or mail_changed(ok, now.snapshot()):
            return f"Sent the email to {who}" + (f", with {name}." if job.get("attach") else ".")
    return f"?I pressed Send, but the email to {who} is still open, so I can't tell if it went. Please check it."


# ---------------------------------------------------------------- is it finished?
VIDEO = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mxf", ".wmv", ".gif", ".mpg", ".mpeg")
PART = re.compile(r"\.(?:tmp|temp|part|partial|crdownload|download|opdownload|lock|aac|m4a_|dbvid|sb-.*)$|^[.~]|\.sb-", re.I)
DONE_WORDS = re.compile(r"\b(?:export(?:ing)?|render(?:ing)?|encod(?:e|ing)|download(?:ing)?|upload(?:ing)?|conversion|convert(?:ing)?|video|movie|file|media|job|project|save|saving)s?\b[^.%]{0,30}\b(?:complete[d]?|finished|done|successful(?:ly)?|ready|exported|saved)\b"
                        r"|\b(?:successfully|finished|done) (?:export|render|download|upload|sav|encod|convert)\w*|\bexported (?:successfully|to\b)|\b100\s?%", re.I)
BUSY_WORDS = re.compile(r"\b(?:exporting|rendering|encoding|downloading|uploading|converting|transcoding|muxing|finali[sz]ing|processing|saving|publishing)\b|(?<!\d)\d{1,2}(?:\.\d+)?\s?%|\b(?:time )?remaining\b|\belapsed\b", re.I)
FAIL_WORDS = re.compile(r"\b(?:export|render|encod\w*|download|upload|conversion|save)\w*\b[^.]{0,30}\b(?:failed|error|cancell?ed|aborted|unsuccessful|interrupted)\b|\bfailed to (?:export|render|encode|save|download|upload)", re.I)
SETTLE = 12.0                   # seconds a file has to stay the same size
GIVE_UP = 6 * 3600.0


def folders():
    import findfiles
    out = []
    for k in ("videos", "desktop", "downloads", "documents"):
        try:
            p = findfiles.home_folder(k)
        except Exception:
            p = os.path.join(os.path.expanduser("~"), k.title())
        if p and os.path.isdir(p) and p not in out:
            out.append(p)
    return out


def recent_files(roots, since, any_kind=False):
    """{path: (size, mtime)} of files written since `since`, two folders deep."""
    out = {}
    def scan(d, deep):
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if deep and not e.name.startswith(".") and not e.name.lower().endswith((".app", ".photoslibrary", ".fcpbundle", ".git", "node_modules")):
                                scan(e.path, deep - 1)
                        elif not PART.search(e.name) and (any_kind or e.name.lower().endswith(VIDEO)):
                            s = e.stat()
                            if s.st_mtime >= since:
                                out[e.path] = (s.st_size, s.st_mtime)
                    except OSError:
                        continue
        except OSError:
            pass
    for r in roots:
        scan(r, 2)
    return out


def whole(path):
    """Is the file finished, as far as the file itself can say? MP4 and MOV get their index ("moov") last: True or False.
    None when this kind of file can't tell."""
    if not path.lower().endswith((".mp4", ".mov", ".m4v")):
        return None
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            at = 0
            for _ in range(2000):
                f.seek(at); head = f.read(16)
                if len(head) < 8:
                    return False
                n, kind = int.from_bytes(head[:4], "big"), head[4:8]
                if n == 1: n = int.from_bytes(head[8:16], "big")
                if n == 0: n = size - at
                if kind == b"moov":
                    return at + n <= size
                if n < 8:
                    return False
                at += n
                if at >= size:
                    return False
    except OSError:
        return False
    return False


def written_by(pid):
    """Media files the watched app has open, when the system will say. Quietly [] otherwise, and never slow."""
    import threading
    got = []
    def go():
        try:
            import psutil
            p = psutil.Process(pid)
            for q in [p] + p.children(recursive=True)[:12]:
                try:
                    got.extend(f.path for f in q.open_files() if f.path.lower().endswith(VIDEO))
                except Exception:
                    continue
        except Exception:
            pass
    t = threading.Thread(target=go, daemon=True); t.start(); t.join(2.5)
    return list(got)


def window_says(hwnd):
    """(busy words, done words, failed words, all the text) in the watched window and its dialogs."""
    try:
        els = [e for e in screen.read(hwnd, rich=True) if e["role"] not in ("edit", "document")]
    except Exception:
        return "", "", "", ""
    names = [plain(e["name"]) + (" " + plain(e.get("value", "")) if e["role"] in ("progressbar", "slider") else "") for e in els]
    names.append(plain(screen.window_title(hwnd)))
    hit = lambda rx: next((n[:120] for n in names if len(n) < 200 and rx.search(n)), "")
    return hit(BUSY_WORDS), hit(DONE_WORDS), hit(FAIL_WORDS), "\n".join(names)


def start_watch(label, now):
    """What to remember about an export when it is asked for: the window it is in, what it says now, and files being written."""
    front = screen.foreground_window(); title = screen.window_title(front) if front else ""
    hwnd = front
    busy, done, failed, text = window_says(front) if front else ("", "", "", "")
    if not busy:                                            # not the window in front: another open one that says it is exporting
        for h, t in screen.list_windows()[:8]:
            if h != front:
                b2 = window_says(h)
                if b2[0] and re.search(r"export|render|encod|download|upload|convert", b2[0] + " " + b2[3], re.I):
                    hwnd, title, (busy, done, failed, text) = h, t, b2; break
    any_kind = bool(re.search(r"download|file|document|zip", label or "", re.I))
    roots = folders(); a = recent_files(roots, now - 3 * 3600, any_kind); SLEEP[0](1.2); b = recent_files(roots, now - 3 * 3600, any_kind)
    growing = [p for p in b if p not in a or b[p][0] != a[p][0]]
    if not growing and hwnd:
        growing = [p for p in written_by(screen._pid(hwnd)) if os.path.exists(p)]
    named = [p for p in b if os.path.basename(p).casefold() in text.casefold()]
    w = {"label": label, "hwnd": hwnd, "title": title, "app": app_of(title), "began": now, "roots": roots, "any": any_kind, "busy_seen": bool(busy), "done_before": done, "path": "", "sizes": {}, "tied": False}
    pick = growing if len(growing) == 1 else [p for p in growing if p in named]
    if len(pick) == 1:
        w["path"], w["tied"] = pick[0], True
    elif busy and len(named) == 1:
        w["path"], w["tied"] = named[0], True
    return w


def look(w, now):
    """One look at a watched export. ("going" | "done" | "failed" | "unsure", words). Fills in w["path"] when the file shows itself."""
    alive = bool(w["hwnd"]) and any(h == w["hwnd"] for h, _ in screen.list_windows())
    busy, done, failed, text = window_says(w["hwnd"]) if alive else ("", "", "", "")
    if failed:
        return "failed", failed
    if busy:
        w["busy_seen"] = True; w["busy_last"] = now
    files = recent_files(w["roots"], w["began"] - 5, w["any"])
    if w["path"] and os.path.exists(w["path"]):
        s = os.stat(w["path"]); files[w["path"]] = (s.st_size, s.st_mtime)
    settled = []
    for p, (size, mtime) in files.items():
        was = w["sizes"].get(p)
        if not was or was[0] != size or was[2] != mtime:
            w["sizes"][p] = [size, now, mtime]
        elif size > 0 and now - was[1] >= SETTLE and whole(p) is not False:
            settled.append(p)
    said = done and done != w["done_before"]
    went = w["busy_seen"] and not busy                              # it was exporting, and has stopped saying so
    if busy and not re.search(r"(?<!\d)100\s?%", busy):
        return "going", busy
    if w["path"]:
        if w["path"] in settled:
            return "done", os.path.basename(w["path"])
        if not alive and os.path.exists(w["path"]) and whole(w["path"]) is False and now - w["sizes"].get(w["path"], [0, now])[1] > 60:
            return "failed", f"{os.path.basename(w['path'])} stopped growing before it was finished"
        if now - w["began"] > GIVE_UP:
            return "unsure", "it has been six hours"
        return "going", ""
    if len(settled) == 1:
        w["path"] = settled[0]; w["tied"] = bool(went or said or os.path.basename(settled[0]).casefold() in text.casefold())
        return "done", os.path.basename(settled[0])
    if len(settled) > 1:
        return "unsure", "more than one new file: " + ", ".join(os.path.basename(p) for p in settled[:3])
    if said:
        w.setdefault("said_at", now)
        if not files or now - w["said_at"] > 60:
            return "done", done
    if went and not files and now - w.get("busy_last", now) > 90:
        return "unsure", "it stopped saying it was exporting, but I can't see a finished file"
    if now - w["began"] > GIVE_UP:
        return "unsure", "it has been six hours"
    return "going", ""
