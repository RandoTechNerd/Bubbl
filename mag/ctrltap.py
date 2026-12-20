"""Tap Ctrl twice to pause or unpause Bubbl, three times to mute or unmute (2026-12-20).

The hook only watches: it never swallows a key, never blocks one and never sends one, so no other app is interrupted.
A tap is a Ctrl press and release on its own: held under 0.25 s, with no other key and no mouse button in between.
Taps must follow each other within 0.4 s, and the count is read 0.4 s after the last one, so Ctrl+C, Ctrl+V,
Ctrl+click and a held Ctrl never count. The hook runs on its own thread with its own message loop and does almost
nothing per key, so typing elsewhere is not slowed down."""
import ctypes
import os
import json
import threading
import time
from ctypes import wintypes

TAP_MAX = 0.25        # longest a tap is held
GAP_MAX = 0.40        # longest wait between one tap's release and the next press, and before the count is read

VK_LCONTROL, VK_RCONTROL, VK_CONTROL = 0xA2, 0xA3, 0x11

# The key that is tapped: twice to pause, three times to mute. "vk:0x7B" is any other key, pressed in Settings (2026-12-20).
TAP_KEYS = {"both": ((0xA2, 0xA3), "Either Ctrl"), "right": ((0xA3,), "Right Ctrl only"), "left": ((0xA2,), "Left Ctrl only"),
            "rshift": ((0xA1,), "Right Shift"), "ralt": ((0xA5,), "Right Alt"), "scroll": ((0x91,), "Scroll Lock"),
            "pause": ((0x13,), "Pause/Break")}
TAP_CHOICES = [(TAP_KEYS[k][1], k) for k in TAP_KEYS] + [("Off", "off")]
CHOICES = TAP_CHOICES                     # the old name
# The key held to talk, in push to talk. The same list is in freefall.py (PTT_KEYS).
PTT_KEYS = {"either": ((0xA2, 0xA3), "Ctrl"), "lctrl": ((0xA2,), "Left Ctrl"), "rctrl": ((0xA3,), "Right Ctrl"), "rshift": ((0xA1,), "Right Shift"),
            "ralt": ((0xA5,), "Right Alt"), "scroll": ((0x91,), "Scroll Lock"), "xbutton1": ((0x05,), "the mouse back button"),
            "xbutton2": ((0x06,), "the mouse forward button")}
# Keys that can't be the tap key: they type or do something on every press, so tapping them would get in the way.
REFUSED = {0x1B: "Escape closes things", 0x20: "Space types a space", 0x0D: "Enter sends and confirms", 0x09: "Tab moves between fields",
           0x08: "Backspace deletes", 0x5B: "the Windows key opens Start", 0x5C: "the Windows key opens Start"}


def refused(vk):
    """Why this key can't be the tap key, or "" if it can."""
    if vk in REFUSED: return REFUSED[vk]
    if 0x30 <= vk <= 0x39 or 0x60 <= vk <= 0x69: return "number keys type"
    if 0x41 <= vk <= 0x5A: return "letter keys type"
    if vk in (0x01, 0x02, 0x04): return "mouse buttons click"
    return ""


def tap_vks(choice):
    """The virtual keys a choice taps."""
    if isinstance(choice, str) and choice.startswith("vk:"):
        try: vk = int(choice[3:], 16)
        except ValueError: return ()
        return () if refused(vk) else (vk,)
    return TAP_KEYS.get(choice, ((),))[0] if choice != "off" else ()


def tap_label(choice, cfg=None):
    if isinstance(choice, str) and choice.startswith("vk:"):
        return (cfg or {}).get("ctrl_taps_name") or choice[3:]
    return dict((k, v[1]) for k, v in TAP_KEYS.items()).get(choice, "Off")


def ptt_key(cfg):
    """(the keys held to talk, their name), as in freefall.py."""
    k = (cfg or {}).get("ptt_key") or "either"
    if isinstance(k, str) and k.startswith("vk:"):
        try: return (int(k[3:], 16),), (cfg or {}).get("ptt_key_name") or k[3:]
        except ValueError: pass
    return PTT_KEYS.get(k, PTT_KEYS["either"])


def listen_mode(cfg):
    """"wake", "ptt" or "both" (Hey Bubbl, or hold the key and talk), as in freefall.py. "both" unless chosen."""
    m = (cfg or {}).get("mode")
    return m if m in ("wake", "ptt", "both") else "both"


def watched(cfg):
    """(the keys tapped, a note). One key can do both jobs in push to talk: held 0.3 s by itself it talks, tapped quickly it
    pauses or mutes, so nothing is taken away (2026-12-20: "I don't have the right CTRL")."""
    vks = tap_vks(cfg.get("ctrl_taps") or "both")
    if vks and listen_mode(cfg) in ("ptt", "both"):
        pv, pname = ptt_key(cfg)
        if set(pv) & set(vks):
            return vks, f"Hold {pname} to talk. Tap it twice to pause, three times to mute."
    return vks, ""


class Taps:
    """The counting, with no Windows in it, so the tests can feed it made-up key events.
    feed() takes each event; due() returns "pause" or "mute" once the count is settled, else None."""

    def __init__(self, keys=("both",)):
        self.keys = tuple(keys) if not isinstance(keys, str) else (tap_vks(keys) or TAP_KEYS["both"][0])
        self.down_key = None; self.down_at = 0.0; self.spoiled = False
        self.count = 0; self.last_up = 0.0

    def reset(self):
        self.down_key = None; self.spoiled = False; self.count = 0

    def key_down(self, vk, t, injected=False):
        if injected:                       # keys another program typed (Bubbl's own "press control S" included) never count
            if self.down_key is not None: self.spoiled = True
            return
        if vk in self.keys:
            if self.down_key is not None:  # held long enough to repeat, or the other Ctrl too: not a tap
                self.spoiled = True; return
            if self.count and t - self.last_up > GAP_MAX:
                self.count = 0
            self.down_key = vk; self.down_at = t; self.spoiled = False
        else:
            if vk in (VK_LCONTROL, VK_RCONTROL):   # the Ctrl that isn't watched: ignore it, but it spoils a tap in progress
                if self.down_key is not None: self.spoiled = True
                return
            self.reset()                   # any other key: Ctrl+C, or typing right after, cancels the whole thing

    def key_up(self, vk, t, injected=False):
        if self.down_key is None or vk != self.down_key:
            return
        ok = not self.spoiled and not injected and (t - self.down_at) <= TAP_MAX
        self.down_key = None; self.spoiled = False
        if ok:
            self.count += 1; self.last_up = t
        else:
            self.count = 0

    def mouse(self):
        """A mouse button went down while Ctrl was held (Ctrl+click), or between taps."""
        self.reset()

    def holding(self):
        return self.down_key is not None

    def deadline(self):
        return self.last_up + GAP_MAX if (self.count and self.down_key is None) else None

    def due(self, t):
        if not self.count or self.down_key is not None or t - self.last_up <= GAP_MAX:
            return None
        n = self.count; self.count = 0
        return {2: "pause", 3: "mute"}.get(n)


# ---- other apps that use Ctrl twice

def powertoys_find_my_mouse(check_running=True):
    """True when PowerToys is running with Find My Mouse on: it also uses a Ctrl double-tap (Left Ctrl by default)."""
    try:
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "PowerToys")
        with open(os.path.join(base, "settings.json"), encoding="utf-8") as f:
            if not (json.load(f).get("enabled") or {}).get("FindMyMouse", False):
                return False
    except Exception:
        return False
    return _running("PowerToys.exe") if check_running else True


def _running(name):
    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return False
    try:
        e = PE(); e.dwSize = ctypes.sizeof(PE)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == name.lower():
                return True
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return False


JETBRAINS = ("idea64.exe", "idea.exe", "pycharm64.exe", "pycharm.exe", "webstorm64.exe", "clion64.exe", "rider64.exe", "goland64.exe",
             "phpstorm64.exe", "rubymine64.exe", "datagrip64.exe", "dataspell64.exe", "rustrover64.exe", "studio64.exe", "jetbrains-toolbox.exe")


def _processes():
    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32; k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x2, 0); names = set()
    if not snap or snap == wintypes.HANDLE(-1).value:
        return names
    try:
        e = PE(); e.dwSize = ctypes.sizeof(PE); ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            names.add(e.szExeFile.lower()); ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return names


def conflicts(procs=None, exists=os.path.isdir):
    """Apps on this PC that also do something on Ctrl tapped twice, running or installed: their names.
    Bubbl's hook only watches, so both would react. Shown as a note in Settings; the choice is never changed for you."""
    procs = _processes() if procs is None else procs
    env = os.environ.get; found = []
    if "powertoys.exe" in procs and powertoys_find_my_mouse(check_running=False):
        found.append("PowerToys Find My Mouse")
    pf = [env("ProgramFiles", ""), env("ProgramFiles(x86)", ""), os.path.join(env("LOCALAPPDATA", ""), "Programs")]
    if any(p in procs for p in JETBRAINS) or any(exists(os.path.join(d, "JetBrains")) for d in pf if d) \
            or exists(os.path.join(env("LOCALAPPDATA", ""), "JetBrains", "Toolbox")):
        found.append("JetBrains IDEs (Run Anything)")
    if "listary.exe" in procs or any(exists(os.path.join(d, "Listary")) for d in pf if d):
        found.append("Listary")
    return found


def conflict_note(cfg, found):
    """One line for Settings when the tap key is a Ctrl and another app uses Ctrl twice too."""
    vks = tap_vks(cfg.get("ctrl_taps") or "both")
    if not found or not (set(vks) & {0xA2, 0xA3}):
        return ""
    only_pt = found == ["PowerToys Find My Mouse"]
    better = "Right Ctrl, Right Shift or Scroll Lock" if only_pt else "Right Shift or Scroll Lock"
    return f"{' and '.join(found)} also {'reacts' if len(found) == 1 else 'react'} to Ctrl twice. To keep them apart, pick {better}."


# ---- the hook

class Hook:
    """An observe-only low-level keyboard hook on its own thread. on_action("pause" | "mute") is called from that thread."""
    WM_QUIT, WM_KEYDOWN, WM_SYSKEYDOWN, WM_KEYUP, WM_SYSKEYUP = 0x0012, 0x0100, 0x0104, 0x0101, 0x0105

    def __init__(self, keys, on_action):
        self.taps = Taps(keys); self.keys = keys; self.on_action = on_action
        self.thread = None; self.tid = 0; self._proc = None; self.ok = False

    def start(self):
        self.thread = threading.Thread(target=self._run, name="ctrl-taps", daemon=True); self.thread.start()

    def stop(self):
        if self.tid:
            ctypes.windll.user32.PostThreadMessageW(self.tid, self.WM_QUIT, 0, 0)

    def _run(self):
        u = ctypes.windll.user32
        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class KB(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]
        u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]; u.CallNextHookEx.restype = LRESULT
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]; u.SetWindowsHookExW.restype = wintypes.HHOOK
        taps = self.taps

        def proc(code, wparam, lparam):
            if code == 0:                                       # read, then pass it on unchanged: never swallowed
                try:
                    k = ctypes.cast(lparam, ctypes.POINTER(KB)).contents
                    inj = bool(k.flags & 0x10)
                    if wparam in (self.WM_KEYDOWN, self.WM_SYSKEYDOWN): taps.key_down(k.vkCode, time.monotonic(), inj)
                    elif wparam in (self.WM_KEYUP, self.WM_SYSKEYUP): taps.key_up(k.vkCode, time.monotonic(), inj)
                except Exception:
                    pass
            return u.CallNextHookEx(None, code, wparam, lparam)
        self._proc = HOOKPROC(proc)
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()
        hook = u.SetWindowsHookExW(13, self._proc, None, 0)     # WH_KEYBOARD_LL
        self.ok = bool(hook)
        if not hook:
            return
        msg = wintypes.MSG()
        try:
            while True:
                now = time.monotonic(); dl = taps.deadline()
                if taps.holding() or dl is not None: wait = 10  # a tap under way: look at the mouse buttons every 10 ms
                else: wait = 0xFFFFFFFF                         # nothing going on: sleep until a key arrives
                u.MsgWaitForMultipleObjects(0, None, False, wait, 0x04FF)
                while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == self.WM_QUIT:
                        return
                    u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
                if (taps.holding() or taps.count) and any(u.GetAsyncKeyState(b) & 0x8000 for b in (1, 2, 4, 5, 6)):
                    taps.mouse()                                # Ctrl+click, or a click between the taps
                act = taps.due(time.monotonic())
                if act:
                    try: self.on_action(act)
                    except Exception: pass
        finally:
            u.UnhookWindowsHookEx(hook)
