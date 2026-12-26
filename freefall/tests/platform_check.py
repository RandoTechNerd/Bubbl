"""The platform layer (platforms/): every platform answers the whole of base.py, and Bubbl's hands and eyes (hands.py,
screen.py) do the same things through it as they always did. Runs on the pretend computer (platforms/fake.py), so it is
safe anywhere; on Windows it also checks that the real Windows platform has every method.

Run: python tests/platform_check.py            exit code 1 if anything failed
"""
import inspect, os, sys
os.environ["BUBBL_PLATFORM"] = "fake"
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)

from platforms import P, base                     # noqa: E402
from platforms.fake import FakePlatform           # noqa: E402
from platforms.mac import MacPlatform             # noqa: E402
import hands, screen                              # noqa: E402

fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra and not ok else ""))
    ok or fails.append(name)


# ------------------------------------------------------------------ the interface
wanted = {n for n, f in inspect.getmembers(base.Platform, inspect.isfunction) if not n.startswith("_")}
missing = lambda cls: sorted(n for n in wanted if getattr(cls, n) is getattr(base.Platform, n) and "_todo(" in inspect.getsource(getattr(base.Platform, n)))
WINDOWS_ONLY = {"ui_client"}          # the raw UI Automation client, for code that has not moved behind base.py yet
check("fake: every method of base.Platform is filled in", not set(missing(FakePlatform)) - WINDOWS_ONLY, ", ".join(missing(FakePlatform)))
check("the platform in use is the fake one", isinstance(P, FakePlatform) and P.name == "fake")
if sys.platform == "win32":
    from platforms.win import WinPlatform
    ELSEWHERE = {"trash", "empty_trash", "power"}      # Windows does these where they are asked for, as it always did (everyday.py, steer/windows.py): only a Mac asks its platform
    check("win: every method of base.Platform is filled in", not set(missing(WinPlatform)) - ELSEWHERE, ", ".join(missing(WinPlatform)))
mac = MacPlatform()
try:
    mac.open_settings("a page it has no way to open"); said = ""      # a piece the Mac cannot do says which one it is
except NotImplementedError as e:
    said = str(e)
check("mac: a piece not ported yet says which one it is", "open_settings" in said and "mac" in said, said)
check("mac: the class loads anywhere (pyobjc only once something is asked of the Mac)", "Quartz" not in sys.modules or sys.platform == "darwin")
check("mac: Bubbl's things live in Application Support (unless APPDATA says otherwise)",
      mac.default_data_root().endswith(os.path.join("Library", "Application Support")) and mac.home_folder("videos").endswith("Movies"))

# ------------------------------------------------------------------ hands: what reaches the keyboard and mouse
P.reset()
hands.press("ctrl+s")
check("keys: Ctrl+S goes as one chord, down then up in reverse",
      P.sent == [("key", 0x11, 0, 0), ("key", ord("S"), 0, 0), ("key", ord("S"), 0, 2), ("key", 0x11, 0, 2)], str(P.sent))
P.reset(); hands.press("ctrl+shift+down")
check("keys: arrows are sent as extended keys (so Shift+arrow selects)", ("key", 0x28, 0, 1) in P.sent and ("key", 0x28, 0, 3) in P.sent, str(P.sent))
P.reset(); hands.click(); hands.right_click(); hands.scroll(-2)
check("mouse: click, right-click and a scroll", P.sent == [("mouse", 2, 0), ("mouse", 4, 0), ("mouse", 8, 0), ("mouse", 16, 0), ("mouse", 0x800, -240)], str(P.sent))
P.reset(); hands.type_text("Hi 2")
check("typing: a capital holds Shift around its key, plain letters do not",
      P.sent[:3] == [("key", 0x10, 0, 0), ("key", ord("H"), 0, 0), ("key", ord("H"), 0, 2)] and ("key", ord("I"), 0, 0) in P.sent and ("key", ord("2"), 0, 0) in P.sent, str(P.sent[:6]))
P.reset(); hands.type_text("é")
check("typing: a character with no key goes as a character", P.sent == [("key", 0, 0xE9, 4), ("key", 0, 0xE9, 6)], str(P.sent))
P.reset(); hands.glide_to(300, 200, 0.02)
check("pointer: glide ends exactly where asked, and nothing is clicked on the way", P.cursor == (300, 200) and P.sent == [], f"{P.cursor} {P.sent}")
P.reset(); hands.move_like_a_hand(50, 60)
check("pointer: a hand-like move is a real input event", P.sent == [("move", 50, 60)] and P.cursor == (50, 60), str(P.sent))
acts = hands.ACTS[0]
P.reset(); hands.DRY[0] = True
try:
    hands.press("enter"); hands.click(); hands.glide_to(10, 10); hands.move_like_a_hand(5, 5)
finally:
    hands.DRY[0] = False
check("practice mode: nothing is pressed, clicked or moved", P.sent == [] and P.cursor == (0, 0) and hands.ACTS[0] == acts, f"{P.sent} {P.cursor}")

# ------------------------------------------------------------------ the clipboard: borrowed, and given back
P.reset(); P.clipboard = {hands.CF_TEXT: "theirs"}
hands.paste_text("line one\nline two")
check("paste: text goes in with one Ctrl+V and their clipboard comes back", P.clipboard == {hands.CF_TEXT: "theirs"}
      and [e for e in P.sent if e[3:] == (0,)] == [("key", 0x11, 0, 0), ("key", ord("V"), 0, 0)], f"{P.clipboard} {P.sent}")
P.reset(); hands.set_files(["/a/b.txt", "/a/c.png"])
check("files on the clipboard, as a list of paths", P.clipboard == {hands.CF_HDROP: ["/a/b.txt", "/a/c.png"]}, str(P.clipboard))
P.reset(); hands.set_clip_text("x"); check("text on the clipboard", hands._clip_text() == "x")

# ------------------------------------------------------------------ screen: which window is meant
P.reset()
term = P.terminal
pad = P.add_window("notes.txt - Notepad", (100, 100, 900, 700), klass="Notepad", pid=10, front=False,
                   controls=[{"role": "button", "name": "Save", "rect": (110, 110, 160, 130)},
                             {"role": "edit", "name": "", "rect": (110, 140, 880, 680), "value": "hello"},
                             {"role": "text", "name": "Some words on the page", "rect": (110, 690, 400, 699)}])
chrome = P.add_window("GitHub - Google Chrome", (0, 0, 1900, 1000), klass="Chrome_WidgetWin_1", pid=20, front=False)
check("in front: the terminal the request was typed in is passed over for the app behind it", screen.foreground_window(behind=True) == pad)
check("in front: spoken (no terminal skipping), the terminal itself", screen.foreground_window() == term)
check("by name: 'notepad' and 'chrome' find their windows", screen.match_window("notepad") == pad and screen.match_window("chrome") == chrome)
check("by name: a misheard 'crome' still finds Chrome", screen.match_window("crome") == chrome)
check("browser: Chrome is the browser nearest the front", screen.browser_window() == chrome and screen.is_browser(chrome) and not screen.is_browser(pad))
els = screen.read(pad)
check("reading: named controls and text boxes, numbered, plain page text left out", [(e["id"], e["role"], e["name"]) for e in els] == [(0, "button", "Save"), (1, "edit", "")], str(els))
check("reading: rich reading adds the words on the page", any(e["role"] == "text" for e in screen.read(pad, rich=True)))
dlg = P.add_window("Save changes?", (300, 300, 600, 450), pid=10, owner=pad, dialog=True)
check("pop-ups: a dialog the app put up over its window", screen.popups(pad) == [(dlg, "Save changes?")], str(screen.popups(pad)))
P.close_window(dlg)
P.screens = {1: (0, 0, 1920, 1040), 2: (1920, 0, 3840, 1040)}; P.cursor = (2500, 500)
check("bring here: a window on the other screen comes to the one with the mouse", screen.bring_here(pad, force=True) and P.monitor_of(pad) == 2, str(P.window_rect(pad)))
P.windows[pad]["rect"] = (1800, 900, 2400, 1300)
check("into view: a window hanging off its screen slides back on", screen.into_view(pad) and not screen.off_screen(P.window_rect(pad)), str(P.window_rect(pad)))
screen.window_action(chrome, "close")
check("close: asked to close, and remembered for 'open that back up'", chrome not in P.windows and screen.RECENTLY_CLOSED[-1][1:] == ("GitHub - Google Chrome", True))
check("activate: brings a window to the front", screen.activate(pad) and P.foreground_window() == pad)

# ------------------------------------------------------------------ secrets
check("secrets: what is protected reads back, anything else reads as nothing", P.unprotect_secret(P.protect_secret("sk-123")) == "sk-123" and P.unprotect_secret("zz") == "")

print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
