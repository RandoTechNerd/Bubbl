"""A pretend computer, for tests: nothing real is pressed, read or opened.

It looks like a Windows desktop (window kinds such as "Notepad" or "CASCADIA_HOSTING_WINDOW_CLASS", Windows key codes),
because the logic in screen.py and hands.py still knows windows by those names.

Choose it with BUBBL_PLATFORM=fake (the unit tests do, on any computer that is not Windows). It keeps its own windows,
pointer, clipboard and keyboard, and writes down every input event in `sent`, so a test can set up a screen and check
what Bubbl would have done to it:

    from platforms import P
    w = P.add_window("Untitled - Notepad", (0, 0, 800, 600), klass="Notepad",
                     controls=[{"role": "button", "name": "Save", "rect": (10, 10, 60, 30), "value": ""}])
    P.focus(w)
    ...
    assert ("key", 0x11, 0, 0) in P.sent
"""
import atexit
import os
import shutil
import tempfile

from platforms.base import CF_TEXT, Platform


class FakePlatform(Platform):
    name = "fake"

    def __init__(self):
        self.reset()

    def reset(self, empty=False):
        """Back to the start: pointer at 0, 0, empty clipboard, nothing sent, and one window open, the terminal the tests
        were started from (as on a real PC running them). empty=True leaves the desktop bare."""
        self.sent = []                  # every input event, in order
        self.cursor = (0, 0)
        self.held = set()               # keys held down
        self.pressed = set()            # keys pressed since last asked
        self.clipboard = {}             # {fmt: data}
        self.windows = {}               # handle -> dict(title, rect, klass, pid, owner, minimised, maximised, dialog, controls)
        self.order = []                 # front first
        self.closed = []
        self.spoken = []                # everything the fake voice was asked to say
        self.screens = {1: (0, 0, 1920, 1040)}      # monitor -> work area
        self.sounds = []                # every beep (freq, ms) and sound file played
        self.claimed = set()            # names held by claim_single
        self.bt = []                    # paired Bluetooth devices: dicts as bluetooth_devices returns them
        self.opened = []                # settings pages opened
        self.idle = 0.0
        self._next = 100
        self._root = None
        if not empty:
            self.terminal = self.add_window("Terminal", (0, 0, 1200, 800), klass="CASCADIA_HOSTING_WINDOW_CLASS", pid=2)

    # ------------------------------------------------------------------ setting the scene (tests only)
    def add_window(self, title, rect=(0, 0, 800, 600), klass="", pid=1, owner=0, controls=(), dialog=False, front=True):
        h = self._next; self._next += 1
        self.windows[h] = {"title": title, "rect": tuple(rect), "klass": klass, "pid": pid, "owner": owner, "minimised": False,
                           "maximised": False, "dialog": dialog, "controls": [dict(c) for c in controls]}
        self.order.insert(0 if front else len(self.order), h)
        return h

    def focus(self, hwnd):
        if hwnd in self.order:
            self.order.remove(hwnd); self.order.insert(0, hwnd)

    def press_key(self, vk, held=False):
        """Pretend the person pressed (and maybe is holding) a key."""
        self.pressed.add(vk)
        if held:
            self.held.add(vk)

    # ------------------------------------------------------------------ where Bubbl keeps its things
    def default_data_root(self):
        if self._root is None:
            self._root = tempfile.mkdtemp(prefix="bubbl-fake-")
            atexit.register(shutil.rmtree, self._root, True)
        return self._root

    def home_folder(self, kind):
        return os.path.join(self.default_data_root(), "home", kind.title())       # never the real Desktop or Documents

    # ------------------------------------------------------------------ the desktop's icons: none, until a test puts some there
    icons_seen = None           # a function that answers desktop_icons()
    wall = None                 # a function that answers wallpaper(rect)

    def desktop_icons(self):
        return self.icons_seen() if self.icons_seen else []

    def wallpaper(self, rect):
        return self.wall(rect) if self.wall else None

    # ------------------------------------------------------------------ keyboard and mouse
    def send_input(self, events):
        for ev in events:
            self.sent.append(tuple(ev))
            if ev[0] == "move":
                self.cursor = (int(ev[1]), int(ev[2]))
            elif ev[0] == "key" and not ev[3] & 4:
                (self.held.discard if ev[3] & 2 else self.held.add)(ev[1])

    def cursor_pos(self):
        return self.cursor

    def set_cursor_pos(self, x, y):
        self.cursor = (int(x), int(y))

    def is_key_down(self, vk):
        return vk in self.held

    def key_down_or_pressed(self, vk):
        hit = vk in self.held or vk in self.pressed
        self.pressed.discard(vk)
        return hit

    def key_for_char(self, ch):
        if "a" <= ch <= "z" or "0" <= ch <= "9":
            return ord(ch.upper()), False
        if "A" <= ch <= "Z":
            return ord(ch), True
        if ch == " ":
            return 0x20, False
        return None

    # ------------------------------------------------------------------ clipboard
    def clipboard_set(self, fmt, data, private=True):
        self.clipboard = {fmt: list(data) if fmt == 15 else data}
        return True

    def clipboard_text(self):
        return self.clipboard.get(CF_TEXT)

    def clipboard_snapshot(self):
        return dict(self.clipboard)

    def clipboard_restore(self, snap):
        self.clipboard = dict(snap or {})
        return True

    # ------------------------------------------------------------------ windows
    def _visible(self, minimised):
        return [h for h in self.order if minimised or not self.windows[h]["minimised"]]

    def top_windows(self, minimised=False):
        return self._visible(minimised)

    def foreground_window(self):
        return next((h for h in self.order if not self.windows[h]["minimised"]), 0)

    def window_title(self, hwnd):
        return self.windows.get(hwnd, {}).get("title", "")

    def window_class(self, hwnd):
        return self.windows.get(hwnd, {}).get("klass", "")

    def is_dialog(self, hwnd):
        return bool(self.windows.get(hwnd, {}).get("dialog"))

    def window_app(self, hwnd):
        return self.windows.get(hwnd, {}).get("app", "")

    def can_minimise(self, hwnd):
        return not self.windows.get(hwnd, {}).get("fixed")

    def window_pid(self, hwnd):
        return self.windows.get(hwnd, {}).get("pid", 0)

    def window_rect(self, hwnd):
        return self.windows.get(hwnd, {}).get("rect", (0, 0, 0, 0))

    def window_owner(self, hwnd):
        return self.windows.get(hwnd, {}).get("owner", 0)

    def window_at(self, x, y):
        for h in self._visible(False):
            l, t, r, b = self.windows[h]["rect"]
            if l <= x < r and t <= y < b:
                return h
        return 0

    def is_window(self, hwnd):
        return hwnd in self.windows

    def is_minimised(self, hwnd):
        return bool(self.windows.get(hwnd, {}).get("minimised"))

    def is_maximised(self, hwnd):
        return bool(self.windows.get(hwnd, {}).get("maximised"))

    def activate(self, hwnd):
        if hwnd not in self.windows:
            return False
        self.windows[hwnd]["minimised"] = False
        self.focus(hwnd)
        return True

    def show_window(self, hwnd, how):
        w = self.windows[hwnd]
        w["minimised"], w["maximised"] = how == "minimize", how == "maximize"

    def close_window(self, hwnd):
        if hwnd in self.windows:
            self.closed.append(self.windows.pop(hwnd)["title"]); self.order.remove(hwnd)

    def move_window(self, hwnd, x, y, w, h, activate=False):
        self.windows[hwnd]["rect"] = (x, y, x + w, y + h)

    # ------------------------------------------------------------------ screens
    def monitor_at(self, x, y):
        return next((m for m, (l, t, r, b) in self.screens.items() if l <= x < r and t <= y < b), 1)

    def monitor_of(self, hwnd, nearest=True):
        l, t, r, b = self.window_rect(hwnd); cx, cy = (l + r) // 2, (t + b) // 2
        hit = next((m for m, (sl, st, sr, sb) in self.screens.items() if sl <= cx < sr and st <= cy < sb), None)
        return hit if hit is not None or not nearest else 1

    def work_area(self, monitor):
        return self.screens.get(monitor)

    def monitor_rect(self, monitor):
        w = self.screens.get(monitor)
        return (w[0], w[1], w[2], w[3] + 40) if w else None          # the taskbar below the work area

    def monitors(self):
        return sorted(self.screens.values())

    def screen_grab(self, bbox=None, all_screens=True):
        from PIL import Image
        l, t, r, b = bbox or (self.monitor_rect(1) if not all_screens else
                              (min(v[0] for v in self.screens.values()), min(v[1] for v in self.screens.values()),
                               max(v[2] for v in self.screens.values()), max(v[3] for v in self.screens.values()) + 40))
        return Image.new("RGB", (max(1, int(r - l)), max(1, int(b - t))), (240, 240, 240))

    def element_at(self, x, y):
        for h in self._visible(False):
            l, t, r, b = self.windows[h]["rect"]
            if not (l <= x < r and t <= y < b):
                continue
            hits = [c for c in self.windows[h]["controls"] if c["rect"][0] <= x < c["rect"][2] and c["rect"][1] <= y < c["rect"][3]]
            if hits:
                c = min(hits, key=lambda c: (c["rect"][2] - c["rect"][0]) * (c["rect"][3] - c["rect"][1]))
                return tuple(c["rect"]), c["name"]
            return (l, t, r, b), self.windows[h]["title"]
        return None

    # ------------------------------------------------------------------ the person
    def idle_seconds(self):
        return self.idle

    def watch_keys(self, on_key, on_tick, busy, started, handle):
        """Installs at once and waits to be stopped: a test feeds keys to the counting itself (mag.ctrltap.Taps)."""
        import threading
        done = threading.Event(); handle["stop"] = done.set
        started(True)
        while not done.wait(0.01 if busy() else 0.2):
            on_tick()

    # ------------------------------------------------------------------ sounds
    def reveal(self, path): self.did.append(("reveal", path)) if hasattr(self, "did") else None
    def open_place(self, target): self.reveal(target)
    def trash(self, path): return False                       # a test never throws a real file away
    def empty_trash(self): pass
    def new_note(self): return 0
    def keep_awake(self, on): pass
    def power(self, what): pass

    def beep(self, freq, ms):
        self.sounds.append((freq, ms))

    def play_sound(self, path):
        self.sounds.append(path)

    # ------------------------------------------------------------------ one copy at a time
    def claim_single(self, name):
        if name in self.claimed:
            return None
        self.claimed.add(name)
        return name

    def release_single(self, handle):
        self.claimed.discard(handle)

    # ------------------------------------------------------------------ Bluetooth
    os_label = "the pretend computer"

    def bluetooth_devices(self):
        return [dict(d) for d in self.bt]

    def bluetooth_switch(self, dev, on):
        for d in self.bt:
            if d["address"] == dev["address"]:
                d["connected"] = bool(on)
        return True, 0

    def open_settings(self, page):
        self.opened.append(page)

    # ------------------------------------------------------------------ reading what is in a window
    def controls(self, hwnd, rich, seen, texts):
        got = []
        for c in self.windows.get(hwnd, {}).get("controls", []):
            if c["role"] == "text" and (not rich or texts >= 90):
                continue
            key = (c["role"], c["name"], tuple(c["rect"]))
            if key in seen:
                continue
            seen.add(key)
            texts += c["role"] == "text"
            got.append({"role": c["role"], "name": c["name"], "rect": tuple(c["rect"]), "value": c.get("value", "")})
        return got

    # ------------------------------------------------------------------ speaking
    def speech_voice(self):
        return FakeVoice(self)

    # ------------------------------------------------------------------ secrets (not secret at all: a test stand-in)
    def protect_secret(self, text):
        return ("fake:" + text).encode("utf-8").hex()

    def unprotect_secret(self, hexed):
        try:
            raw = bytes.fromhex(hexed).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return ""
        return raw[5:] if raw.startswith("fake:") else ""


class FakeVoice:
    """Speaks instantly and silently, writing down what it said (in FakePlatform.spoken). Answers as SAPI's SpVoice does."""
    Rate = 0

    def __init__(self, platform):
        self._p = platform
        self.Voice = "fake voice"

    def GetVoices(self):
        return []

    def Speak(self, text, flags=0):
        if text:
            self._p.spoken.append(text)

    def WaitUntilDone(self, ms):
        return True
