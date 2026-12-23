"""Full web links are opened exactly as given, capitals kept: heard, typed, in a longer request, set for later, asked for by a
model, and through mcp_server.py. No browser is opened: the place where one would be is watched instead.
Run: python tests/link_check.py"""
import argparse, contextlib, io, os, sys, tempfile, threading, webbrowser
home = tempfile.mkdtemp(prefix="bubbl_link_"); os.environ["APPDATA"] = home; os.environ["BUBBL_DATA"] = home; os.environ["BUBBL_PLATFORM"] = "fake"; os.environ.setdefault("FREEFALL_PORT", "47844")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
opened = []
webbrowser.open = lambda url, *a, **k: (opened.append(url), True)[1]
import freefall, zoomer, brain, brainlink, links, screen, schedule
from platforms import P
for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
brainlink.host_exists = lambda *a, **k: True; freefall.remember_site = lambda url: None; screen.raise_browser = lambda before: None
P.reset(empty=True); P.add_window("Shop - Notepad", klass="Notepad", controls=[{"role": "button", "name": "Save", "rect": (10, 10, 60, 30), "value": ""}])
class Listener:
    stop = threading.Event(); busy = threading.Event()
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if not ok else "")); ok or bad.append(name)
def steerer(heard=True, dry=False):
    return freefall.Steerer(argparse.Namespace(window=None, dry_run=dry, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                               brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), Listener() if heard else None, None)
def ask(words, st):
    opened.clear(); st.forced = None
    with contextlib.redirect_stdout(io.StringIO()) as out: st.run(words)
    return list(opened), out.getvalue()

REPO = "https://github.com/RandoTechNerd/Bubbl"; DOC = "https://docs.google.com/document/d/1AbC-dEf_GhI/edit?usp=sharing&Tab=T.0#Heading=H.2"
SAID = {f"open {REPO}": REPO, f"Open {REPO}.": REPO, f"Can you open {DOC} please?": DOC, f"go to {DOC}": DOC, f"open the link {REPO}": REPO, f"open {REPO} in my browser": REPO, REPO: REPO,
        "open HTTPS://GitHub.com/RandoTechNerd": "https://github.com/RandoTechNerd", "open https://youtu.be/YmMFmDIf3FA": "https://youtu.be/YmMFmDIf3FA",
        "open http://localhost:3000/Admin": "http://localhost:3000/Admin", "visit https://en.wikipedia.org/wiki/Bubble_(Physics)": "https://en.wikipedia.org/wiki/Bubble_(Physics)",
        "open https://example.com/Um/Clothes.me/A,B": "https://example.com/Um/Clothes.me/A,B", "open https://brepcode.com/m/Jet-Engine": "https://brepcode.com/m/Jet-Engine"}
for how, st in (("typed", steerer(False)), ("heard", steerer())):
    wrong = {w: got for w, url in SAID.items() for got in [ask(w, st)[0]] if got != [url]}
    check(f"{how}: {len(SAID)} links open once each, exactly as given", not wrong, wrong)
st = steerer()
SPOKEN = {"open https colon slash slash github dot com slash RandoTechNerd slash Bubbl": REPO, "Open H T T P S colon forward slash forward slash example dot com slash My Page": "https://example.com/MyPage",
          "go to github.com slash RandoTechNerd": "https://github.com/RandoTechNerd", "open GitHub.com/RandoTechNerd/Bubbl": REPO, "go to youtube.com forward slash at RandoTechNerd": "https://youtube.com/@RandoTechNerd"}
wrong = {w: got for w, url in SPOKEN.items() for got in [ask(w, st)[0]] if got != [url]}
check("said out loud, or without the https: the capitals that were heard stay", not wrong, wrong)
heard = freefall.tidy_heard(f"um, open {DOC}. Thank you."); check("tidying what was heard leaves the link alone", DOC in heard, heard)
check("a link in a longer request keeps its capitals too", st.site_for(REPO) == REPO and st.simple(f"open {REPO}")[0])
got, log = ask(f"open {REPO} and scroll down", steerer(dry=True)); check("open a link, then something else: the link is not cut or changed", REPO in log and not got, log[-300:])
job = schedule.wanted(freefall.tidy_heard(f"in 5 minutes, open {DOC}")); check("a link set for later is kept whole", DOC in str(job), job)
got, log = ask(f"open {REPO}", steerer(dry=True)); check("practice mode opens nothing", got == [] and REPO in log, log)
got, log = ask(freefall.UNSURE + f"I put it on {REPO} yesterday", st); check("a link that is only mentioned is not opened", got == [], got)

NOT = ["https://", "https://google.com@evil.example/", "file:///C:/Windows/win.ini", "javascript:alert(1)", "ms-settings:display", "https://a b.com", "https://x.com/\\\\share", "https://x.com:port/", "", None]
check("only whole http and https links", not [u for u in NOT if links.clean(u)], [u for u in NOT if links.clean(u)])
wrong = [u for u in NOT if not st.execute({"do": "link", "url": u}, []).startswith("failed") or opened]
opened.clear(); check("a model can't open anything else with it", not wrong, wrong)

out = brain._handle_call("open_link", {"url": DOC}, [], {}, lambda: [], st.execute)
check("Claude's own tool opens it as given", opened == [DOC] and out[0].startswith("opened") and not out[1], (opened, out))
opened.clear(); st.execute({"do": "open", "name": REPO}, []); check("a link given as an app's name is still a link", opened == [REPO], opened)
check("every kind of AI is told about it", any(t["name"] == "open_link" for t in brain.TOOLS) and all('"do":"link"' in p for p in (brain._LOOP_PROMPT, brain._CLI_PROMPT)) and brain._parse_plan('[{"do":"link","url":"https://a.com/B"}]', []))
try:
    import mcp
except ImportError:
    print("SKIP mcp_server.py: the mcp package is not installed")
else:
    import asyncio, mcp_server
    opened.clear(); asyncio.run(mcp_server.mcp.call_tool("open_link", {"url": DOC})); names = [t.name for t in asyncio.run(mcp_server.mcp.list_tools())]
    check("mcp_server.py has the tool, and it opens the link as given", "open_link" in names and opened == [DOC], (names, opened))
    real, sys.stdout = sys.stdout, mcp_server._LogToStderr(sys.stdout)
    with contextlib.redirect_stderr(io.StringIO()) as err: print("Opening it")
    kept, sys.stdout = sys.stdout.buffer is real.buffer, real
    check("what Bubbl prints stays out of the agent's channel", kept and "Opening it" in err.getvalue())
print("FAILED: " + "; ".join(bad) if bad else "ALL PASS"); sys.stdout.flush(); os._exit(1 if bad else 0)
