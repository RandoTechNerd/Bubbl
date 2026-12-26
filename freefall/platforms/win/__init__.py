"""Bubbl on Windows: user32 for input and windows, pywin32 for the clipboard, UI Automation for reading, DPAPI for secrets."""
from platforms.base import Platform
from platforms.win import clipboard as _clip
from platforms.win import dpapi as _dpapi
from platforms.win import inputs as _in
from platforms.win import windows as _w

_JOB = []


def _tie_to_me(proc):
    """Put a process this one started into a Windows job that is closed, and so ended, when this process ends (moved here
    from zoomer.py)."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.CreateJobObjectW.restype = wintypes.HANDLE
        job = k.CreateJobObjectW(None, None)

        class BASIC(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                        ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class EXT(ctypes.Structure):
            _fields_ = [("basic", BASIC), ("io", IO), ("pm", ctypes.c_size_t), ("jm", ctypes.c_size_t), ("ppm", ctypes.c_size_t), ("pjm", ctypes.c_size_t)]

        info = EXT(); info.basic.LimitFlags = 0x2000                     # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        k.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(proc._handle)))
        _JOB.append(job)                                                  # kept open as long as this process lives
    except Exception:
        pass


class WinPlatform(Platform):
    name = "win"

    # the personal folders are often moved (to OneDrive, for one): Windows knows where
    _CSIDL = {"documents": 5, "desktop": 0, "music": 13, "videos": 14, "pictures": 39}

    def reveal(self, path):
        import subprocess
        subprocess.Popen(["explorer", "/select,", path])

    def open_place(self, target):
        import subprocess
        subprocess.Popen(["explorer", target])

    def keep_awake(self, on):
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000002 | 0x00000001 if on else 0))

    def home_folder(self, kind):
        import ctypes, os
        code = self._CSIDL.get(kind)
        if code is None:
            return os.path.join(os.path.expanduser("~"), "Downloads")
        buf = ctypes.create_unicode_buffer(260)
        return buf.value if ctypes.windll.shell32.SHGetFolderPathW(None, code, None, 0, buf) == 0 and buf.value else os.path.join(os.path.expanduser("~"), kind.title())

    def desktop_icons(self):
        try:
            from platforms.win import uia
            return uia.desktop_icons()
        except Exception as e:
            print(f"   (desktop icons: {type(e).__name__}: {e})")
            return []

    def desktop_changed(self, *folders):
        import ctypes
        try:
            for f in folders:
                ctypes.windll.shell32.SHChangeNotify(0x1000, 0x1005, ctypes.c_wchar_p(f), None)      # SHCNE_UPDATEDIR; SHCNF_PATHW, not waiting
        except Exception:
            pass

    def set_dpi_aware(self):
        _w.set_dpi_aware()

    def restore_cursors(self):
        import ctypes
        ctypes.windll.user32.SystemParametersInfoW(0x0057, 0, None, 0)        # SPI_SETCURSORS: the scheme's own pointers

    def thread_init(self):
        try:
            import comtypes; comtypes.CoInitialize()          # COM on this thread (screen reading and SAPI)
        except Exception:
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

    def can_minimise(self, hwnd):
        return _w.can_minimise(hwnd)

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

    def monitor_rect(self, monitor):
        return _w.monitor_rect(monitor)

    def monitors(self):
        return _w.monitors()

    def frame_margins(self, hwnd):
        return _w.frame_margins(hwnd)

    def element_at(self, x, y):
        from platforms.win import uia
        return uia.element_at(x, y)

    # the person
    def idle_seconds(self):
        return _w.idle_seconds()

    def watch_keys(self, on_key, on_tick, busy, started, handle):
        from platforms.win import keywatch
        keywatch.watch(on_key, on_tick, busy, started, handle)

    def watch_wheel(self, on_turn, handle):
        from platforms.win import keywatch
        keywatch.watch_wheel(on_turn, handle)

    # sounds
    def beep(self, freq, ms):
        import winsound
        try:
            winsound.Beep(int(freq), int(ms))
        except RuntimeError:                          # no beep on this PC (some have none): the system's own sound
            import ctypes
            ctypes.windll.user32.MessageBeep(0x40)

    def play_sound(self, path):
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    # other programs
    def start_detached(self, cmd, cwd=None, tie_to_me=False):
        import subprocess
        proc = subprocess.Popen(cmd, cwd=cwd, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        if tie_to_me:
            _tie_to_me(proc)
        return proc

    # one copy at a time: a named mutex
    def claim_single(self, name):
        import ctypes
        k32 = ctypes.windll.kernel32
        mutex = k32.CreateMutexW(None, False, name)
        if k32.GetLastError() == 183:                 # ERROR_ALREADY_EXISTS: another copy has it
            return None
        return mutex

    def release_single(self, handle):
        import ctypes
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)

    # Bluetooth
    os_label = "Windows"

    def bluetooth_devices(self):
        from platforms.win import bluetooth
        return bluetooth.devices()

    def bluetooth_switch(self, dev, on):
        from platforms.win import bluetooth
        return bluetooth.switch(dev, on)

    def open_settings(self, page):
        import os
        if page == "bluetooth-pair":
            try:
                os.startfile("ms-settings-connectabledevices:devicediscovery"); return
            except OSError:
                pass
        os.startfile("ms-settings:bluetooth")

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
