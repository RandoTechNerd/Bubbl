"""The real Windows platform, only by looking: windows, screens, reading a window's controls, the words on the screen, saved keys,
sound devices, the Ctrl key watch. Nothing is pressed, moved, typed, copied or changed, and the person's own windows are only counted.
It opens one small window of its own for a few seconds, without taking the keyboard. Run: python tests/win_reading_check.py"""
import os, subprocess, sys, tempfile, threading, time
if sys.platform != "win32": print("skipped: not Windows"); sys.exit(0)
os.environ.update(APPDATA=tempfile.mkdtemp(prefix="bubbl_winread_"), BUBBL_PLATFORM="win"); os.environ.setdefault("FREEFALL_PORT", "47867")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path[:0] = [ROOT, os.path.dirname(ROOT)]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
bad = []
def check(name, fn):
    try: got = fn(); ok = got is not False and got is not None
    except Exception as e: ok, got = False, f"{type(e).__name__}: {e}"
    print(("PASS " if ok else "FAIL ") + name + (f"   ({got})" if not ok else "")); ok or bad.append(name)

WINDOW = r"""
import sys
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QCheckBox, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
app = QApplication(sys.argv); w = QWidget(); w.setWindowTitle("Bubbl reading check"); w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint); w.setStyleSheet("background:white; color:black; font-size:22pt")
v = QVBoxLayout(w); v.addWidget(QLabel("Purple elephants dance")); v.addWidget(QPushButton("Save the picture")); v.addWidget(QCheckBox("Dark background")); e = QLineEdit("a made-up line"); v.addWidget(e)
w.resize(520, 300); w.move(60, 60); w.show(); QTimer.singleShot(45000, app.quit); app.exec()
"""
P.set_dpi_aware(); P.thread_init(); before = P.foreground_window(); where = P.cursor_pos()
own = subprocess.Popen([sys.executable, "-c", WINDOW])
try:
    import screen, hands, ocr
    hands.DRY[0] = True                                           # and should anything try to press a key, it can't
    hwnd = 0; end = time.time() + 20
    while not hwnd and time.time() < end:
        time.sleep(0.2); hwnd = next((h for h, t in screen.list_windows() if t == "Bubbl reading check"), 0)
    time.sleep(0.6)
    check("its own window is in the list of windows", lambda: bool(hwnd))
    check("the window's place, title and program", lambda: P.window_title(hwnd) == "Bubbl reading check" and P.window_rect(hwnd)[2] > P.window_rect(hwnd)[0] and P.window_pid(hwnd) > 0)
    check("the screens and their free space", lambda: all(r > l and b > t for l, t, r, b in P.monitors()) and len(P.monitors()) > 0 and P.work_area(P.monitor_of(hwnd))[2] > 0 and P.monitor_rect(P.monitor_at(60, 60))[2] > 0)
    def controls():
        names = [str(e.get("name")) for e in screen.read(hwnd)]
        if {"Save the picture", "Dark background"} <= set(names): return True
        raise AssertionError(names)
    check("the button and the tick box are read by name", controls)
    check("Windows' text recognition reads the words off the screen", lambda: "elephants" in " ".join(x["text"] for x in ocr.read_rect(P.window_rect(hwnd))).lower())
    check("a picture of the screen", lambda: P.screen_grab(bbox=P.window_rect(hwnd), all_screens=True).getbbox() is not None)
    check("a saved key comes back, and is not kept readable", lambda: P.unprotect_secret(P.protect_secret("a made-up key")) == "a made-up key" and "made-up" not in P.protect_secret("a made-up key"))
    check("speakers, microphones and the volume are read", lambda: (__import__("sysctl").volume() is not None) and isinstance(__import__("sysctl").devices(0), list))
    check("the list of Bluetooth devices is asked for", lambda: isinstance(P.bluetooth_devices(), list))
    check("Desktop, Documents and Videos are found", lambda: all(os.path.isdir(P.home_folder(k)) for k in ("desktop", "documents", "videos")))
    def keys():
        from mag import ctrltap
        h = ctrltap.Hook((0xA2, 0xA3), lambda act: None); h.start(); end = time.time() + 4
        while not h.ok and time.time() < end: time.sleep(0.05)
        ok = h.ok; h.stop(); h.thread.join(4)
        return ok and not h.thread.is_alive()
    check("the Ctrl key watch starts and stops", keys)
    check("the keyboard and the pointer were left alone", lambda: hands.ACTS[0] == 0)
finally:
    own.kill()
print("FAILED: " + "; ".join(bad) if bad else "ALL PASS"); sys.stdout.flush(); os._exit(1 if bad else 0)
