"""Bubbl on macOS (phase 2 of the Mac port).

Coordinates are points, top-left origin (base.py). What each piece uses:
- input (inputs.py): Quartz CGEventPost, from a private event source; Windows key codes mapped to Mac ones (keys.py), and
  Ctrl shortcuts sent with Cmd where a Mac uses Cmd. Needs the Accessibility permission.
- windows and screens (windows.py): CGWindowListCopyWindowInfo to list them, AXUIElement to raise, move, size, minimise
  and close them, NSScreen for screens. Needs Accessibility (and Screen Recording for other apps' window titles and
  for screen grabs).
- clipboard (clipboard.py): NSPasteboard, with the nspasteboard.org markers for private copies.
- the system voice (speech.py): `say`, shaped like SAPI's SpVoice.
- the Ctrl taps (keywatch.py): a listen-only CGEventTap. Needs Input Monitoring.
- Bluetooth (bluetooth.py): IOBluetooth.
- screen grabs: `screencapture`, scaled to one pixel per point (a Retina grab is twice the size), so a spot in the
  picture is a spot on the screen.
- sounds: a tone written once as a WAV, played with `afplay`.

- reading a window's controls (ax.py): its Accessibility tree, walked once per read. Needs Accessibility.

- secrets (secrets.py): the login Keychain; the settings file keeps only a reference.

Not yet: the rest listed in platforms/README.md. Those raise NotImplementedError naming themselves, or return nothing.
"""
import importlib
import os
import subprocess

from platforms.base import Platform


class _Lazy:
    """A module of this package, imported the first time it is used: the class itself imports on any computer (the
    tests check it on Windows), and pyobjc is needed only once something is asked of the Mac."""

    def __init__(self, name):
        self._name, self._mod = name, None

    def __getattr__(self, attr):
        if self._mod is None:
            self._mod = importlib.import_module(f"platforms.mac.{self._name}")
        return getattr(self._mod, attr)


_clip, _in, _w, _ax = _Lazy("clipboard"), _Lazy("inputs"), _Lazy("windows"), _Lazy("ax")


from platforms.mac import opener as _opener
_opener.install()               # os.startfile, which Python only has on Windows: opens with `open` (opener.py)


class MacPlatform(Platform):
    name = "mac"
    os_label = "macOS"

    def default_data_root(self):
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support")

    def no_console(self):
        try:
            return os.path.samestat(os.fstat(1), os.stat(os.devnull))
        except OSError:
            return True

    def home_folder(self, kind):
        return os.path.join(os.path.expanduser("~"), {"videos": "Movies"}.get(kind, kind.title()))

    # ------------------------------------------------------------------ the desktop's files (desktop.py)
    def move_item(self, src, dst):
        from platforms.mac import desktop
        desktop.move(src, dst)

    slow_desktop = True
    computer, system, bin, notepad = "Mac", "macOS", "Trash", "TextEdit"

    def desktop_icons(self):
        from platforms.mac import desktop
        try:
            return desktop.icons()
        except Exception as e:
            print(f"   (desktop icons: {type(e).__name__}: {e})")
            return []

    def desktop_changed(self, *folders):
        from platforms.mac import desktop
        desktop.changed(folders)

    def wallpaper(self, rect):
        from platforms.mac import desktop
        try:
            return desktop.wallpaper(rect)
        except Exception as e:
            print(f"   (wallpaper: {type(e).__name__}: {e})")
            return None

    def file_picture(self, path, size=256):
        from platforms.mac import desktop
        try:
            return desktop.file_picture(path, size)
        except Exception:
            return None

    def reveal(self, path):
        subprocess.run(["/usr/bin/open", "-R", path], timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def open_place(self, target):
        _opener.startfile(target)

    def new_note(self):
        """TextEdit opens on its file list, not on an empty page: it is brought forward and asked for a new page (Cmd+N)."""
        import time
        import hands
        subprocess.run(["/usr/bin/open", "-a", "TextEdit"], timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            time.sleep(0.2)
            front = _w.foreground()
            if front and _w.app_name(front) == "TextEdit": break
        else:
            return 0
        time.sleep(0.3); before = set(_w.top()); hands.press("ctrl+n")
        for _ in range(20):
            time.sleep(0.2)
            h = next((h for h in _w.top() if h not in before and _w.app_name(h) == "TextEdit"), 0)
            if h: return h
        return 0

    def trash(self, path):
        from Foundation import NSURL, NSFileManager
        ok, _, _ = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(path), None, None)
        return bool(ok) and not os.path.lexists(path)

    def empty_trash(self):
        r = subprocess.run(["/usr/bin/osascript", "-e", 'tell application "Finder" to empty trash'], capture_output=True, text=True, timeout=60)
        if r.returncode:                                   # refused (macOS asks once), or it is empty already
            raise OSError(r.stderr.strip()[:160])

    _awake = None

    def keep_awake(self, on):
        if on and self._awake is None:                     # ends with this process too (-w)
            self._awake = subprocess.Popen(["/usr/bin/caffeinate", "-d", "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif not on and self._awake is not None:
            self._awake.terminate(); self._awake.wait(5); self._awake = None

    def power(self, what):
        if what == "sleep":
            subprocess.Popen(["/usr/bin/pmset", "sleepnow"])
        else:                                              # the Mac's own way: every app may still ask about unsaved work
            r = subprocess.run(["/usr/bin/osascript", "-e", f'tell application "System Events" to {what}'], capture_output=True, text=True, timeout=60)
            if r.returncode:
                raise OSError(r.stderr.strip()[:160])

    # ------------------------------------------------------------------ keyboard and mouse
    def send_input(self, events):
        _in.send(events)

    def cursor_pos(self):
        return _in.cursor()

    def set_cursor_pos(self, x, y):
        _in.set_cursor(x, y)

    def is_key_down(self, vk):
        return _in.key_down(vk)

    def key_down_or_pressed(self, vk):
        return _in.key_down(vk)          # a Mac keeps no "pressed since you last asked": held now is what there is

    def key_for_char(self, ch):
        from platforms.mac import keys
        return keys.key_for_char(ch)

    def vk_from_native(self, code):
        return _in.vk_from_native(code)

    # ------------------------------------------------------------------ clipboard
    def clipboard_set(self, fmt, data, private=True):
        return _clip.put(fmt, data, private)

    def clipboard_text(self):
        return _clip.text()

    def clipboard_snapshot(self):
        return _clip.snapshot()

    def clipboard_restore(self, snap):
        return _clip.restore(snap)

    # ------------------------------------------------------------------ windows
    def top_windows(self, minimised=False):
        return _w.top(minimised)

    def foreground_window(self):
        return _w.foreground()

    def window_title(self, hwnd):
        return _w.title(hwnd)

    def window_class(self, hwnd):
        return _w.klass(hwnd)

    def is_dialog(self, hwnd):
        return _w.is_dialog(hwnd)

    def window_app(self, hwnd):
        return _w.app_name(hwnd)

    def can_minimise(self, hwnd):
        return _w.can_minimise(hwnd)

    def window_pid(self, hwnd):
        return _w.pid(hwnd)

    def window_rect(self, hwnd):
        return _w.rect(hwnd)

    def window_owner(self, hwnd):
        return 0                         # a Mac's dialogs are sheets of their window, not windows owned by it

    def window_at(self, x, y):
        return _w.at(x, y)

    def is_window(self, hwnd):
        return _w.exists(hwnd)

    def is_minimised(self, hwnd):
        return _w.minimised(hwnd)

    def is_maximised(self, hwnd):
        return _w.maximised(hwnd)

    def activate(self, hwnd):
        return _w.activate(hwnd)

    def show_window(self, hwnd, how):
        _w.show(hwnd, how)

    def close_window(self, hwnd):
        _w.close(hwnd)

    def move_window(self, hwnd, x, y, w, h, activate=False):
        _w.move(hwnd, x, y, w, h, activate)

    # ------------------------------------------------------------------ screens
    def monitor_at(self, x, y):
        return _w.monitor_at(x, y)

    def monitor_of(self, hwnd, nearest=True):
        return _w.monitor_of(hwnd, nearest)

    def work_area(self, monitor):
        return _w.work_area(monitor)

    def monitor_rect(self, monitor):
        return _w.monitor_rect(monitor)

    def monitors(self):
        return _w.monitors()

    def screen_grab(self, bbox=None, all_screens=True):
        import tempfile
        from PIL import Image
        if bbox is None:
            rects = [r for r in (_w.monitor_rect(d) for d, _, _ in _w._screens()) if r]
            if not all_screens:
                rects = rects[:1]                               # the main screen, the one with the menu bar
            bbox = (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects)) if rects else (0, 0, 1440, 900)
        l, t, r, b = (int(round(v)) for v in bbox)
        fd, path = tempfile.mkstemp(".png"); os.close(fd)
        try:
            subprocess.run(["screencapture", "-x", "-R", f"{l},{t},{r - l},{b - t}", path], check=True, timeout=20)
            with Image.open(path) as im:
                im.load()
                img = im.convert("RGB")
        finally:
            try: os.remove(path)                                  # a picture of the screen: never left lying about
            except OSError: pass
        if img.size != (r - l, b - t):
            img = img.resize((max(1, r - l), max(1, b - t)), Image.LANCZOS)
        return img

    def element_at(self, x, y):
        try:
            return _w.element_at(x, y)
        except Exception:
            return None

    # ------------------------------------------------------------------ permissions (permissions.py)
    def permissions(self):
        from platforms.mac import permissions as pm
        st, app = pm.status(), pm.responsible_app()
        return [{"key": k, "name": pm.WHAT[k][0], "why": pm.WHAT[k][1], "ok": st.get(k), "app": app} for k in pm.WHAT]

    def request_permission(self, key):
        from platforms.mac import permissions as pm
        pm.request(key)

    def fresh_permissions(self):
        from platforms.mac import permissions as pm
        return pm.fresh()

    def reopen_app(self):
        from platforms.mac import permissions as pm
        return pm.reopen()

    def later_permissions(self):
        import brepcode
        return ("macOS asks for the rest the first time you use them: the camera (webcam effects), Bluetooth (headphones), your Desktop, Documents and Downloads folders, "
                "control of Finder (emptying the Trash), and your Mac password if Bubbl has a saved AI key."
                + (" BREPcode needs no switches of its own to work with Bubbl." if brepcode.mac_app() else ""))

    # ------------------------------------------------------------------ screen recordings (recorder.py: screencapture -v)
    def record_screen(self, path, most_seconds, log_path):
        from platforms.mac import recorder
        return recorder.start(path, most_seconds, log_path)

    def recording_alive(self, handle):
        from platforms.mac import recorder
        return recorder.alive(handle)

    def stop_recording(self, handle):
        from platforms.mac import recorder
        return recorder.stop(handle)

    def recording_ext(self):
        return ".mov"

    # ------------------------------------------------------------------ secrets (secrets.py: the Keychain)
    def protect_secret(self, text):
        from platforms.mac import secrets
        return secrets.protect(text)

    def unprotect_secret(self, hexed):
        from platforms.mac import secrets
        return secrets.unprotect(hexed)

    # ------------------------------------------------------------------ reading what is in a window (ax.py)
    def controls(self, hwnd, rich, seen, texts):
        try:
            return _ax.controls(hwnd, rich, seen, texts)
        except Exception:
            return []

    def focus_box(self, hwnd):
        return _ax.focus_box(hwnd)

    def focused_text(self, limit=3000):
        return _ax.focused_text(limit)

    # ------------------------------------------------------------------ the person
    def idle_seconds(self):
        return _in.idle_seconds()

    def watch_keys(self, on_key, on_tick, busy, started, handle):
        from platforms.mac import keywatch
        keywatch.watch(on_key, on_tick, busy, started, handle)

    def watch_wheel(self, on_turn, handle):
        from platforms.mac import keywatch
        keywatch.watch_wheel(on_turn, handle)

    # ------------------------------------------------------------------ speaking
    def speech_voice(self):
        from platforms.mac.speech import MacVoice
        return MacVoice()

    # ------------------------------------------------------------------ sounds
    def _tone(self, freq, ms):
        """A plain sine tone, with a short fade in and out so it does not click, written once to Bubbl's cache."""
        import math
        import struct
        import wave
        folder = os.path.join(self.data_root(), "Bubbl", "cache", "tones"); os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{int(freq)}_{int(ms)}.wav")
        if not os.path.exists(path):
            rate = 44100; n = int(rate * ms / 1000); fade = max(1, int(rate * 0.005))
            frames = b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / rate) * min(1.0, i / fade, (n - i) / fade)))
                              for i in range(n))
            with wave.open(path + ".part", "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(frames)
            os.replace(path + ".part", path)
        return path

    def _nssound(self, path):
        from AppKit import NSSound
        snd = NSSound.alloc().initWithContentsOfFile_byReference_(path, True)
        return snd if snd is not None and snd.play() else None

    def beep(self, freq, ms):
        """NSSound starts at once (afplay takes about 0.3 s to begin, longer than the beep itself)."""
        import time
        path = self._tone(freq, ms)
        try:
            snd = self._nssound(path)
        except Exception:
            snd = None
        if snd is None:
            subprocess.run(["afplay", path], timeout=5 + ms / 1000); return
        time.sleep(ms / 1000 + 0.01)                              # played to the end before this returns, as Windows' Beep
        snd.stop()

    _playing = []

    def play_sound(self, path):
        try:
            snd = self._nssound(path)
        except Exception:
            snd = None
        if snd is None:
            subprocess.Popen(["afplay", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); return
        self._playing[:] = [s for s in self._playing if s.isPlaying()] + [snd]      # kept alive until it has played

    # ------------------------------------------------------------------ one copy at a time: a lock file
    def claim_single(self, name):
        import fcntl
        import re
        folder = os.path.join(self.data_root(), "Bubbl", "locks"); os.makedirs(folder, exist_ok=True)
        f = open(os.path.join(folder, re.sub(r"[^\w.-]", "_", name) + ".lock"), "w")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)      # held until released, or this process ends (even a crash)
        except OSError:
            f.close()
            return None
        return f

    def release_single(self, handle):
        if handle:
            handle.close()

    # ------------------------------------------------------------------ Bluetooth and settings
    def bluetooth_devices(self):
        from platforms.mac import bluetooth
        return bluetooth.devices()

    def bluetooth_switch(self, dev, on):
        from platforms.mac import bluetooth
        return bluetooth.switch(dev, on)

    def open_settings(self, page):
        # The Bluetooth pane lists nearby devices to pair, so adding one goes to the same place.
        if page in ("bluetooth", "bluetooth-pair"):
            subprocess.run(["open", "x-apple.systempreferences:com.apple.BluetoothSettings"])
        else:
            self._todo(f"open_settings({page!r})")
