"""An observe-only low-level keyboard hook on the calling thread (moved here from mag/ctrltap.py's Hook)."""
import ctypes
import time
from ctypes import wintypes

WM_QUIT, WM_KEYDOWN, WM_SYSKEYDOWN, WM_KEYUP, WM_SYSKEYUP = 0x0012, 0x0100, 0x0104, 0x0101, 0x0105


def watch(on_key, on_tick, busy, started, handle):
    u = ctypes.windll.user32
    LRESULT = ctypes.c_ssize_t
    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

    class KB(ctypes.Structure):
        _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]
    u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]; u.CallNextHookEx.restype = LRESULT
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]; u.SetWindowsHookExW.restype = wintypes.HHOOK

    def proc(code, wparam, lparam):
        if code == 0:                                       # read, then pass it on unchanged: never swallowed
            try:
                k = ctypes.cast(lparam, ctypes.POINTER(KB)).contents
                inj = bool(k.flags & 0x10)
                if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN): on_key(True, k.vkCode, inj)
                elif wparam in (WM_KEYUP, WM_SYSKEYUP): on_key(False, k.vkCode, inj)
            except Exception:
                pass
        return u.CallNextHookEx(None, code, wparam, lparam)
    hookproc = HOOKPROC(proc)                               # kept alive for as long as the hook is in
    tid = ctypes.windll.kernel32.GetCurrentThreadId()
    handle["stop"] = lambda: u.PostThreadMessageW(tid, WM_QUIT, 0, 0)
    hook = u.SetWindowsHookExW(13, hookproc, None, 0)       # WH_KEYBOARD_LL
    started(bool(hook))
    if not hook:
        return
    msg = wintypes.MSG()
    try:
        while True:
            wait = 10 if busy() else 0xFFFFFFFF             # a tap under way: look again every 10 ms; else sleep until a key
            u.MsgWaitForMultipleObjects(0, None, False, wait, 0x04FF)
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == WM_QUIT:
                    return
                u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
            on_tick()
    finally:
        u.UnhookWindowsHookEx(hook)


def watch_wheel(on_turn, handle):
    """A watch-only low-level mouse hook: on_turn() when the wheel turns (moved here from voice.WheelWatch)."""
    u = ctypes.windll.user32; LRESULT = ctypes.c_ssize_t
    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]; u.CallNextHookEx.restype = LRESULT
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]; u.SetWindowsHookExW.restype = wintypes.HHOOK

    def proc(code, wparam, lparam):
        if code == 0 and wparam in (0x020A, 0x020E):         # WM_MOUSEWHEEL, WM_MOUSEHWHEEL
            on_turn()
        return u.CallNextHookEx(None, code, wparam, lparam)
    hookproc = HOOKPROC(proc)
    tid = ctypes.windll.kernel32.GetCurrentThreadId()
    handle["stop"] = lambda: u.PostThreadMessageW(tid, WM_QUIT, 0, 0)
    hook = u.SetWindowsHookExW(14, hookproc, None, 0)        # WH_MOUSE_LL
    if not hook:
        return
    msg = wintypes.MSG()
    try:
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
    finally:
        u.UnhookWindowsHookEx(hook)
