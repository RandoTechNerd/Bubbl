"""The stand-in desktop for schedule_check.py and schedule_loop_check.py: a chat app, an email being written, a video exporter and
a notepad, with a pointer and a keyboard that only reach them. install() puts it in place of the real screen and hands."""
import datetime, os, tempfile
import hands, mailfields, screen, timers, zoomer
import schedule as S, schedule_do as D

# ---------------------------------------------------------------- the stand-ins
class Clock:
    now = datetime.datetime(2026, 12, 21, 19, 40).timestamp(); asleep = 0.0
    def time(self): return self.now
    def sleep(self, s): self.now += max(s, 0.001); desk.tick()


clock = Clock()


class Window:
    title, front_ok = "", True
    def els(self): return []
    def click(self, x, y): pass
    def paste(self, text): pass
    def files(self, paths): pass
    def key(self, k): pass
    def tick(self): pass


def E(role, name, rect, value=""): return {"role": role, "name": name, "rect": rect, "value": value}


class Chat(Window):
    """A chat app: people down the left, the open chat on the right."""
    def __init__(self, people, app="WhatsApp", open_=None, namebox=True):
        self.people, self.app, self.open, self.box, self.sent, self.focus, self.namebox = people, app, open_, "", [], False, namebox
        self.opens = {}; self.send_works = True; self.value_shown = True; self.after = None
    @property
    def title(self): return f"{self.app} - Google Chrome"
    def els(self):
        out = [E("edit", "Search or start a new chat", (10, 60, 300, 90)), E("edit", "Address and search bar", (100, 5, 900, 30), "web.example.com")]
        for i, p in enumerate(self.people):
            y = 100 + 60 * i
            out += [E("listitem", f"{p}, See you soon, 2:14 PM, 1 unread message", (10, y, 300, y + 55)), E("text", p, (60, y + 5, 200, y + 25))]
        if self.open:
            out += [E("text", self.open, (340, 60, 560, 85)), E("text", "Miriam Vale said the doc is ready", (340, 400, 700, 420)),
                    E("edit", f"Type a message to {self.open}" if self.namebox else "Type a message", (340, 700, 900, 740), self.box if self.value_shown else ""), E("button", "Send", (910, 700, 960, 740)), E("button", "Send later", (965, 700, 990, 740))]
        return out
    def click(self, x, y):
        self.focus = False
        if x < 300 and y >= 100 and (y - 100) // 60 < len(self.people):
            p = self.people[int((y - 100) // 60)]; self.open = self.opens.get(p, p)
        elif self.open and 340 <= x <= 900 and 700 <= y <= 740: self.focus = True
        elif self.open and 910 <= x <= 960 and 700 <= y <= 740: self.send()
    def send(self):
        if self.box and self.send_works: self.sent.append((self.open, self.box)); self.box = ""
    def paste(self, text):
        if self.focus: self.box += text
        if self.after: self.after()
    def key(self, k):
        if k == "enter" and self.focus: self.send()


class Mail(Window):
    """An email being written, as screen.read() shows one."""
    def __init__(self, to=("Dana Reed",), subject="The video", body="Here it is.", cc=()):
        self.to, self.cc, self.subject, self.body, self.att, self.up, self.sent, self.closed = list(to), list(cc), subject, body, [], [], [], False
        self.note = ""; self.takes = True; self.folds = False; self.folded = False
    @property
    def title(self): return "Compose: " + (self.subject or "New message") + " - Gmail - Google Chrome"
    def els(self):
        if self.closed: return [E("button", "Compose", (10, 100, 100, 130)), E("text", "Message sent", (10, 700, 200, 720))]
        out = [E("button", "Compose", (10, 100, 100, 130)), E("combobox", "To recipients", (500, 200, 1000, 225)), E("edit", "Subject", (500, 260, 1000, 285), self.subject),
               E("edit", "Message Body", (500, 300, 1000, 600), self.body), E("button", "Send (Ctrl-Enter)", (500, 640, 580, 670)), E("button", "More send options", (580, 640, 600, 670))]
        if self.folded: return [e for e in out if e["name"] != "To recipients"] + [E("text", ", ".join(self.to), (500, 232, 800, 252))] + [E("link", f"Attachment: {n}", (510, 560, 800, 580)) for n in self.att]
        out += [E("listitem", p, (510 + 120 * i, 202, 620 + 120 * i, 222)) for i, p in enumerate(self.to)]
        if self.cc: out += [E("combobox", "Cc recipients", (500, 230, 1000, 255))] + [E("listitem", p, (510 + 120 * i, 232, 620 + 120 * i, 252)) for i, p in enumerate(self.cc)]
        out += [E("link", f"Attachment: {n}", (510, 560, 800, 580)) for n in self.att] + [E("text", f"Uploading {n} 40%", (510, 580, 800, 600)) for n, _ in self.up]
        return out + ([E("text", self.note, (510, 605, 900, 625))] if self.note else [])
    def files(self, paths):
        if self.takes: self.up += [(os.path.basename(p), clock.now + 8) for p in paths]
    def tick(self):
        self.att += [n for n, t in self.up if clock.now >= t]; self.up = [(n, t) for n, t in self.up if clock.now < t]
    def click(self, x, y):
        if self.folds: self.folded = 300 <= y <= 600 or self.folded and not (232 <= y <= 252 and x < 800)
        if not self.closed and 500 <= x <= 580 and 640 <= y <= 670: self.sent.append((list(self.to), list(self.cc), self.subject, self.body, list(self.att))); self.closed = True


VID = tempfile.mkdtemp(prefix="bubbl_later_videos_")


def mp4(whole, size=4000):
    box = lambda k, n: n.to_bytes(4, "big") + k + b"\0" * (n - 8)
    return box(b"ftyp", 24) + ((box(b"mdat", size) + box(b"moov", 200)) if whole else (size * 9).to_bytes(4, "big") + b"mdat" + b"\0" * size)


class Export(Window):
    """A video editor exporting to a file: a percentage while it goes, "Export complete" at the end."""
    def __init__(self, name="holiday.mp4", seconds=60, talks=True, fails=False, quits=False, end="Export complete"):
        self.path, self.t0, self.seconds, self.talks, self.fails, self.quits, self.end = os.path.join(VID, name), clock.now, seconds, talks, fails, quits, end; self.over = False; self.tick()
    title = "Trip project - Clipmaker"
    def tick(self):
        f = (clock.now - self.t0) / self.seconds
        if self.over: return
        self.over = f >= 1 or (self.fails or self.quits) and f > 0.5
        with open(self.path, "wb") as h: h.write(mp4(self.over and not self.fails and not self.quits, 4000 + int(4000 * min(f, 1))))
        os.utime(self.path, (clock.now, clock.now))
        if self.over and self.quits: desk.close(self)
    def els(self):
        f = (clock.now - self.t0) / self.seconds
        return [E("button", "Timeline", (0, 0, 50, 50))] + ([E("text", ("Export failed: disk full" if self.fails else self.end) if self.over else f"Exporting {int(f * 100)}%", (300, 300, 500, 320))] if self.talks else [])


class Notes(Window):
    title = "Notes - Notepad"
    def __init__(self): self.pressed = []
    def els(self): return [E("button", "Save", (10, 10, 60, 30)), E("button", "Publish", (70, 10, 120, 30)), E("edit", "Text editor", (0, 40, 800, 600), "hi")]
    def click(self, x, y): self.pressed.append((x, y))


class Desk:
    def __init__(self): self.reset()
    def reset(self): self.wins, self.at, self.stuck, self.events, self.keys = {}, (5, 5), set(), [], []; self.n = 100; self.order = []
    def add(self, w):
        self.n += 1; self.wins[self.n] = w; self.order.insert(0, self.n); w.h = self.n; return w
    def close(self, w): self.wins.pop(w.h, None); self.order = [h for h in self.order if h != w.h]
    def front(self): return self.order[0] if self.order else 0
    def tick(self):
        for t, fn in list(self.events):
            if clock.now >= t: self.events.remove((t, fn)); fn()
        for w in list(self.wins.values()): w.tick()


desk = Desk()


def top(): return desk.wins.get(desk.front(), Window())


def install(fast=True):
    """fast: the sped-up clock too."""
    if fast: D.CLOCK[0], D.SLEEP[0], D.TICK[0] = clock.time, clock.sleep, clock.time
    screen.foreground_window = lambda *a, **k: desk.front()
    screen.window_title = lambda h=None: desk.wins[h].title if h in desk.wins else ""
    screen.list_windows = lambda: [(h, desk.wins[h].title) for h in desk.order]
    def fake_read(h, rich=False): return [dict(e, id=i) for i, e in enumerate(desk.wins[h].els())] if h in desk.wins else []
    screen.read = fake_read
    screen.main_textbox.__globals__["foreground_window"] = screen.foreground_window
    def fake_activate(h):
        if h in desk.order and h not in desk.stuck: desk.order.remove(h); desk.order.insert(0, h)
        return desk.front() == h
    screen.activate = fake_activate; screen.bring_here = lambda h, force=False: False
    screen.still_open = lambda h: h in desk.wins; screen._pid = lambda h: 0
    def fake_focused(limit=3000):
        w = top(); return getattr(w, "box", "") if getattr(w, "focus", False) and getattr(w, "value_shown", True) else ""
    screen.focused_text = fake_focused
    hands.cursor = lambda: desk.at
    def fake_glide(x, y, seconds=0): desk.at = (x, y)
    hands.glide_to = fake_glide; hands.click = lambda: top().click(*desk.at)
    hands.paste_text = lambda t: (top().paste(t), True)[1]; hands.paste_files = lambda p: (top().files(p), True)[1]
    hands.type_text = lambda t: top().paste(t)
    hands.press = lambda k: (desk.keys.append(k), top().key(k))[1]
    for n in dir(zoomer):
        if not n.startswith("_") and callable(getattr(zoomer, n)): setattr(zoomer, n, lambda *a, **k: {"ok": True})
    mailfields.Compose.find = classmethod(lambda cls, h: None)
    D.folders = lambda: [VID]; D.written_by = lambda pid: []; timers._chime = lambda: None
