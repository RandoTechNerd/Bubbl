"""Browser tabs by voice in basic mode, on a stand-in Chrome window whose tab strip reads the way real Chrome's does
(a "tab" per tab with its title, a "Close" button inside each; checked against a throwaway-profile Chrome, 2026-12-20).
Through the real router; clicks are recorded, not made.
"""
import io, json, os, sys, tempfile, time, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
A = tempfile.mkdtemp(prefix="bubbl_tabs_"); os.makedirs(os.path.join(A, "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=A, FREEFALL_PORT=os.environ.get("TABS_PORT", "47961"), BUBBL_TEST_SYSTEM_OFF="1")
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False}, open(os.path.join(A, "Bubbl", "settings.json"), "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
src = open(os.path.join(HERE, "route_check.py"), encoding="utf-8").read()
exec(compile(src[:src.index("real = (screen.foreground_window")], "route_check_head", "exec"))
st.args.no_llm = False
TITLES0 = ["Lofi beats to study to - YouTube", "Inbox (3) - Gmail", "Plan - Google Docs", "Notes - Google Docs", "Compose Mail - Gmail", "Rando Tech Nerd - YouTube"]
titles = list(TITLES0); sel = [2]; fg = [5150]; BROWSER = 5150


def elements():
    els = [{"id": 1, "role": "button", "name": "Close", "rect": (1353, 17, 1422, 76)}]       # the window's own Close
    for i, t in enumerate(titles):
        els.append({"id": 100 + i, "role": "tab", "name": t, "rect": (68 + i * 220, 15, 280 + i * 220, 77)})
        els.append({"id": 200 + i, "role": "button", "name": "Close", "rect": (236 + i * 220, 24, 276 + i * 220, 66)})
    return els


screen.read = lambda *a, **k: elements(); screen._read = lambda *a, **k: elements()
screen.foreground_window = lambda *a, **k: fg[0]
screen.window_title = lambda h=None, *a, **k: (titles[sel[0]] + " - Google Chrome") if h == BROWSER else "Notes.txt - Notepad"
clicked = []


def execute(action, els):
    if action.get("do") != "click": return "ok"
    i = action["id"]; clicked.append(i)
    if 200 <= i < 300:                                          # a tab's own Close: that tab goes
        k = i - 200; titles.pop(k)
        if sel[0] >= len(titles): sel[0] = len(titles) - 1
        elif k < sel[0]: sel[0] -= 1
    elif 100 <= i < 200:
        sel[0] = i - 100
    return "clicked"


st.execute = execute
answers = []
st.confirm = lambda what: (answers.append(what), answers_next.pop(0) if answers_next else False)[1]
answers_next = []
fails = []


def ask(text, yes=None):
    st.args.dry_run = yes is None              # a yes/no question is skipped in practice mode: ask it for real (clicks are still only recorded)
    if yes is not None: answers_next[:] = [yes]
    st.target_at_heard = (fg[0], screen.window_title(fg[0]), time.monotonic())
    buf = io.StringIO(); n = len(clicked)
    with contextlib.redirect_stdout(buf):
        st.run(text)
    return buf.getvalue(), clicked[n:]


def reset():
    titles[:] = TITLES0; sel[0] = 2; fg[0] = BROWSER; answers.clear()


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


st._run = lambda command, heard=None: st.handle(command)
reset(); out, c = ask("close the YouTube tab")
check("\"close the YouTube tab\": two YouTube tabs, so it asks which", "Which one, 1 or 2?" in out and c == [], out.strip()[-80:])
out, c = ask("two")
check("then \"two\": the second YouTube tab's own close button", c == [205], f"{c}")
reset(); out, c = ask("close Gmail")
check("\"close Gmail\" with one Inbox and a draft: asks which (both are Gmail)", "Which one" in out, out.strip()[-60:])
reset(); out, c = ask("close the Lofi beats tab")
check("close by a word in the title: \"Lofi beats\"", c == [200], f"{c}")
reset(); out, c = ask("close the Docs tab")
check("two Docs tabs: numbered and asked, never a silent pick", "Which one, 1 or 2?" in out and c == [])
out, c = ask("one")
check("\"one\": the first Docs tab", c == [202], f"{c}")
reset(); out, c = ask("close tab 2")
check("\"close tab 2\": the second tab", c == [201], f"{c}")
reset(); out, c = ask("close the last tab")
check("\"close the last tab\"", c == [205], f"{c}")
reset(); out, c = ask("close the first tab")
check("\"close the first tab\"", c == [200], f"{c}")
reset(); out, c = ask("close the Compose Mail tab", yes=False)
st.args.dry_run = True
check("a tab with unsaved work (a Gmail draft) asks first; \"no\" leaves it", any("which may lose" in a for a in answers) and c == [], f"{answers} {c}")
reset(); out, c = ask("switch to the Gmail tab")
check("\"switch to the Gmail tab\": asks which of the two Gmail tabs", "Which one" in out)
reset(); out, c = ask("go to the Inbox tab")
check("\"go to the Inbox tab\": clicks that tab", c == [101], f"{c}")
reset(); out, c = ask("go to tab 4")
check("\"go to tab 4\": the browser's own key, Ctrl+4", "ctrl+4" in out and c == [], out.strip()[-60:])
reset(); out, c = ask("go to Wikipedia")
check("\"go to Wikipedia\" with no such tab: not a tab request (left to the usual rules)", "tab" not in out.split("\n> ")[-1][:80].lower() or "(switch to tab" not in out, out.strip()[:80])
reset(); out, c = ask("close the other tabs", yes=False)
check("\"close the other tabs\": asks first, naming how many; no leaves them", any(a.startswith("Close 5 other tabs") for a in answers) and c == [], f"{answers}")
reset(); out, c = ask("close the other tabs", yes=True)
check("and yes closes the 5 others, keeping the current one", len(c) == 5 and titles == ["Plan - Google Docs"], f"{titles}")
reset(); out, c = ask("close tabs to the right", yes=True)
check("\"close tabs to the right\": asks, then closes the 3 to the right", any(a.startswith("Close 3 tabs to the right") for a in answers) and len(c) == 3 and len(titles) == 3, f"{answers} {titles}")
reset(); out, c = ask("which tabs do I have")
check("\"which tabs do I have\": all six, numbered", "6 tabs: 1 Lofi beats" in out and "6 Rando Tech Nerd" in out, out.strip()[-120:])
reset(); st.target_at_heard = None
fg[0] = BROWSER; old_ask = ask
def ask_then_switch(text):
    st.target_at_heard = (BROWSER, "", time.monotonic()); fg[0] = 777
    buf = io.StringIO(); n = len(clicked)
    with contextlib.redirect_stdout(buf):
        st.tab_intent(text, text, BROWSER, screen.window_title(BROWSER))
    return buf.getvalue(), clicked[n:]
out, c = ask_then_switch("close tab 2")
check("another window came to the front: nothing closed, and it says so", c == [] and "window changed" in out, out.strip()[-80:])
reset(); st.target_at_heard = (BROWSER, "", time.monotonic() - 20)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    st.tab_intent("close tab 2", "close tab 2", BROWSER, screen.window_title(BROWSER))
check("a request 20 s old: nothing closed", "too long" in buf.getvalue())
reset(); out, c = ask("close notepad")
check("\"close notepad\" with the browser in front is not a tab request", "(close tab" not in out)
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)
