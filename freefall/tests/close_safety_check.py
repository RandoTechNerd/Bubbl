"""Closing windows safely (2026-12-20: "close this window" waited 30 s in an import, the windows in front changed, it
pressed Alt+F4 there, and one "yes" then closed two more windows in later requests).

  - a yes covers this request's own next step on the same window only: not a later request, not another window
  - every request starts with no yes
  - a closing key (Alt+F4, Ctrl+W) goes only to the window in front when it was said, never when another is in front now,
    never to the desktop or taskbar, never when the request is old; the window it would close is named in the log
  - every module a request can reach is loaded at startup (no request imports from disk)
Practice mode, stand-in windows; nothing is pressed.
"""
import io, json, os, sys, tempfile, time, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
A = tempfile.mkdtemp(prefix="bubbl_close_"); os.makedirs(os.path.join(A, "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=A, FREEFALL_PORT=os.environ.get("CLOSE_PORT", "47959"), BUBBL_TEST_SYSTEM_OFF="1")
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False}, open(os.path.join(A, "Bubbl", "settings.json"), "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
src = open(os.path.join(HERE, "route_check.py"), encoding="utf-8").read()
exec(compile(src[:src.index("real = (screen.foreground_window")], "route_check_head", "exec"))
import hands
fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


WIN = {101: ("Notes.txt - Notepad", "Notepad"), 202: ("Claude", "Chrome_WidgetWin_1"), 303: ("", "Progman")}
fg = [101]
screen.foreground_window = lambda *a, **k: fg[0]
screen.window_title = lambda h=None, *a, **k: WIN.get(h, ("", ""))[0]
screen._class = lambda h: WIN.get(h, ("", ""))[1]
pressed = []
hands.press = lambda combo, *a, **k: (pressed.append((combo, fg[0])), True)[1]
st.args.dry_run = False                        # the guard itself is what is tested; hands.press is the stand-in above
asked = []
st.listener = None
import types; st.confirm = types.MethodType(freefall.Steerer.confirm, st)      # the real one, not route_check's stand-in
import builtins
builtins.input = lambda prompt="": (asked.append(prompt), "")[1]       # nobody answers: a question means it asked again

# 1. a yes belongs to one request and one window
st.req_id = 7; st.approval = {"req": 7, "hwnd": 101, "what": "close", "until": time.monotonic() + 25}
with contextlib.redirect_stdout(io.StringIO()):
    same = st.confirm("About to close Notes.txt")
check("a yes covers the same request's next step on the same window", same is True)
st.req_id = 8; n = len(asked)
with contextlib.redirect_stdout(io.StringIO()):
    later = st.confirm("About to close Notes.txt")
check("a later request asks again (the old yes does not carry over)", later is False and len(asked) == n + 1)
st.req_id = 7; fg[0] = 202; n = len(asked)
with contextlib.redirect_stdout(io.StringIO()):
    other = st.confirm("About to close Claude")
check("the same request on another window asks again", other is False and len(asked) == n + 1)
fg[0] = 101; st.approval = {"req": 7, "hwnd": 101, "what": "x", "until": time.monotonic() + 25}
st._run = lambda command, heard=None: None
st.run("close window");
check("every request starts with no yes", st.approval is None and st.req_id == 8)

# 2. a closing key goes only to the window that was in front when it was said
def press_close(target, now_front, age=0.5, forced=None):
    st.target_at_heard = (target, WIN[target][0], time.monotonic() - age); fg[0] = now_front; st.forced = forced
    n = len(pressed); buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        st.say = lambda text, mood="heard": print("SAY", text)
        out = st.execute({"do": "key", "combo": "alt+f4"}, [])
    return out, pressed[n:], buf.getvalue()
out, p, log = press_close(101, 101)
check("same window still in front: Alt+F4 goes to it, and the log names it", p == [("alt+f4", 101)] and "Notes.txt - Notepad" in log, f"{out} {p}")
out, p, log = press_close(202, 101)
check("another window is in front now: nothing is pressed, and it says so", p == [] and "window changed" in log, f"{out} {log.strip()[-90:]}")
out, p, log = press_close(101, 303)
check("the desktop is in front: never Alt+F4 (that is Shut down Windows)", p == [] and "no app window" in log, f"{out}")
out, p, log = press_close(101, 101, age=30.0)
check("a request 30 s old: nothing closed, it says so", p == [] and "too long" in log, f"{out}")
out, p, log = press_close(202, 101, forced=101)
check("a window this request brought forward itself can be closed", p == [("alt+f4", 101)], f"{out} {p}")
st.target_at_heard = (101, "", time.monotonic()); fg[0] = 202; n = len(pressed)
with contextlib.redirect_stdout(io.StringIO()):
    st.execute({"do": "key", "combo": "ctrl+c"}, [])
check("ordinary keys (not closing) are not held back", pressed[n:] == [("ctrl+c", 202)])

# 3. nothing left to import when a request comes
took, failed = freefall.warm_imports()
missing = [m for m in freefall.WARM_MODULES if m not in sys.modules and m not in failed]
# picmatch_blender is run by Blender itself (it needs bpy), never loaded by Bubbl
own = [f[:-3] for f in os.listdir(ROOT) if f.endswith(".py") and f[:-3] not in ("app", "mcp_server", "freefall", "picmatch_blender")] + \
      ["steer." + f[:-3] for f in os.listdir(os.path.join(ROOT, "steer")) if f.endswith(".py") and f != "__init__.py"]
check("every Bubbl module a request can reach is in the startup warm-up", not [m for m in own if m not in freefall.WARM_MODULES], str([m for m in own if m not in freefall.WARM_MODULES]))
check("and they all load", not missing, f"{took:.1f} s; skipped (not installed here): {failed}")
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)
