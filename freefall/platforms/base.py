"""What Bubbl needs from the operating system, in one place.

Each platform (win, mac, fake) is a subclass of Platform. Bubbl's own modules (hands, screen, appdir, mag/base) ask the
platform through `from platforms import P` and keep their logic to themselves: which window a spoken name means, how
fast to type, what to keep when a window has too many controls. Only the asking is here.

Shared vocabulary, so the logic above does not change between platforms:

- A window is an int handle. On Windows it is the HWND; on a Mac the CGWindowID. 0 or None is "none".
- Rectangles are (left, top, right, bottom), top-left origin: raw pixels on Windows, points on a Mac (the space Quartz
  events, Accessibility, CGWindowList and Qt all share; a Retina screen has two pixels to a point).
- Keys are Windows virtual-key codes (hands.VK). Bubbl was written against them; another platform maps them to its own.
- Input goes in batches of events, sent together (so Ctrl+S arrives as one chord, never as Ctrl, a pause, then S):
    ("key", vk, scan, flags)     flags as SendInput: 1 extended, 2 key up, 4 scan is a UTF-16 code unit (a typed character)
    ("mouse", flags, data)       flags as SendInput: 2/4 left down/up, 8/16 right, 32/64 middle, 0x800 wheel, 0x1000 sideways
                                 wheel; data is the wheel turn in 1/120ths of a notch
    ("move", x, y)               a real pointer move to x, y (counted as the person being here, unlike set_cursor_pos)
- Clipboard formats are named by the numbers Windows gives them: CF_TEXT 13 (text), CF_DIB 8 (a picture, as a BMP without
  its 14-byte file header), CF_HDROP 15 (copied files, as a DROPFILES block).
- A control read from a window is a dict: {"role", "name", "rect", "value"} (screen.py adds "id").

Anything a platform cannot do yet raises NotImplementedError naming the method, so a missing piece shows up as itself.
"""
import os

CF_TEXT, CF_DIB, CF_HDROP = 13, 8, 15


class Platform:
    name = "base"

    # What people here call these things, for Bubbl's replies.
    computer, system, bin, notepad = "PC", "Windows", "Recycle Bin", "Notepad"

    def _todo(self, what):
        raise NotImplementedError(f"{what} is not available on this platform ({self.name}) yet")

    # ------------------------------------------------------------------ where Bubbl keeps its things
    def data_root(self):
        """The folder that holds Bubbl's own folder ("Bubbl"). APPDATA, when set, wins on every platform: the tests point
        it at a throwaway folder so a test run never touches the person's own settings. BUBBL_DATA wins over that: a second
        copy of Bubbl, kept beside the one in daily use, has its settings, notes and keys to itself, while every program it
        opens still finds its own in APPDATA."""
        return os.environ.get("BUBBL_DATA") or os.environ.get("APPDATA") or self.default_data_root()

    def default_data_root(self):
        return os.path.expanduser("~")

    def home_folder(self, kind):
        """Where one of the person's own folders really is. kind: documents, desktop, downloads, music, pictures, videos."""
        return os.path.join(os.path.expanduser("~"), kind.title())

    # ------------------------------------------------------------------ the desktop's files (tidy.py)
    def move_item(self, src, dst):
        """Move a file or folder to another name on the same disk. Never over something: FileExistsError when dst is there.
        Never by copying: OSError when dst is on another disk. The contents are not read, so size does not matter."""
        if os.path.lexists(dst):
            raise FileExistsError(17, "there is already something by that name", dst)
        os.rename(src, dst)

    slow_desktop = False        # True where the desktop shows a moved file seconds late (a Mac's Finder looks about every four)

    def desktop_icons(self):
        """[(the name shown under it, (l, t, r, b) of its picture)] for every icon on the desktop that can be seen, in the same
        coordinates as window_rect. Only looks. [] when it cannot be read (no permission, icons hidden)."""
        return []

    def desktop_changed(self, *folders):
        """Tell the desktop these folders have just changed, so it looks sooner. Never waits."""

    def wallpaper(self, rect):
        """A picture (PIL, RGB, the size of rect) of what lies behind the icons in rect, with no icon or window in it, or None."""
        return None

    def file_picture(self, path, size=256):
        """PNG bytes of the small picture the system shows for a file that is not a picture itself (a film's first frame), or
        None. May take a second: never on a thread that draws."""
        return None

    # ------------------------------------------------------------------ start-up
    def set_dpi_aware(self):
        """Work in raw pixels, so rectangles read from windows and the pointer agree."""

    def restore_cursors(self):
        """Put the system's own pointers back, in case a crash left one hidden (the lens hides it while it shows its own)."""

    def thread_init(self):
        """Called first thing on a new thread that will read windows (Windows: COM)."""

    # ------------------------------------------------------------------ keyboard and mouse
    def send_input(self, events):
        """Send a batch of input events (see the module notes) as one."""
        self._todo("send_input")

    def cursor_pos(self):
        """(x, y) of the pointer."""
        self._todo("cursor_pos")

    def set_cursor_pos(self, x, y):
        """Put the pointer at x, y (just placed: apps do not see it as the mouse moving)."""
        self._todo("set_cursor_pos")

    def is_key_down(self, vk):
        """Is this key held right now?"""
        self._todo("is_key_down")

    def key_down_or_pressed(self, vk):
        """Is this key held now, or was it pressed since the last time anyone asked? (One question, asked once: on Windows
        asking clears the "pressed since" half, so is_key_down then this would lose a quick tap.)"""
        self._todo("key_down_or_pressed")

    def vk_from_native(self, code):
        """The Windows virtual-key code for a key code as this platform's own events give it (Qt's nativeVirtualKey)."""
        return code

    def key_for_char(self, ch):
        """(vk, shift) for the key that types ch on this keyboard layout, or None when no plain key does."""
        self._todo("key_for_char")

    # ------------------------------------------------------------------ clipboard
    def clipboard_set(self, fmt, data, private=True):
        """Replace the clipboard with one format. private keeps it out of clipboard history and cloud sync. True if done."""
        self._todo("clipboard_set")

    def clipboard_text(self):
        """The text on the clipboard, or None."""
        self._todo("clipboard_text")

    def clipboard_snapshot(self):
        """Everything worth putting back afterwards (text, picture, files): {fmt: data}."""
        self._todo("clipboard_snapshot")

    def clipboard_restore(self, snap):
        """Put back what clipboard_snapshot saw. An empty snapshot leaves the clipboard empty."""
        self._todo("clipboard_restore")

    # ------------------------------------------------------------------ windows
    def top_windows(self, minimised=False):
        """Visible top-level windows, front first. minimised=True includes minimised ones."""
        self._todo("top_windows")

    def foreground_window(self):
        """The window with the keyboard, or 0."""
        self._todo("foreground_window")

    def window_title(self, hwnd):
        self._todo("window_title")

    def window_class(self, hwnd):
        """The kind of window, as the platform names it ("Notepad", "Chrome_WidgetWin_1"); "" if it has none."""
        self._todo("window_class")

    def is_dialog(self, hwnd):
        """Is it a dialog box (a prompt, a "save changes?" box) rather than an ordinary window?"""
        return False

    def window_app(self, hwnd):
        """The name of the app the window belongs to, where titles leave it out (a Mac: a Finder window is titled with its
        folder, System Settings with its page). "" where the title carries it, as on Windows."""
        return ""

    def can_minimise(self, hwnd):
        """Is it a window a person could minimise now? Not the desktop, a full-screen Mac window, or a window that is
        listed but not really showing."""
        return True

    def window_pid(self, hwnd):
        """The process that owns the window."""
        self._todo("window_pid")

    def window_rect(self, hwnd):
        self._todo("window_rect")

    def window_owner(self, hwnd):
        """The window this one belongs to (a dialog's parent), or 0."""
        self._todo("window_owner")

    def window_at(self, x, y):
        """The top-level window under the point, or 0."""
        self._todo("window_at")

    def is_window(self, hwnd):
        """Does it still exist and show?"""
        self._todo("is_window")

    def is_minimised(self, hwnd):
        self._todo("is_minimised")

    def is_maximised(self, hwnd):
        self._todo("is_maximised")

    def activate(self, hwnd):
        """Bring the window to the front and give it the keyboard. True if it got there."""
        self._todo("activate")

    def show_window(self, hwnd, how):
        """how: "minimize", "maximize" or "restore"."""
        self._todo("show_window")

    def close_window(self, hwnd):
        """Ask the window to close, the way its own close button does (it may still ask about unsaved work)."""
        self._todo("close_window")

    def move_window(self, hwnd, x, y, w, h, activate=False):
        """Move and size a window without changing which window is in front."""
        self._todo("move_window")

    # ------------------------------------------------------------------ screens
    def monitor_at(self, x, y):
        """The screen nearest the point, as a handle."""
        self._todo("monitor_at")

    def monitor_of(self, hwnd, nearest=True):
        """The screen the window is mostly on. nearest=False gives None when it is on no screen at all."""
        self._todo("monitor_of")

    def work_area(self, monitor):
        """The usable part of a screen (without the taskbar or menu bar), or None."""
        self._todo("work_area")

    def monitor_rect(self, monitor):
        """The whole of a screen, taskbar or menu bar included, or None."""
        self._todo("monitor_rect")

    def monitors(self):
        """The work areas of every screen, left to right: [(left, top, right, bottom)]. Never empty."""
        self._todo("monitors")

    def frame_margins(self, hwnd):
        """(left, top, right, bottom): how far a window's rectangle reaches past the edges you can see (Windows 10 and 11
        draw an invisible border round most windows). Placing a window by its visible edges takes these off."""
        return 0, 0, 0, 0

    def screen_grab(self, bbox=None, all_screens=True):
        """A picture (PIL, RGB) of part of the screen, one picture pixel per screen unit, so a spot in it is a spot on the
        screen. bbox None: every screen (all_screens) or the main one."""
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=bbox, all_screens=all_screens).convert("RGB")

    def element_at(self, x, y):
        """(rect, name) of the smallest control under the point, from the accessibility layer, or None."""
        return None

    # ------------------------------------------------------------------ the person
    def idle_seconds(self):
        """How long since the person last touched the mouse or keyboard."""
        return 0.0

    def watch_keys(self, on_key, on_tick, busy, started, handle):
        """Watch every key pressed anywhere, without ever swallowing, changing or sending one, on the calling thread, until
        handle["stop"]() is called (from any thread). on_key(down, vk, injected) for each key (vk as Windows numbers it;
        injected: typed by a program, Bubbl included, not by a person). on_tick() after each key, and every 10 ms while
        busy() is true. started(ok) is called once: False when the watch could not be set up (on a Mac: no Input
        Monitoring permission), and then this returns at once."""
        started(False)

    def watch_wheel(self, on_turn, handle):
        """Like watch_keys, for the mouse wheel: on_turn() each time it turns, either way, until handle["stop"]()."""

    # ------------------------------------------------------------------ sounds
    def beep(self, freq, ms):
        """A plain tone, played to the end before this returns (as Windows' Beep)."""

    def play_sound(self, path):
        """Play a WAV file in the background."""

    # ------------------------------------------------------------------ other programs
    def start_detached(self, cmd, cwd=None, tie_to_me=False):
        """Start a program of Bubbl's own (the lens) on its own: no console, not holding this process's output open.
        tie_to_me: it ends when this process ends (a test's copy). Returns the Popen."""
        import subprocess
        import sys
        if tie_to_me:                                  # under a tether that ends it when this process is gone (tether.py)
            tether = ["--tether"] if getattr(sys, "frozen", False) else [os.path.join(os.path.dirname(os.path.abspath(__file__)), "tether.py")]
            cmd = [sys.executable, *tether, str(os.getpid()), *cmd]
        return subprocess.Popen(cmd, cwd=cwd, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def no_console(self):
        """True when nobody can see what this process prints although it has somewhere to print to (a Mac app opened from
        Finder prints into /dev/null; on Windows sys.stdout is None instead)."""
        return False

    def reveal(self, path):
        """Show a file or folder in the file manager, picked out in its folder."""
        self._todo("reveal")

    def open_place(self, target):
        """Open a view with no ordinary path ("shell:RecycleBinFolder", the Recent files) in the file manager. OSError if there is none."""
        self._todo("open_place")

    def trash(self, path):
        """Move a file or folder to the Recycle Bin or Trash, never a permanent delete. True if it went."""
        self._todo("trash")

    def empty_trash(self):
        """Empty the Recycle Bin or Trash (the caller has asked first)."""
        self._todo("empty_trash")

    def new_note(self):
        """A new, empty page in the computer's plain editor (Notepad, TextEdit), in front. Its window, or 0."""
        import os, time
        before = set(self.top_windows()); os.startfile("notepad.exe")
        for _ in range(30):
            time.sleep(0.25)
            h = next((h for h in self.top_windows() if h not in before and self.window_title(h).endswith("Notepad")), 0)
            if h: return h
        return 0

    def keep_awake(self, on):
        """Keep the screen from sleeping while on."""

    def power(self, what):
        """"sleep", "restart" or "shut down" (the caller has asked first)."""
        self._todo("power")

    # ------------------------------------------------------------------ one copy at a time
    def claim_single(self, name):
        """Claim a name machine-wide for this run ("FreeFall.Steerer.Running"). A handle, or None when another running
        copy holds it already. Let go with release_single, or by exiting."""
        return object()

    def release_single(self, handle):
        pass

    # ------------------------------------------------------------------ Bluetooth
    os_label = "the system"          # how replies name the operating system ("Windows wouldn't let me...")

    def bluetooth_devices(self):
        """The paired devices: [{"name", "connected", "cod", "address", "_dev"}]. [] when there is no Bluetooth.
        cod is the device's Bluetooth class of device (bluetooth.kind_of reads it); _dev is the platform's own handle."""
        return []

    def bluetooth_switch(self, dev, on):
        """Connect (on) or disconnect a paired device. (worked, error code)."""
        self._todo("bluetooth_switch")

    def open_settings(self, page):
        """Open the system's settings at a page: "bluetooth", or "bluetooth-pair" (adding a new device)."""
        self._todo("open_settings")

    # ------------------------------------------------------------------ what the system must allow
    def permissions(self):
        """What the system has to allow before Bubbl can work: [{"key", "name", "why", "ok": True/False/None (not asked
        yet)}], and "app": the app the person allows it for. Nothing on Windows, which asks for none of these."""
        return []

    def request_permission(self, key):
        """Ask for one of permissions() (the system's own prompt) and open the settings page where it is turned on."""

    def fresh_permissions(self):
        """{key: True/False/None} as a newly started copy sees it: a running one may not be told of a switch until it is reopened."""
        return {}

    def reopen_app(self):
        """Open the installed app again as soon as this copy has closed. False when there is no installed app to open."""
        return False

    def later_permissions(self):
        """One or two sentences: what the system asks for only when a feature is first used."""
        return ""

    # ------------------------------------------------------------------ screen recordings (screenrec.py)
    def record_screen(self, path, most_seconds, log_path):
        """Start the system's own screen recorder (the screen, never the camera; no sound) into path, ending by itself after
        most_seconds. Returns a handle (a dict saved as JSON, so a reloaded Bubbl can stop it), or None when the system has
        no recorder Bubbl can start without the person picking an area: then Bubbl records the screen itself. Raises
        RuntimeError with the reason when the recorder refuses."""
        return None

    def recording_alive(self, handle):
        return False

    def stop_recording(self, handle):
        """End a recording record_screen started and let it be saved. True once the file is there."""
        return False

    def recording_ext(self):
        """The file type the system's own recorder writes."""
        return ".mp4"

    # ------------------------------------------------------------------ reading what is in a window
    def prepare_reading(self):
        """Load what reading windows needs. screen.py calls it on import, so the cost is paid at start-up."""

    def controls(self, hwnd, rich, seen, texts):
        """The visible, enabled, named controls of one window, as dicts (see the module notes). Never a password field.
        rich=True adds plain text on the page. seen is a set of (role, name, rect) already taken (add to it); texts is how
        many text lines are already taken (the platform stops adding them at 90)."""
        self._todo("controls")

    def focus_box(self, hwnd):
        """The panel the keyboard is in, when it is part of the window rather than all of it (a compose box, a dialog),
        as a rectangle, or None."""
        return None

    def focused_text(self, limit=3000):
        """The words in whatever has the keyboard (never a password)."""
        return ""

    def ui_client(self):
        """Windows only: the UI Automation client itself, for the places that still talk to it directly (edits, mailfields,
        seek, keyspeak...). They move behind controls() and friends as they are ported; other platforms never have one."""
        self._todo("ui_client")

    # ------------------------------------------------------------------ speaking
    def speech_voice(self):
        """The system's own text-to-speech voice, made on (and belonging to) the calling thread, or None if there is none.
        It answers as Windows' SAPI SpVoice does: Rate, Voice, GetVoices(), Speak(text, flags), WaitUntilDone(ms)."""
        return None

    # ------------------------------------------------------------------ secrets
    def protect_secret(self, text):
        """Encrypt a secret so only this user on this computer can read it back. Returns hex, or "" on failure."""
        self._todo("protect_secret")

    def unprotect_secret(self, hexed):
        """Read back a protect_secret result. "" if it cannot be read."""
        self._todo("unprotect_secret")
