"""Bubbl on Windows: user32 for input and windows, pywin32 for the clipboard, UI Automation for reading, DPAPI for secrets."""
from platforms.base import Platform
from platforms.win import clipboard as _clip
from platforms.win import dpapi as _dpapi
from platforms.win import inputs as _in
from platforms.win import windows as _w


class WinPlatform(Platform):
    name = "win"

    # the personal folders are often moved (to OneDrive, for one): Windows knows where
    _CSIDL = {"documents": 5, "desktop": 0, "music": 13, "videos": 14, "pictures": 39}

    def home_folder(self, kind):
        import ctypes, os
        code = self._CSIDL.get(kind)
        if code is None:
            return os.path.join(os.path.expanduser("~"), "Downloads")
        buf = ctypes.create_unicode_buffer(260)
        return buf.value if ctypes.windll.shell32.SHGetFolderPathW(None, code, None, 0, buf) == 0 and buf.value else os.path.join(os.path.expanduser("~"), kind.title())

    def set_dpi_aware(self):
        _w.set_dpi_aware()

    def thread_init(self):
        try:
            import pythoncom; pythoncom.CoInitialize()
        except Exception:
            pass

    # keyboard and mouse
    def send_input(self, events):
        _in.send(events)

    def cursor_pos(self):
        return _in.cursor()

    def set_cursor_pos(self, x, y):
        _in.set_cursor(x, y)

    def is_key_down(self, vk):
        return _in.key_down(vk)

    def key_down_or_pressed(self, vk):
        return _in.key_down_or_pressed(vk)

    def key_for_char(self, ch):
        return _in.key_for_char(ch)

    # clipboard
    def clipboard_set(self, fmt, data, private=True):
        return _clip.put(fmt, data, private)

    def clipboard_text(self):
        return _clip.text()

    def clipboard_snapshot(self):
        return _clip.snapshot()

    def clipboard_restore(self, snap):
        return _clip.restore(snap)

    # windows
    def top_windows(self, minimised=False):
        return _w.top(minimised)

    def foreground_window(self):
        return _w.foreground()

    def window_title(self, hwnd):
        return _w.title(hwnd)

    def window_class(self, hwnd):
        return _w.klass(hwnd)

    def is_dialog(self, hwnd):
        return _w.klass(hwnd) == "#32770"

    def window_pid(self, hwnd):
        return _w.pid(hwnd)

    def window_rect(self, hwnd):
        return _w.rect(hwnd)

    def window_owner(self, hwnd):
        return _w.owner(hwnd)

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

    # screens
    def monitor_at(self, x, y):
        return _w.monitor_at(x, y)

    def monitor_of(self, hwnd, nearest=True):
        return _w.monitor_of(hwnd, nearest)

    def work_area(self, monitor):
        return _w.work_area(monitor)

    # reading windows: UI Automation, loaded when screen.py is imported (prepare_reading), as before
    def prepare_reading(self):
        from platforms.win import uia  # noqa: F401

    def controls(self, hwnd, rich, seen, texts):
        from platforms.win import uia
        return uia.controls(hwnd, rich, seen, texts)

    def focus_box(self, hwnd):
        from platforms.win import uia
        return uia.focus_box(hwnd)

    def focused_text(self, limit=3000):
        from platforms.win import uia
        return uia.focused_text(limit)

    def ui_client(self):
        from platforms.win import uia
        return uia.client()

    # speaking: Windows' built-in voice (SAPI), a COM object that belongs to the thread that made it
    def speech_voice(self):
        import comtypes, comtypes.client
        comtypes.CoInitialize()
        return comtypes.client.CreateObject("SAPI.SpVoice")

    # secrets
    def protect_secret(self, text):
        return _dpapi.protect(text)

    def unprotect_secret(self, hexed):
        return _dpapi.unprotect(hexed)
