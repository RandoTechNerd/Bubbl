"""OK Zoomer's shared ground: names and versions, key codes, option lists, colours, the log, and Bubbl's settings file."""
import sys
import ctypes
import os
import time
import json


# ==========================================
# 1. CONSTANTS
# ==========================================
APP_NAME = "Bubbl"


BUBBL_VERSION = "0.4.3"   # keep in step with freefall/installer.nsi
BUBBL_STAGE = " beta" if sys.platform == "darwin" else ""      # the Mac version goes out as a beta: "Bubbl beta", "0.4.3 beta"
BUBBL_LABEL = BUBBL_VERSION + BUBBL_STAGE


OKZ_REPO = "https://github.com/RandoTechNerd/OK-Zoomer-Pointer"


APP_ID = "RandoTechNerd.OKZoomer.Live.V4"


# A test copy (its own FREEFALL_PORT or FREEFALL_INSTANCE) keeps its own log and its own registry settings, so a test run
# never writes the person's bubble home, sizes or anything else into the copy they are using.
INSTANCE = os.environ.get("FREEFALL_INSTANCE", "") or ("" if os.environ.get("FREEFALL_PORT", "47800") in ("", "47800") else "port" + os.environ.get("FREEFALL_PORT", ""))
LOG_FILE = "OK_ZOOMER_LOG.txt" if not INSTANCE else f"OK_ZOOMER_LOG_{INSTANCE}.txt"
SETTINGS_SCOPE = ("RTN", "OK_Zoomer_Supreme_V3" + (f"_{INSTANCE}" if INSTANCE else ""))


# The folder Bubbl lives in: magnifier.py's own (one up from mag/), or the installed exe's. Everything mag/ looks up
# beside it (freefall/icons, freefall/images.py, bubble.ico) is found from here: the split into mag/ moved the code a
# folder down, and the icons (the crossed-out microphone among them) went missing in the source copy (2026-12-18).
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# The operating system is asked through freefall/platforms (bundled in the installed exe, beside this folder in the source copy).
if os.path.isdir(os.path.join(APP_DIR, "freefall")) and os.path.join(APP_DIR, "freefall") not in sys.path:
    sys.path.append(os.path.join(APP_DIR, "freefall"))
from platforms import P  # noqa: E402


VERSION = "v4.0"


VK_ALT, VK_SHIFT, VK_MBUTTON = 0x12, 0x10, 0x04


VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT = 0x26, 0x28, 0x25, 0x27


VK_CONTROL = 0x11


VK_0, VK_1, VK_2, VK_3, VK_4, VK_8 = 0x30, 0x31, 0x32, 0x33, 0x34, 0x38


VK_NUM0, VK_NUM1, VK_NUM2, VK_NUM3, VK_NUM4, VK_NUM8 = 0x60, 0x61, 0x62, 0x63, 0x64, 0x68


STYLE_NORMAL, STYLE_HIDDEN, STYLE_LASER, STYLE_CROSSHAIR = 0, 1, 2, 3


CAP_STEALTH, CAP_PRESENTATION, CAP_LIVE = 0, 1, 2


SHAPE_CIRCLE, SHAPE_SQUARE, SHAPE_RECTANGLE = 0, 1, 2


# AI Follow: local apps (e.g. the Bubbl voice steerer) send JSON datagrams to this UDP port on
# 127.0.0.1 to point the lens at something. See freefall/README.md for the message format.
REMOTE_PORT = int(os.environ.get("FREEFALL_PORT", 47800))   # FREEFALL_PORT lets a second copy run beside an installed one, for testing


BUD_TIME = 0.34   # seconds the pointer bubble takes to pull away from the home bubble


AI_LAG = 3   # frames the native lens trails the painted bubble (see _ai_tick)


AI_COLOR = "#7DD3FC"   # the pale blue accent from the VidShrink page


# How visible Bubbl is while it works: the "presence" setting, 0 to 4.
FF_PRESENCE = ("Out of sight: works in the background and tells you when it is done",
               "Quiet: stays where you are and says each step in the bubble",
               "Normal: brings the app forward and points at what it presses",
               "Show me: zooms in closer and ripples on every step",
               "Front and centre: fills the screen, biggest zoom, nothing missed")


# The three to know. The list in settings is longer and keeps itself up to date: mag/modelpick.py.
FF_MODELS = (("Opus 5.6 (balanced)", "claude-opus-5-6"), ("Fable 5.2 (most capable)", "claude-fable-5-2"), ("Haiku 5.5 (fastest)", "claude-haiku-5-5"))


# One slider from fastest to most careful. Each stop sets the knobs that already exist, so they can still be changed one at a time.
# (Which models there are, their prices and stand-ins: freefall/aimodels.py. mag/modelpick.py brings these up to date.)
FF_SPEED = (("Fastest: no pause before clicks, quick listening, the fastest model, least checking",
             {"pace": "fast", "careful_speech": False, "fast_lane": True, "model": "claude-haiku-5-5", "effort": "low"}),
            ("Quick: barely pauses, quick listening, a quick model for short requests",
             {"pace": "fast", "careful_speech": False, "fast_lane": True, "model": "claude-opus-5-6", "effort": "low"}),
            ("Balanced: shows each step, careful listening, quick model only for short requests",
             {"pace": "show", "careful_speech": True, "fast_lane": True, "model": "claude-opus-5-6", "effort": "low"}),
            ("Careful: shows each step, careful listening, the main model for everything, thinks a little longer",
             {"pace": "show", "careful_speech": True, "fast_lane": False, "model": "claude-opus-5-6", "effort": "medium"}),
            ("Most accurate: the most capable model, thinks longest, slowest and costs the most",
             {"pace": "show", "careful_speech": True, "fast_lane": False, "model": "claude-fable-5-2", "effort": "high"}))


# Which AI makes changes to Bubbl itself ("improve yourself"): the setups in freefall/aisetups.py, by their ids there.
FF_IMPROVE = (("Automatic: find what is here, and ask if there's a choice", ""), ("Claude Code", "claude"), ("Codex", "codex"), ("OpenCode", "opencode"), ("Gemini CLI (needs a Gemini key)", "gemini"),
              ("T3 Code (uses the coding tool T3 runs)", "t3"), ("A local model (Ollama or LM Studio)", "local"), ("My AI key above (costs money each time)", "api"), ("I'll run my own tool by hand", "hand"),
              ("My own command (self_edit_cmd in the settings file)", "custom"))


# Spoken replies. The Windows voice needs nothing; the others are natural voices that run on this PC (fetched once, about 115 MB).
FF_VOICES = ((("Mac voice" if sys.platform == "darwin" else "Windows voice") + " (built in, nothing to fetch)", "windows"), ("Deep narrator: low, slow and warm", "deep"),
             ("Warm companion: soft, close and friendly", "warm"), ("Bright helper: clear and upbeat", "bright"),
             ("Storyteller: calm British, rich and even", "storyteller"), ("Gentle guide: soft British, light and kind", "gentle"))


# What a click on the bubble does. Right-click is always the quick menu.
FF_CLICKS = (("Mute or unmute", "mute"), ("Pause, or carry on", "pause"), ("Open the quick menu", "menu"), ("Open Settings", "settings"),
             ("Show my sticky notes", "notes"), ("Show my clips", "clips"), ("Take a screenshot", "screenshot"), ("Read this page to me", "read"),
             ("Stop what it is doing", "stop"), ("Nothing", "none"))


FF_CLICK_DEFAULTS = {"click_double": "mute", "click_triple": "pause", "click_middle": "notes"}


INK, INK_TEXT = (6, 8, 12), "#EEF3F9"   # VidShrink's near-black and its off-white text


RAINBOW_COLORS = ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#0000FF", "#4B0082", "#9400D3", "#FFC0CB", "#39FF14"]


def log_msg(msg):
    try:
        with open(LOG_FILE, "a") as f: f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except: pass


def is_key_pressed(vk):
    try: return P.is_key_down(int(vk))
    except: return False


def cursor_phys():
    return P.cursor_pos()


def protect(text):
    """Encrypt a secret so only this account on this computer can read it back (Windows DPAPI). Returns hex."""
    return P.protect_secret(text)


def ff_dir():
    root = P.data_root(); d = os.path.join(root, "Bubbl")
    if not os.path.isdir(d) and os.path.isdir(os.path.join(root, "FreeFall")):          # renamed from FreeFall: copy its folder across once
        import shutil; tmp = d + ".moving-%d" % os.getpid()
        try: shutil.copytree(os.path.join(root, "FreeFall"), tmp, ignore=shutil.ignore_patterns("*.tmp", "log.txt")); os.rename(tmp, d)
        except OSError: shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(d, exist_ok=True); return d


def ff_load():
    try:
        import settingsfile; return settingsfile.load(os.path.join(ff_dir(), "settings.json"))
    except Exception: return {}


def ff_save(changes):
    try:
        import settingsfile; settingsfile.update(os.path.join(ff_dir(), "settings.json"), changes)
    except Exception as e: log_msg(f"Bubbl settings save error: {e}")


if getattr(sys, "frozen", False): LOG_FILE = os.path.join(ff_dir(), "log.txt")   # the install folder may not be writable


def set_dpi_aware():
    P.set_dpi_aware()


def restore_cursors(): P.restore_cursors()


def mac_app_name():
    """Called before the QApplication is made. On a Mac the lens is a plain Python process, so the Dock and the menu bar
    called it "python3.12": it takes Bubbl's name instead. Nothing to do on Windows."""
    if sys.platform != "darwin":
        return
    # Qt brings the whole app to the front whenever one of its windows is raised. The bubble raises itself each time it
    # changes, so it kept taking the keyboard from whatever the person was typing in. Raised, never activated.
    os.environ["QT_MAC_SET_RAISE_PROCESS"] = "0"
    try:
        from Foundation import NSBundle
        info = NSBundle.mainBundle().infoDictionary()
        info["CFBundleName"] = info["CFBundleDisplayName"] = "Bubbl" + BUBBL_STAGE
    except Exception as e:
        log_msg(f"APP NAME: {e}")


def mac_menu_bar_only():
    """Called once the QApplication is made. On Windows the lens lives in the tray, never on the taskbar; on a Mac that is
    the menu bar, with no Dock icon (an "accessory" app, as menu-bar utilities are). Its windows still show and take the
    keyboard when asked."""
    if sys.platform != "darwin":
        return
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except Exception as e:
        log_msg(f"MENU BAR ONLY: {e}")


def keep_tool_windows_shown(app):
    """macOS hides a tool window (Qt.Tool: the bubble, its cards, the outlines, the menus) whenever its app is not the one
    in front, so the bubble vanished as soon as the person clicked anywhere else. Each one is told to stay as it is shown.
    Nothing to do on Windows."""
    if sys.platform != "darwin":
        return
    from PyQt6.QtCore import QObject, QEvent, Qt
    if app.platformName() != "cocoa":
        return              # off screen (tests) a window id is no NSView: treated as one, the lens crashed (2026-12-21)

    class _Keep(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Show and getattr(obj, "isWindow", None) and obj.isWindow() \
                    and obj.windowType() == Qt.WindowType.Tool:
                try:
                    import objc
                    view = objc.objc_object(c_void_p=int(obj.winId()))
                    win = view.window()
                    if win is not None:
                        win.setHidesOnDeactivate_(False)
                except Exception as e:
                    log_msg(f"TOOL WINDOW: could not keep {type(obj).__name__} shown: {e}")
            return False

    app._keep_tool_windows = _Keep(app)               # kept on the app, so it lives as long as the app does
    app.installEventFilter(app._keep_tool_windows)


def create_blank_cursor():
    and_mask = (ctypes.c_ubyte * 128)(*(0xFF for _ in range(128)))
    xor_mask = (ctypes.c_ubyte * 128)(*(0x00 for _ in range(128)))
    return ctypes.windll.user32.CreateCursor(None, 0, 0, 32, 32, and_mask, xor_mask)


QUICK_QSS = """
QMenu { background:#0B0E14; color:#EEF3F9; border:1px solid rgba(125,211,252,110); border-radius:12px; padding:7px; font-family:'Segoe UI'; font-size:10.5pt; }
QMenu::item { padding:6px 26px 6px 26px; border-radius:7px; }
QMenu::item:selected { background:rgba(125,211,252,60); }
QMenu::item:disabled { color:#8D9BB0; }
QMenu::separator { height:1px; background:rgba(255,255,255,30); margin:6px 8px; }
QMenu::indicator { width:11px; height:11px; left:8px; border-radius:6px; border:1.5px solid rgba(190,235,255,150); }
QMenu::indicator:checked { background:#7DD3FC; }
"""


def force_foreground(hwnd):
    """Bring one of our own windows to the front with the keyboard. Windows lets only the app being used do that, so when it
    says no, this joins that app's input for a moment (which it allows), asks again, and lets go."""
    u = ctypes.windll.user32
    try:
        if u.SetForegroundWindow(hwnd): return True
        fg = u.GetForegroundWindow(); me = ctypes.windll.kernel32.GetCurrentThreadId(); other = u.GetWindowThreadProcessId(fg, None) if fg else 0
        joined = bool(other and other != me and u.AttachThreadInput(me, other, True))
        try: u.BringWindowToTop(hwnd); ok = bool(u.SetForegroundWindow(hwnd))
        finally:
            if joined: u.AttachThreadInput(me, other, False)
        return ok
    except Exception as e: log_msg(f"FOREGROUND ERROR: {e}"); return False


# The end of setup, and Settings > Privacy: what Bubbl listens for, what it keeps, what it sends, where to find more.
READY_LINES = (
    "You're set up. Say \"Hey Bubbl\", or hold Ctrl and talk. Then I stay awake for a few minutes.",
    "Room audio stays on this computer for 1 hour, then it's deleted.",
    "In AI mode, only what you say to me goes to your AI provider. Basic mode sends nothing to AI.",
    "Right-click the bubble for Settings and more.",
)
SITE_URL = "https://bubbl.my"
CONTACT_URL = "https://github.com/RandoTechNerd/Bubbl/issues"      # the contact route the FAQ already gives


def recent_audio_dir():
    return os.path.join(ff_dir(), "recent")


PANEL_QSS = """
QWidget { color:#EEF3F9; background:transparent; font-family:'Segoe UI'; font-size:10.5pt; }
QPushButton { background:rgba(255,255,255,20); border:1px solid rgba(125,211,252,95); border-radius:15px; padding:6px 16px; }
QPushButton:hover { background:rgba(255,255,255,40); }
QPushButton:checked { background:rgba(125,211,252,70); border-color:rgba(190,235,255,200); }
QRadioButton, QCheckBox { spacing:9px; padding:3px 0; }
QRadioButton::indicator { width:13px; height:13px; border-radius:8px; border:1.5px solid rgba(190,235,255,170); background:transparent; }
QRadioButton::indicator:checked { background:#7DD3FC; border:3px solid #10202E; outline:none; }
QCheckBox::indicator { width:13px; height:13px; border-radius:4px; border:1.5px solid rgba(190,235,255,170); background:transparent; }
QCheckBox::indicator:checked { background:#7DD3FC; border:3px solid #10202E; }
QLabel#head { color:#7DD3FC; font-weight:600; margin-top:8px; }
QLabel#title { font-size:17pt; font-weight:800; }
QComboBox { background:rgba(255,255,255,16); border:1px solid rgba(125,211,252,90); border-radius:15px; padding:5px 14px; }
QComboBox:hover { background:rgba(255,255,255,30); }
QComboBox::drop-down { border:none; width:26px; subcontrol-origin:padding; subcontrol-position:center right; }
QComboBox::down-arrow { image:url(%ARROW%); width:12px; height:8px; margin-right:12px; }
QComboBox QAbstractItemView { background:#0B1220; color:#EEF3F9; selection-background-color:#1E3A52; }
QLineEdit { background:rgba(255,255,255,16); border:1px solid rgba(125,211,252,90); border-radius:15px; padding:5px 14px; selection-background-color:#7DD3FC; }
QLineEdit:focus { border-color:rgba(190,235,255,220); }
QPushButton#sidetab { text-align:left; background:transparent; border:1px solid transparent; border-radius:12px; padding:8px 12px; color:#B9C6D8; }
QPushButton#sidetab:hover { background:rgba(255,255,255,22); color:#EEF3F9; }
QPushButton#sidetab:checked { background:rgba(125,211,252,58); border-color:rgba(190,235,255,130); color:#FFFFFF; font-weight:600; }
QPushButton#sidetab:focus { border-color:rgba(190,235,255,220); }
QScrollArea { border:none; }
QScrollBar:vertical { background:transparent; width:8px; }
QScrollBar::handle:vertical { background:rgba(255,255,255,60); border-radius:4px; min-height:30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
""".replace("%ARROW%", os.path.join(os.path.dirname(os.path.abspath(__file__)), "arrow_down.svg").replace("\\", "/"))
