"""Chat messages: when the person said who and what, it goes with no question; when Bubbl or an AI using it worked one out, each
person and message is read back and nothing goes before a yes. On stand-in chat windows: nothing is typed, clicked or sent for real.

Run: python tests/sending_check.py            exit code 1 if anything failed
"""
import argparse, builtins, contextlib, io, json, os, sys, tempfile
home = tempfile.mkdtemp(prefix="bubbl_send_"); os.environ.update(APPDATA=home, BUBBL_DATA=home, BUBBL_PLATFORM="fake"); os.environ.setdefault("FREEFALL_PORT", "47848")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, brain, hands, screen, sending, source, time, zoomer                    # noqa: E402
from platforms import P                                                              # noqa: E402
bad = []; total = [0]


def check(name, ok, extra=""):
    total[0] += 1; ok or bad.append(name)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{str(extra)[:300]}]" if not ok and extra != "" else ""))


# ---- a stand-in desktop: chat windows with a box and a Send button, hands that write in them
for n in dir(zoomer):
    if not n.startswith("_") and callable(getattr(zoomer, n)): setattr(zoomer, n, lambda *a, **k: {"ok": True})
source.behind = lambda hwnd: None; source.where = lambda hwnd: ""
time_sleep = time.sleep; time.sleep = lambda s: None
went, keys, at, focus = [], [], [(0, 0)], [None]
BOX, SEND, ROW, FIND = (300, 540, 700, 580), (720, 540, 780, 580), (10, 100, 250, 140), (10, 40, 250, 70)


def window(title, box="Type a message", app="", rows=(), text="", role="edit", more=()):
    c = [{"role": "edit", "name": "Search", "rect": FIND, "value": ""}] + [{"role": "listitem", "name": r, "rect": (10, 100 + 40 * i, 250, 136 + 40 * i), "value": ""} for i, r in enumerate(rows)]
    c += [{"role": role, "name": box, "rect": BOX, "value": text}, {"role": "button", "name": "Send", "rect": SEND, "value": ""}] + [{"role": "button", "name": m, "rect": (10, 300, 60, 330), "value": ""} for m in more]
    h = P.add_window(title, (0, 0, 800, 600), klass="Chat", controls=c); P.windows[h]["app"] = app; P.focus(h); focus[0] = None
    return h


def ctl(h, name): return next(c for c in P.windows[h]["controls"] if c["name"] == name)
def front(): return P.foreground_window()
def under():
    x, y = at[0]
    return next((c for c in P.windows[front()]["controls"] if c["rect"][0] <= x <= c["rect"][2] and c["rect"][1] <= y <= c["rect"][3]), None)
def box_of(h): return next(c for c in P.windows[h]["controls"] if c["rect"] == BOX)
def out(h):
    b = box_of(h)
    if b["value"]: went.append((P.windows[h]["title"], b["value"])); b["value"] = ""
def click(*a):
    c = under()
    if c and c["name"] == "Send": out(front())
    elif c: focus[0] = c
def typed(t, *a): (focus[0] or box_of(front()))["value"] += t
def press(combo, *a, **k):
    keys.append(combo)
    if "enter" in combo and (focus[0] is None or focus[0]["rect"] == BOX): out(front())
    return True
hands.glide_to = lambda x, y, *a: at.__setitem__(0, (x, y)); hands.cursor = lambda: at[0]
hands.click, hands.type_text, hands.press = click, typed, press
P.focused_text = lambda limit=3000: (focus[0] or box_of(front()))["value"]

args = argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None, model_given=True, brain_url=None, brain_model=None, brain_key_env=None, record=False)
st = freefall.Steerer(args); asked, told, answer = [], [], [""]
builtins.input = lambda p="": (asked.append(p.strip()), answer[0])[1]
say = st.say; st.say = lambda text, mood="heard": told.append(text)


def ask(request, yes=False):
    """A new request, as run() starts one."""
    st.req_id = getattr(st, "req_id", 0) + 1; st.approval = None; st.approved_until = 0.0; st.as_heard = request; st._acts = []; st.last_click = -99; st.msg_request = ""
    st.said_send = "send" in request.lower(); st.timed_out = False
    went.clear(); asked.clear(); told.clear(); keys.clear(); answer[0] = "y" if yes else "n"


def do(**a):
    with contextlib.redirect_stdout(io.StringIO()):
        return st.execute(a, screen.read(front()))
def el(name): return next(e["id"] for e in screen.read(front()) if e["name"] == name)
def write(text, box="Type a message"): do(do="click", id=el(box), risky=False); do(do="type", text=text)
def enter(): return do(do="key", combo="enter", risky=False)
def send(): return do(do="click", id=el("Send"), risky=True)


# ---- they said who and what
for how in (enter, send):
    for title, q, text in (("Miriam Chen - WhatsApp", "message Miriam saying on my way", "On my way"), ("Miriam Chen - WhatsApp", "send Miriam a message saying on my way", "on my way!"),
                           ("Miriam (DM) - Acme - Slack", "tell Miriam I'm running late", "I'm running late."), ("Chat | Miriam Chen | Microsoft Teams", "send on my way to Miriam on Teams", "On my way"),
                           ("WhatsApp - Google Chrome", "text Miriam that dinner is at seven", "Dinner is at 7"), ("Miriam Chen", "text Miriam Chen saying see you at 3", "See you at 3")):
        window(title, app="Messages" if title == "Miriam Chen" else ""); ask(q); write(text); r = how()
        check(f"{how.__name__}: {q!r} in {title!r} goes at once", len(went) == 1 and not asked and r in ("pressed", "clicked"), (r, went, asked))
        check("   and Bubbl says it is sending it, to whom", len(told) == 1 and "Sending it to Miriam" in told[0], told)
window("general (Channel) - Acme - Slack"); ask("tell the general channel that the build is done"); write("The build is done"); enter(); check("a channel they named", went and not asked, asked)
window("Family chat - WhatsApp"); ask("message the family chat saying dinner's ready"); write("Dinner's ready"); enter(); check("a group chat they named", went and not asked, asked)
window("Sam - WhatsApp"); ask("type hello there and hit send"); write("hello there"); enter(); check("their words, in the chat they have open", went and not asked, asked)
window("Sam - WhatsApp", text="Lunch at one?"); ask("send it"); enter(); check("send it: what is already in the box, theirs to send", went == [("Sam - WhatsApp", "Lunch at one?")] and not asked, asked)
window("Sam - WhatsApp", text="https://a.example/x"); ask("paste this into the chat with Sam and send it"); enter(); check("something they pointed at", went and not asked, asked)
for q, a, b in (("tell Miriam I'm late and tell Sam I'm on the bus", "I'm late", "I'm on the bus"), ("message Miriam and Sam saying on my way", "On my way", "On my way")):
    window("Sam - WhatsApp"); s = front(); window("Miriam - WhatsApp"); ask(q); write(a); enter(); P.focus(s); focus[0] = None; write(b); enter()
    check(f"{q!r}: both go, unasked", len(went) == 2 and not asked, (went, asked))

# ---- Bubbl worked something out
for how in (enter, send):
    for title, q, text, why in (("Miriam - WhatsApp", "message everybody the status on this task", "The build is done, tests tomorrow.", "who and what"), ("Miriam - WhatsApp", "send everybody the status on this task", "The build is done.", "who and what, though they said send"),
                                ("Miriam - WhatsApp", "message everybody saying the build is done", "The build is done", "who"), ("Miriam - WhatsApp", "send Miriam the status", "The build is done", "what"), ("Miriam - WhatsApp", "send everybody a message with the status", "The build is done", "who and what, in other words"),
                                ("Miriam - WhatsApp", "tell Miriam I'm not coming", "I'm coming", "a word left out"), ("Miriam - WhatsApp", "tell Miriam I'm coming", "I'm not coming", "a word put in"),
                                ("Miriam - WhatsApp", "tell Miriam I'm running late but don't wait for me", "I'm running late", "half of it left off"), ("Sam - WhatsApp", "message Miriam saying on my way", "On my way", "the wrong person's chat"),
                                ("Miriam, Dana - WhatsApp", "message Miriam saying on my way", "On my way", "a group with somebody else in it"), ("Sam - WhatsApp", "tell Miriam I'm late and tell Sam I'm on the bus", "I'm late", "Miriam's message in Sam's chat")):
        h = window(title); ask(q); write(text); r = how()
        check(f"{how.__name__}: {q!r} asks first ({why})", not went and r == "cancelled: not confirmed" and len(asked) == 1 and text in asked[0] and title.split(" - ")[0] in asked[0], (r, went, asked))
        ask(q, yes=True); box_of(h)["value"] = ""; write(text); how(); check("   and goes after a yes", len(went) == 1 and len(asked) == 1, (went, asked))
window("Sam - WhatsApp", text="Don't tell Miriam but "); ask("message Sam saying on my way"); write("on my way"); enter(); check("words that were in the box already are read back too", not went and "Don't tell Miriam" in asked[0], asked)
window("Miriam - WhatsApp", rows=("Sam Lee", "Dana")); ask("reply saying on my way"); do(do="click", id=el("Sam Lee"), risky=False); write("on my way"); enter(); check("a chat that was picked for them", not went and asked, (went, asked))
h = window("Miriam - WhatsApp"); ask("message everybody the status", yes=True); write("Done today"); enter(); write("Another thing"); answer[0] = "n"; enter()
check("one yes is for one message, not the next", len(went) == 1 and len(asked) == 2, (went, asked))

# ---- several at once: one list, one yes
P.windows.clear(); P.order.clear(); a = window("Miriam - WhatsApp"); b = window("Sam - WhatsApp"); LIST = [{"to": "Miriam", "text": "The build is done."}, {"to": "Sam", "text": "Your part is next."}]
ask("message everybody the status on this task", yes=True); r = do(do="messages", messages=LIST)
check("the list is read back whole, once", r.startswith("confirmed") and len(asked) == 1 and all(x in told[0] for x in ("To Miriam", "The build is done.", "To Sam", "Your part is next.")) and "all 2" in asked[0], (r, asked, told))
for h, i in ((a, 0), (b, 1)): P.focus(h); focus[0] = None; write(LIST[i]["text"]); enter()
check("then all of them go on that one yes", len(went) == 2 and len(asked) == 1, (went, asked))
write(LIST[1]["text"]); answer[0] = "n"; enter(); check("each one once: the same again is asked about", len(went) == 2 and len(asked) == 2, (went, asked))
ask("message everybody the status on this task", yes=True); do(do="messages", messages=LIST); answer[0] = "n"; box_of(b)["value"] = ""; write("Your part is late."); enter(); check("other words than were read out are asked about", not went and len(asked) == 2, (went, asked))
ask("message everybody the status on this task", yes=True); do(do="messages", messages=LIST); answer[0] = "n"; box_of(b)["value"] = ""; write(LIST[0]["text"]); enter(); check("so is the right message in the wrong chat", not went and len(asked) == 2, (went, asked))
ask("message everybody the status on this task"); r = do(do="messages", messages=LIST); check("a no sends none", r.startswith("cancelled") and not sending._notes(st)["list"], r)
box_of(b)["value"] = ""; ask("tell Miriam I'm late and tell Sam I'm on the bus"); r = do(do="messages", messages=[{"to": "Miriam", "text": "I'm late"}, {"to": "Sam", "text": "I'm on the bus"}]); check("a list that is all theirs is not asked about", r.startswith("go ahead") and not asked, (r, asked))
check("an empty or broken list is refused", do(do="messages", messages=[]).startswith("failed") and do(do="messages", messages=[{"to": "Sam"}]).startswith("failed") and do(do="messages", messages=LIST * 6).startswith("failed"))
ask("message everybody the status on this task", yes=True); do(do="messages", messages=LIST); ask("message Sam the news"); box_of(b)["value"] = ""; write(LIST[1]["text"]); enter(); check("a yes doesn't carry to the next request", not went and asked, (went, asked))

# ---- left as they were
window("Miriam - WhatsApp"); ask("find Miriam in WhatsApp"); do(do="click", id=el("Search"), risky=False); do(do="type", text="Miriam"); r = enter(); check("Enter in a search box is only a key", r == "pressed" and not asked, (r, asked))
window("Miriam - WhatsApp"); ask("press enter"); r = enter(); check("Enter with nothing written is only a key", r == "pressed" and not asked)
window("Claude"); ask("ask Claude to explain this error"); write("Please explain this error in plain words."); r = enter(); check("typing to an AI assistant asks nothing, as before", r == "pressed" and not asked, asked)
window("Untitled - Notepad", box="Text editor", role="document"); ask("write a haiku"); do(do="type", text="Snow on the cedar"); r = enter(); check("Enter in a document is only a key", r == "pressed" and not asked, asked)
window("New message - Gmail - Google Chrome", box="Message Body"); ask("send Miriam an email saying on my way"); write("On my way", "Message Body"); r = send(); check("email still always asks, in its own words", not went and asked and asked[0].startswith("About to click Send"), (asked, r))
window("Reddit - Google Chrome", box="Comment"); st_like = ask("post this comment and hit submit"); check("a form or a post keeps its own rule", sending.check(st) is None)
st._later = True; window("Miriam - WhatsApp"); ask("message Miriam saying on my way"); write("On my way"); enter(); st._later = False; check("a job set for later still asks at the time", not went and asked, (went, asked))
st.args.dry_run = True; ask("message everybody the status"); r = enter(); st.args.dry_run = False; check("practice mode presses nothing and asks nothing", r == "pressed" and not asked and not keys, (r, asked, keys))

# ---- by voice: the question is said, and the answer is heard
class Ears:
    def __getattr__(s, k): raise AttributeError(k)
heard = []; window("Miriam - WhatsApp"); ask("message everybody the status"); write("Done today")
class Q:
    def __init__(s): pass
    def get(s, timeout=0): return heard.pop(0)
import queue; real, queue.Queue = queue.Queue, Q; st.listener = Ears(); told.clear()
heard[:] = ["no"]; st.confirm("About to click Send"); no = list(told); heard[:] = ["yes"]
with contextlib.redirect_stdout(io.StringIO()): ok = st.confirm("About to click Send")
st.listener = None; queue.Queue = real
check("said aloud: who, the words, and say yes to confirm", ok is True and "Miriam" in no[0] and "Done today" in no[0] and no[0].endswith("Say yes to confirm."), no)

# ---- every kind of model is told
check("Bubbl's AI has the tool and the rule", any(t["name"] == "confirm_messages" for t in brain.TOOLS) and '"do":"messages"' in brain._LOOP_PROMPT and "confirm_messages" in brain.SYSTEM)
check("a tool call becomes the step", brain._tool_to_action("confirm_messages", {"messages": LIST}) == {"do": "messages", "messages": LIST})

# ---- Claude (or any agent) using Bubbl as its hands
try:
    import mcp                                                                       # noqa: F401
    import mcp_server as M
except ImportError:
    print("SKIP mcp_server.py: the mcp package is not installed")
else:
    M._steer.say = lambda text, mood="heard": told.append(text)
    def fresh(title, **k):
        M._steer._msg = None; M._steer.__dict__.pop("_msg"); M._steer.msg_request = "-"; M._waiting = []; M._steer._acts = []; M._steer.last_click = -99; went.clear(); asked.clear(); told.clear()
        h = window(title, **k); M._last = screen.read(front()); return h
    def quiet(fn, *a, **k):
        with contextlib.redirect_stdout(io.StringIO()): return fn(*a, **k)
    M._steer.__dict__.setdefault("_msg", {"req": None}); fresh("Miriam - WhatsApp")
    check("Claude can type through Bubbl", quiet(M.type_text, "On my way") == "typed" and box_of(front())["value"] == "On my way")
    r = quiet(M.press_keys, "enter"); check("Enter is refused until the message is cleared, and Claude is told what to do", not went and "ready_to_send" in r, r)
    r = quiet(M.click, el("Send")); check("so is the Send button", not went and "ready_to_send" in r, (r, went)); check("nobody at the terminal is asked", not asked, asked)
    r = quiet(M.ready_to_send, "Message Miriam saying on my way", [{"to": "Miriam", "text": "On my way"}]); check("who and what were theirs: go ahead", r.startswith("go ahead"), r)
    check("and it goes", quiet(M.press_keys, "enter") == "pressed" and len(went) == 1, went)
    fresh("Miriam - WhatsApp"); one = [{"to": "Miriam", "text": "The build is done."}, {"to": "Sam", "text": "Your part is next."}]; q = "message everybody the status on this task"
    r = quiet(M.ready_to_send, q, one); check("worked out: Claude gets the list to read out", r.startswith("not yet") and "To Miriam" in r and "Your part is next." in r, r)
    quiet(M.type_text, one[0]["text"]); quiet(M.press_keys, "enter"); check("and can't send meanwhile", not went, went)
    check("an answer that isn't a plain yes stops it", quiet(M.ready_to_send, q, one, "yes but change Sam's").startswith("stop"))
    check("an answer to a list that was never read out counts for nothing", quiet(M.ready_to_send, q, one[:1], "yes").startswith("not yet"))
    quiet(M.ready_to_send, q, one); r = quiet(M.ready_to_send, q, one, "Yes, send them"); quiet(M.press_keys, "enter"); check("after the yes it goes", r.startswith("go ahead") and len(went) == 1, (r, went))
    quiet(M.type_text, "Something else"); quiet(M.press_keys, "enter"); check("a message that wasn't on the list doesn't", len(went) == 1, went)
    fresh("Compose - Gmail", box="Message Body"); keys.clear(); r = quiet(M.press_keys, "ctrl+enter"); check("email is never sent from here", r.startswith("refused") and not keys, r)
    fresh("Untitled - Notepad", box="Text editor", role="document"); check("Enter elsewhere is only a key", quiet(M.press_keys, "enter") == "pressed")
    fresh("Untitled - Notepad", box="Text editor", role="document", more=("Delete",))
    check("other risky buttons are still refused", quiet(M.click, el("Delete")) == "cancelled: not confirmed" and not asked)
time.sleep = time_sleep
print(f"{total[0] - len(bad)} of {total[0]} passed"); print("FAILED: " + "; ".join(bad) if bad else "ALL PASS"); sys.stdout.flush(); os._exit(1 if bad else 0)
