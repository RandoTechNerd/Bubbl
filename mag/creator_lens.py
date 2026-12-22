"""The keyboard half of Bubbl's video tools, in the lens: it has the running event loop that keyboard commands need, and it works
when Bubbl's ears are paused. A press writes the tag at once with the moment it was pressed; the words show in the bubble.

It also keeps the bubble and the menu out of recordings while video notes are on (mag/offcamera.py says how sure that is)."""
import os
import threading
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

import videonotes as V
from mag import hotkeys, offcamera
from mag.base import ff_dir, ff_load, log_msg

V.FILE[0] = "keys.jsonl"
SAID = {"keep": "Highlight", "cut": "Cut", "retake": "Retake", "chapter": "Chapter", "note": "Note"}


class CreatorLens(QObject):
    done = pyqtSignal(str, str)

    def __init__(self, owner):
        super().__init__(owner if isinstance(owner, QObject) else None); self.owner = owner; self.keys = None; self._stamp = None; self._hid = None; self._cfg = {}; self.done.connect(self._show)
        self.timer = QTimer(self); self.timer.timeout.connect(self.look); self.timer.start(700); QTimer.singleShot(1200, self.look); self._again = 0

    def look(self):
        """Settings changed, or notes went on or off: cheap enough to ask twice a second."""
        try:
            f = os.path.join(ff_dir(), "settings.json"); st = os.stat(f); stamp = (st.st_mtime_ns, st.st_size)
        except OSError: stamp = None
        if stamp != self._stamp: self._stamp = stamp; self._cfg = ff_load(); self.apply()
        elif self.keys and self.keys.trouble and time.monotonic() - self._again > 20: self._again = time.monotonic(); self.keys.retry()
        self.cover()

    def apply(self):
        """Take the keys, once the person has set Bubbl up for videos. Until then every shortcut is left to other apps."""
        want = {a: c for a, c in hotkeys.chosen(self._cfg).items() if not a.startswith("p_")} if self._cfg.get("creator_ready") else {}
        if self.keys is None:
            if not want: return
            self.keys = hotkeys.Keys(self); self.keys.fired.connect(self.press)
        was = dict(self.keys.now); t = self.keys.set(want)
        if t and self.keys.now != was: log_msg("CREATOR KEYS: " + "; ".join(t.values()))

    def probe(self, combo):
        if self.keys is None: self.keys = hotkeys.Keys(self); self.keys.fired.connect(self.press)
        return self.keys.probe(combo)

    def cover(self):
        """Bubbl's own bubble and menu stay out of the video while notes are on, unless the person wants them in it."""
        hide = V.on() and self._cfg.get("creator_hide", True) is not False
        if hide == self._hid: return
        if hide or self._hid:
            for w in (getattr(self.owner, "home", None), getattr(self.owner, "panel", None)):
                if w is not None: offcamera.hide(w, hide)
        self._hid = hide

    def press(self, action):
        at = V.CLOCK[0](); threading.Thread(target=self._write, args=(action, at), daemon=True, name="video tag").start()       # a disk that is slow or full never freezes the lens

    def _write(self, action, at):
        try:
            if action == "notes":
                if V.on(): V.stop(at); self.done.emit("Video notes stopped.", "happy")
                else: ok = V.start("you", at); self.done.emit("Taking video notes." if ok else "I can't write video notes. The disk may be full.", "happy" if ok else "sad")
                return
            e = V.add(action, at, by="key")
            if e is None: self.done.emit("I couldn't save that tag. The disk may be full.", "sad"); return
            where = V.folder() or (V.state().get("last") or {}).get("dir") or ""; self.done.emit(f"{SAID[action]} at {V.clock(V.now_in(V.read(where), e['t']))}", "happy")
        except Exception as e: log_msg(f"CREATOR KEY ERROR: {type(e).__name__}: {e}"); self.done.emit("I couldn't save that tag.", "sad")

    def _show(self, text, mood):
        try: self.owner.home.set(text, mood, 2.5)
        except Exception as e: log_msg(f"CREATOR SHOW: {e}")
