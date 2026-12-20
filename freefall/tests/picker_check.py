"""Click by name in basic mode, on a stand-in for Chrome's "Who's using Chrome?" profile picker (2026-12-19): tiles A,
Crux (Crux Science), Cyto (Cyto Fish), two called RandoTechNerd, Add, Guest mode. Practice mode through the real router;
nothing is clicked on the screen.

  "click Rando Tech Nerd" asks which (1 or 2), then "two" clicks the second; "click A" is A, not Add; "click the second
  RandoTechNerd"; "click Crux Science"; "click Guest mode"; a name not there says what it does see, never "needs AI".
"""
import io, json, os, sys, tempfile, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
A = tempfile.mkdtemp(prefix="bubbl_picker_"); os.makedirs(os.path.join(A, "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=A, FREEFALL_PORT=os.environ.get("PICKER_PORT", "47957"), BUBBL_TEST_SYSTEM_OFF="1")
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False}, open(os.path.join(A, "Bubbl", "settings.json"), "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
src = open(os.path.join(HERE, "route_check.py"), encoding="utf-8").read()
exec(compile(src[:src.index("real = (screen.foreground_window")], "route_check_head", "exec"))     # the practice-mode Steerer, as route_check makes it
st.args.no_llm = False                                                                             # basic mode decides, not --no-llm
TILES = ["A", "Crux Crux Science", "Cyto Cyto Fish", "RandoTechNerd", "RandoTechNerd", "Add", "Guest mode", "Show on startup"]
els = [{"id": i, "name": n, "role": "button", "rect": (100 + i * 160, 300, 240 + i * 160, 460)} for i, n in enumerate(TILES)]
els[-1]["role"] = "checkbox"
screen.read = lambda *a, **k: [dict(e) for e in els]
screen.foreground_window = lambda *a, **k: 4242; screen.window_title = lambda *a, **k: "Who's using Chrome?"
clicked = []
st.execute = lambda action, elements: (clicked.append(next(e for e in elements if e["id"] == action.get("id"))["id"]) if action.get("do") == "click" else None, "ok")[1]
fails = []


def ask(text):
    buf = io.StringIO(); n = len(clicked)
    with contextlib.redirect_stdout(buf):
        st.handle(text)
    return buf.getvalue(), clicked[n:]


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


out, c = ask("click Rando Tech Nerd")
check("\"click Rando Tech Nerd\": two tiles have that name, so it asks which (and clicks nothing yet)", "Which one, 1 or 2?" in out and c == [] and "needs AI" not in out, out.strip()[-120:])
out, c = ask("two")
check("then \"two\": the second RandoTechNerd is clicked", c == [4], f"{c} {out.strip()[-80:]}")
out, c = ask("click A")
check("\"click A\": the tile called A, not Add", c == [0], f"{c}")
out, c = ask("click the second RandoTechNerd")
check("\"click the second RandoTechNerd\": the second one, no question", c == [4] and "Which one" not in out, f"{c}")
out, c = ask("click RandoTechNerd 1")
check("\"click RandoTechNerd 1\": the first one", c == [3], f"{c}")
out, c = ask("click randotech nerd")
check("spaces and case do not matter: \"randotech nerd\" still finds the two tiles", "Which one" in out, out.strip()[-80:])
ask("one")
out, c = ask("click Crux Science")
check("\"click Crux Science\": the Crux tile", c == [1], f"{c}")
out, c = ask("click Guest mode")
check("\"click Guest mode\"", c == [6], f"{c}")
out, c = ask("click Mrs Bubbl")
check("a name that isn't there: says what it does see, never \"needs AI\"", "I couldn't find" in out and "RandoTechNerd" in out and "needs AI" not in out and c == [], out.strip()[-160:])
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)
