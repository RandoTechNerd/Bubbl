"""Things to do later, on a stand-in desktop with a sped-up clock: a chat app, an email being written, a video exporter, and
nobody real. Nothing is clicked, typed or sent outside this file, and no file of the person's is read.

  what is understood; the yes up front, read back whole; the time coming; the right chat, a group, a lookalike, two people of
  one name, a draft already in the box, a locked screen, stop, the mouse taken, no answer, missed times, a restart (also in the
  middle of Send), cancel, change, list, exports that finish, fail, stall or can't be told, and no AI.

Run: python tests/schedule_check.py            exit code 1 if anything failed
"""
import argparse, builtins, contextlib, io, json, os, sys, tempfile
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(1, HERE); os.chdir(ROOT)
A = tempfile.mkdtemp(prefix="bubbl_later_"); os.makedirs(os.path.join(A, "Bubbl"))
os.environ.update(APPDATA=A, FREEFALL_PORT="47977", BUBBL_TEST_SYSTEM_OFF="1"); os.environ.pop("ANTHROPIC_API_KEY", None)
SET = os.path.join(A, "Bubbl", "settings.json")
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False}, open(SET, "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, hands, mailfields, screen, timers, zoomer                       # noqa: E402
import schedule as S, schedule_do as D, schedule_words as W                      # noqa: E402
import datetime                                                                  # noqa: E402
fails = []; total = [0]


def check(name, ok, extra=""):
    total[0] += 1; ok or fails.append(name)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{str(extra)[:400]}]" if extra != "" and not ok else ""))


from later_desk import *                                                         # noqa: E402,F403   the stand-in desktop
from later_desk import desk, clock, install, mp4, VID, Chat, Mail, Export, Notes  # noqa: E402
install()
locked = [False]; D.locked = lambda: locked[0]; off = [True]; D.hands_off = lambda quiet=1.5: (clock.sleep(0.1), off[0])[1]
opened = []; S.open_file = opened.append


class Stop:
    on = False
    def is_set(self): return self.on
    def set(self): self.on = True
    def clear(self): self.on = False


def new_st(listener=True):
    st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                             record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
    import types as T
    st.listener = T.SimpleNamespace(stop=Stop(), busy=None, whisper=None) if listener else None
    st.said, st.asks, st.answers = [], [], []
    st.say = lambda text, mood="heard": st.said.append(text)
    def ask(prompt, wait=9.0, **k):
        st.asks.append(prompt); st.said.append(prompt); return st.answers.pop(0) if st.answers else ""
    st.ask = ask; st.window = lambda: st.forced or desk.front()
    return st


def fresh(*wins):
    global st
    clock.now = max(datetime.datetime(2026, 12, 21, 19, 40).timestamp(), 0); desk.reset(); S.JOBS = []; S.ASK["q"] = None; S.LAST.update(id=None, at=0.0); S.STATE.update(boot=clock.now - 9999, broken=False, look=0.0)
    for f in os.listdir(VID): os.remove(os.path.join(VID, f))
    if os.path.exists(S.path()): os.remove(S.path())
    locked[0], off[0] = False, True; opened.clear(); st = new_st()
    for w in wins: desk.add(w)
    return st


log = io.StringIO()


def hear(text, *answers):
    st.answers[:] = answers; n = len(st.said)
    with contextlib.redirect_stdout(log): out = S.handle(st, freefall.tidy_heard(text), text)
    return out, " ".join(st.said[n:])


def later(seconds, idle=True, step=1.0):
    """Let time pass, the clock ticking once a second; work that comes due is run as the worker would. What was said."""
    n = len(st.said); end = clock.now + seconds; q = []
    with contextlib.redirect_stdout(log):
        while clock.now < end:
            clock.sleep(step); S.tick(st, q.append, lambda: idle)
            while q:
                st.listener.stop.clear(); S.run_due(st, q.pop(0)[len(S.MARK):])
    return " ".join(st.said[n:])


def restart():
    """Bubbl closed and started again: only what is on disk is left."""
    global st
    S.JOBS = None; S.ASK["q"] = None; S.LAST.update(id=None, at=0.0); S.STATE.update(boot=clock.now, look=0.0); st = new_st()


MIRIAM = "In 30 minutes, I want you to click the chat with Miriam and respond, I'll be right there, and then click send."
quiet = Notes

# ---------------------------------------------------------------- what is understood
now = clock.now
at = lambda t: (lambda p: p and (p["kind"], p.get("due") and datetime.datetime.fromtimestamp(p["due"]).strftime("%a %H:%M"), W.plan(p["what"])["do"]))(W.parse(freefall.tidy_heard(t), now))
for text, want in ((MIRIAM, ("at", "Mon 20:10", "chat")), ("at 5, open Spotify", ("at", "Tue 05:00", "ask")), ("at 5 pm tomorrow open Spotify", ("at", "Tue 17:00", "ask")), ("tomorrow at 3 message Sam saying hi", ("at", "Tue 15:00", "chat")),
                   ("send this email in 10 minutes", ("at", "Mon 19:50", "here")), ("open Notepad at noon", ("at", "Tue 12:00", "ask")), ("at 5:30 pm message Sam Okafor on Slack saying running late", ("at", "Tue 17:30", "chat")),
                   ("Hey, watch this video while until it exports, and as soon as it does, click it and put it onto the insert it as an email or attach it to this email to Dana Reed and click send.", ("done", None, "mail")),
                   ("when the export finishes, tell me", ("done", None, "say")), ("every day at 5 open Spotify", ("every", None, "ask"))):
    check(f"understood: {text[:70]}", at(text) == want, at(text))
for text in ("tell Miriam I'll be there in 30 minutes", "text Miriam I'll be there at 5", "remind me in 20 minutes to call Dana", "in 20 minutes, remind me to call Dana", "set a timer for 10 minutes", "wake me up at 6:30",
             "what's the weather at 5", "in 10 minutes it will rain", "check claude every 30 minutes and if stuck prompt eta", "when I'm done typing click save", "when the movie is over, let's go to bed", "write an email saying I'll be there at 5", "when is the export done"):
    check(f"left alone: {text}", W.parse(freefall.tidy_heard(text), now) is None, W.parse(text, now))
p = W.plan(W.parse("in 2 minutes tell Miriam I'll be there in 10 minutes", now)["what"])
check("a time inside the message stays in the message", p["text"] == "I'll be there in 10 minutes", p)

# ---------------------------------------------------------------- the chat, from the yes to Send
chat, pad = Chat(["Dana Reed", "Miriam Lopez", "Sam Okafor"]), Notes()
fresh(chat, pad); out, said = hear(MIRIAM, "yes")
check("chat: read back whole, up front: who, which app, the words, when", out and "Miriam Lopez" in st.asks[0] and "WhatsApp" in st.asks[0] and "I'll be right there" in st.asks[0] and "8:10 PM" in st.asks[0] and "In 30 minutes" in st.asks[0], st.asks)
check("chat: nothing is sent or typed while it waits", later(29 * 60) == "" and chat.sent == [] and chat.box == "")
said = later(120)
check("chat: at its time it warns, opens the right chat, types and sends, once", chat.sent == [("Miriam Lopez", "I'll be right there")] and "Say stop" in said and "Sent to Miriam Lopez" in said, (chat.sent, said))
check("chat: it did not ask again", len(st.asks) == 1 and "?" not in said, said)
check("chat: the window they were in comes back", desk.front() == pad.h)
check("chat: one yes, one message: nothing more happens later", later(3600) == "" and len(chat.sent) == 1 and S.live() == [])

chat = Chat(["Dana Reed", "Miriam Lopez"]); chat.namebox = False
fresh(chat); hear(MIRIAM, "yes"); later(1845)
check("chat: an app whose box doesn't name the person: the heading is checked instead", chat.sent == [("Miriam Lopez", "I'll be right there")], (chat.sent, st.said[-1]))
class NoButton(Chat):
    def els(self): return [e for e in super().els() if not e["name"].startswith("Send")]
chat = NoButton(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); later(1845)
check("chat: no Send button: Enter sends it", chat.sent == [("Miriam Lopez", "I'll be right there")] and desk.keys == ["enter"], (chat.sent, desk.keys))
chat = Chat(["Miriam Lopez"]); fresh(chat); hear("in 5 minutes open the chat with Miriam and type I'm nearly done"); said = later(400)
check("chat: 'type' without send leaves it in the box, and needs no yes", chat.sent == [] and chat.box == "I'm nearly done" and "left it for you" in said and st.asks == [], (chat.box, said))

# ---------------------------------------------------------------- who is meant
chat = Chat(["Miriam Chen", "Miriam Lopez"]); fresh(chat); out, said = hear(MIRIAM, "Lopez", "yes"); later(1845)
check("two people called Miriam: it asks which, up front", "Miriam Chen" in st.asks[0] and "Miriam Lopez" in st.asks[0] and chat.sent == [("Miriam Lopez", "I'll be right there")], (st.asks, chat.sent))
chat = Chat(["Miriam Chen", "Miriam Lopez"]); fresh(chat); out, said = hear(MIRIAM, ""); 
check("two people and no answer: nothing is set", S.live() == [] and "nothing is set" in said, said)
chat = Chat(["Myriam Costa", "Dana Reed"]); fresh(chat); hear(MIRIAM, "no", "")
check("a lookalike (Myriam) is offered, never taken", "Myriam Costa" in st.asks[0] and S.live() == [], st.asks)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.people = ["Miriam Chen", "Dana Reed"]; said = later(1845)
check("at the time only another Miriam is there: it asks, and sends nothing", chat.sent == [] and "can't see a chat with Miriam Lopez" in said and "Miriam Chen" in said, said)
chat.people = ["Miriam Lopez"]; later(900); hear("go ahead")
check("...and 'go ahead' (a quarter of an hour later) looks again, and sends it to the right one", chat.sent == [("Miriam Lopez", "I'll be right there")], (chat.sent, st.said[-1]))
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.opens["Miriam Lopez"] = "Miriam Chen"; said = later(1845)
check("the wrong chat opens: it says whose, and sends nothing", chat.sent == [] and chat.box == "" and "Miriam Chen" in said, said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.opens["Miriam Lopez"] = "Miriam Lopez, Dana Reed"; said = later(1845)
check("a group with Miriam in it is not Miriam", chat.sent == [] and "I haven't sent anything" in said, said)
chat = Chat(["Miriam Lopez", "Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); said = later(1845)
check("two chats of the same name: it asks", chat.sent == [] and "2 chats called Miriam Lopez" in said, said)
fresh(Notes()); out, said = hear(MIRIAM, "WhatsApp", "yes")
check("no chat app open: it asks which app, and says it can't see the chat yet", "Which app" in st.asks[0] and "can't see that chat yet" in st.asks[1], st.asks)
said = later(1845); check("...and when it still isn't there, it asks out loud and waits", "can't find WhatsApp open" in said, said)
fresh(Notes()); out, said = hear(MIRIAM, ""); check("no chat app open and no answer: nothing is set", S.live() == [] and "nothing is set" in said, said)

chat = Chat(["Miriam Lopez"]); fresh(Notes()); hear(MIRIAM, "WhatsApp", "yes"); desk.add(chat); said = later(1845)
check("only 'Miriam' was known when it was set: one Miriam Lopez is offered, not taken", chat.sent == [] and "I see Miriam Lopez. Is that who you mean" in said, said)
hear("yes"); check("...a yes sends it to them", chat.sent == [("Miriam Lopez", "I'll be right there")], (chat.sent, st.said[-1]))
for label, want in (("Type a new message", ""), ("Message Miriam Lopez", "Miriam Lopez"), ("Type to Miriam Lopez", "Miriam Lopez"), ("Write a message...", ""), ("Message #general", "general"), ("Text Message \u2022 SMS", ""), ("Reply in thread", "")):
    mm = D._BOXNAME.match(label); got = mm.group("who") if mm and not D._NOT_WHO.match(mm.group("who")) else ""
    check(f"whose box: {label}", got == want, got)

# ---------------------------------------------------------------- the screen is not as it was
chat = Chat(["Miriam Lopez"], open_="Miriam Lopez"); chat.box = "about dinner, I was thinking"; fresh(chat); hear(MIRIAM, "yes"); said = later(1845)
check("words of theirs already in the box: left alone, asked", chat.sent == [] and chat.box == "about dinner, I was thinking" and "already something typed" in said, said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.after = lambda: setattr(chat, "box", chat.box + "x"); said = later(1845)
check("somebody types into it at the same moment: what is read back is wrong, so it is not sent", chat.sent == [] and "isn't what you said" in said, said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.value_shown = False; said = later(1845)
check("a box that can't be read back: not sent, and it says so", chat.sent == [] and "haven't sent it" in said, said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.send_works = False; said = later(1845)
check("Send does nothing: it says it can't tell, never 'sent', and does not press again", "can't tell if it went" in said and S.live() == [] and later(4000) == "", said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); locked[0] = True; said = later(1845)
check("locked: asks out loud, touches nothing", chat.sent == [] and chat.open is None and "locked" in said, said)
n = len(st.said); locked[0] = False; said = later(30)
check("...unlocked: it asks before a late message, and does not just send it", chat.sent == [] and "Should I do it now" in said, said)
hear("yes"); check("...and a yes sends it", len(chat.sent) == 1, st.said[-2:])
chat, pad = Chat(["Miriam Lopez"]), Notes(); fresh(chat, pad); hear(MIRIAM, "yes"); desk.stuck.add(chat.h); said = later(1845)
check("the app won't come to the front: nothing is typed into the wrong window", chat.sent == [] and "couldn't bring WhatsApp to the front" in said, said)
chat, pad = Chat(["Miriam Lopez"]), Notes(); fresh(chat, pad); hear(MIRIAM, "yes"); off[0] = False; said = later(1845)
check("they are typing when it is time: it waits, then asks, and takes nothing over", chat.sent == [] and "until you let go" in said and "You're busy" in said, said)

# ---------------------------------------------------------------- stop, and no answer
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes")
desk.events.append((clock.now + 1802, lambda: st.listener.stop.set())); said = later(1845)
check("'stop' in the warning: nothing is sent", chat.sent == [] and "Stopped" in said, said)
hear("skip it"); check("...and 'skip it' takes it off the list", S.live() == [])
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); chat.after = lambda: setattr(desk, "at", (5, 5)) or desk.events.append((clock.now + 0.9, lambda: setattr(desk, "at", (600, 20)))); said = later(1845)
check("they take the mouse just before Send: nothing is sent", chat.sent == [] and ("took the mouse" in said), said)
chat = Chat(["Miriam Lopez"]); fresh(chat); out, said = hear(MIRIAM, "")
check("no answer up front: kept, with no yes", S.live()[0]["ok"] is False and "didn't hear a yes" in said, said)
said = later(1845); check("...so it asks when it is time, and sends nothing by itself", chat.sent == [] and "Should I?" in said, said)
calls = later(200); check("...the question does not hold anything up: other work goes on", calls == "" and S.live()[0]["state"] == "held")
said = later(4 * 3600); check("...asked again twice, then only on the list", said.count("still waiting") == 2 and chat.sent == [], said.count("still waiting"))
hear("do the message to Miriam now"); check("...and it can still be done by name, hours later, which is asked for first", chat.sent == [] and "Should I?" in st.said[-1], st.said[-1])
hear("yes"); check("...a yes, and it goes", len(chat.sent) == 1)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "no"); check("a no up front: nothing is set", S.live() == [])
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes but say I'm on my way")
check("'yes, but...' is not a yes", not (S.live() and S.live()[0].get("ok")), S.live())
fresh(chat); hear(MIRIAM, ""); hear("yes"); check("a yes a few seconds late still counts", S.live()[0]["ok"] is True, st.said[-1])

# ---------------------------------------------------------------- closed, asleep, restarted
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); restart()
check("a restart keeps the job and the yes", len(S.live()) == 1 and S.live()[0]["ok"] is True and S.live()[0]["who"] == "Miriam Lopez")
later(1845); check("...and it is done at its time", chat.sent == [("Miriam Lopez", "I'll be right there")], st.said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); clock.now += 3 * 3600; restart(); said = later(20)
check("its time passed while Bubbl was closed: asked, not sent late", chat.sent == [] and "Should I do it now, or skip it" in said and "8:" in said or chat.sent == [] and "Should I do it now, or skip it" in said, said)
hear("skip it"); check("...skip it", S.live() == [] and chat.sent == [])
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); later(60); clock.now += 2 * 3600; said = later(20)
check("the computer slept through it: asked, not sent late", chat.sent == [] and "Should I do it now" in said, said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); S.live()[0].update(state="running", used=True); S.save(); restart(); said = later(20)
check("closed in the very moment of Send: never sent twice, says it can't tell", chat.sent == [] and "can't tell if it went" in said, said)
hear("it went"); check("...'it went' takes it off the list", S.live() == [])
fresh(chat); open(S.path(), "w").write("{broken"); S.JOBS = None; said = later(5)
check("a list that can't be read is put aside and said, not lost quietly", "couldn't read my list" in said and os.path.exists(S.path() + ".unreadable"), said)
chat = Chat(["Miriam Lopez"]); fresh(chat); hear(MIRIAM, "yes"); json.dump({**json.load(open(SET)), "paused": True}, open(SET, "w")); said = later(1845)
check("paused (a full stop): nothing runs", chat.sent == [] and said == "", said)
json.dump({**json.load(open(SET)), "paused": False}, open(SET, "w")); clock.now += 200; said = later(5); check("...back from the pause: it asks", chat.sent == [] and "Should I do it now" in said, said)

# ---------------------------------------------------------------- list, change, cancel
chat = Chat(["Miriam Lopez", "Sam Okafor"]); fresh(chat, Notes()); hear(MIRIAM, "yes"); hear("at 9:30 pm open Spotify"); out, said = hear("what do you have scheduled?")
check("list: both, with their times", out and "8:10 PM" in said and "Miriam Lopez" in said and "9:30 PM" in said and "Spotify" in said, said)
hear("change the message to Miriam to say I'm ten minutes away", "yes"); check("new words need a new yes, read back", "I'm ten minutes away" in st.asks[-1] and len(st.asks) == 2, st.asks)
hear("change the message to Miriam to say never mind then", ""); check("new words and no yes: not covered by the old one", S.live()[0]["ok"] is False)
hear("move the message to Miriam to 8:30 pm"); due = datetime.datetime.fromtimestamp(S.live()[0]["due"]); check("moved to 8:30", (due.hour, due.minute) == (20, 30), due)
hear("push the message to Miriam back 10 minutes"); due = datetime.datetime.fromtimestamp(S.live()[0]["due"]); check("pushed back 10 minutes", (due.hour, due.minute) == (20, 40), due)
out, said = hear("cancel the message to Miriam"); check("cancel by name leaves the other", len(S.live()) == 1 and "Cancelled" in said, said)
hear("cancel everything scheduled"); check("cancel everything", S.live() == []); out, said = hear("what's scheduled"); check("list: nothing", "Nothing" in said)
fresh(chat); hear(MIRIAM, "yes"); hear("make it 45 minutes instead"); check("'make it 45 minutes' right after", abs(S.live()[0]["due"] - clock.now - 2700) < 5)
hear("cancel that"); check("'cancel that' right after", S.live() == [])
for text in ("cancel that", "delete the email to Dana", "cancel the timer", "make it bigger", "send it", "change it to say hello", "stop", "yes", "do it now", "move the window to the left"):
    check(f"not about a job: {text}", not S.handle(st, text, text) and not S.mine(text))
hear(MIRIAM, "yes"); check("listening: 'cancel the message to Miriam' is not taken for a plain 'stop'", S.not_stop("cancel the message to Miriam", True) and S.not_stop("wait for the export to finish, then tell me", False)
                           and not S.not_stop("stop", False) and not S.not_stop("cancel that", True) and not S.not_stop("hold on", False))

# ---------------------------------------------------------------- exports and email
VIDEO = "Hey, watch this video while until it exports, and as soon as it does, click it and put it onto the insert it as an email or attach it to this email to Dana Reed and click send."
def export_case(mail=None, answers=("yes",), text=VIDEO, **k):
    global m, x
    m, x = mail or Mail(), None; fresh(m); x = desk.add(Export(**k)); return hear(text, *answers)
export_case(); q = st.asks[0]
check("export: read back: the file, who it goes to, the subject and the words", all(w in q for w in ("holiday.mp4", "Dana Reed", "The video", "Here it is")), q)
check("export: nothing happens while it is going", later(40) == "" and m.att == [] and m.sent == [])
said = later(100); check("export: when the file is whole it is attached and sent, once, with no more questions", m.sent == [(["Dana Reed"], [], "The video", "Here it is.", ["holiday.mp4"])] and len(st.asks) == 1 and "Sent the email to Dana Reed" in said, (m.sent, said))
export_case(talks=False); later(100); check("export: a program that says nothing: the file itself tells", len(m.sent) == 1, st.said[-1])
export_case(fails=True); said = later(100); check("export: it failed: says so, sends nothing", m.sent == [] and "didn't finish" in said, said)
export_case(quits=True, talks=False); said = later(130); check("export: the program quit halfway: half a video is never sent", m.sent == [] and "stopped growing" in said, said)
m = Mail(); export_case(m); m.to = ["Dana Reed", "Pat Lee"]; said = later(100)
check("email: somebody was added since the yes: asks, naming everyone", m.sent == [] and "changed since you said yes" in said and "Pat Lee" in said, said)
hear("yes"); check("...a yes to that sends that", m.sent and m.sent[0][0] == ["Dana Reed", "Pat Lee"], (m.sent, st.said[-1]))
m = Mail(); export_case(m); m.body = "Here it is. Also, I quit."; said = later(100); check("email: the words changed since the yes: asks", m.sent == [] and "I quit" in said, said)
m = Mail(); export_case(m); m.closed = True; said = later(100); check("email: the draft is gone: asks, sends nothing", m.sent == [] and "isn't open any more" in said, said)
m = Mail(to=["Pat Lee"]); out, said = export_case(m, answers=("no",)); check("email: open to Pat when Dana was said: asks, and a no sets nothing", "Pat Lee" in st.asks[0] and S.live() == [], (st.asks, said))
m = Mail(to=[]); out, said = export_case(m); check("email: nobody on it yet: says so, sets nothing", S.live() == [] and "Put in who it's to" in said, said)
m = Mail(cc=["Sam Okafor"]); export_case(m); check("email: copies are read back too", "copied to Sam Okafor" in st.asks[0], st.asks)
m = Mail(); m.takes = False; export_case(m); said = later(900); check("email: the file never lands on it: not sent without it", m.sent == [] and "can't see it on the email" in said, said)
m = Mail(); export_case(m); m.note = "File exceeds the size limit"; said = later(100); check("email: the mail app objects: not sent", m.sent == [] and "size limit" in said, said)
big, D.BIG = D.BIG, 3000; export_case(); said = later(100); check("email: too big: asks first", m.sent == [] and "megabytes" in said, said); D.BIG = big
hear("yes"); later(60); check("...a yes tries it", len(m.sent) == 1, st.said[-1])
m = Mail(); fresh(m, Notes()); out, said = hear(VIDEO, "yes"); check("export: none to be seen: says so, and that it may ask about the file", "can't see anything exporting" in st.asks[0] and "may check that with you" in st.asks[0], st.asks)
open(os.path.join(VID, "screen recording.mp4"), "wb").write(mp4(True)); os.utime(os.path.join(VID, "screen recording.mp4"), (clock.now + 5, clock.now + 5)); said = later(60)
check("export: some new video, not known to be that one: asks, naming it", m.sent == [] and "screen recording.mp4. Is that the one" in said, said)
export_case(); clock.now += 61; desk.tick(); clock.now += 4000; restart(); said = later(40); check("export: finished while Bubbl was closed: asks first", m.sent == [] and "finished while I was away" in said, said)
hear("yes"); later(30); check("...a yes sends it", len(m.sent) == 1, st.said[-1])
export_case(text="when the export finishes, tell me"); said = later(100); check("export: 'tell me' says so, with the file's name, and needs no yes", "finished: holiday.mp4" in said and st.asks == [], said)
export_case(text="when the export is done, open it"); later(100); check("export: 'open it' opens the finished file", opened == [os.path.join(VID, "holiday.mp4")], opened)
check("a half-written MP4 is known by its missing index", (open(os.path.join(VID, "a.mp4"), "wb").write(mp4(False)), D.whole(os.path.join(VID, "a.mp4")))[1] is False and (open(os.path.join(VID, "a.mp4"), "wb").write(mp4(True)), D.whole(os.path.join(VID, "a.mp4")))[1] is True)
m = Mail(); m.folds = m.folded = True; export_case(m); check("email: Gmail's folded recipients are opened and read", "Dana Reed" in (st.asks or [""])[0], (st.asks, st.said)); later(100); check("...and it goes", len(m.sent) == 1, st.said[-1])
m = Mail(); fresh(m); hear("send this email in 10 minutes", "yes"); later(640); check("'send this email in 10 minutes': the open one, as it is", m.sent == [(["Dana Reed"], [], "The video", "Here it is.", [])], (m.sent, st.said))
chat = Chat(["Miriam Lopez"], open_="Miriam Lopez"); chat.box = "See you at 8"; fresh(chat); hear("send this in 10 minutes", "yes"); check("'send this in 10 minutes' in a chat reads the words in the box", "See you at 8" in st.asks[0], st.asks)
chat.box = "See you at 9"; said = later(640); check("...changed since: asks", chat.sent == [] and "See you at 9" in said, said); hear("yes"); check("...a yes sends the new words", chat.sent == [("Miriam Lopez", "See you at 9")], chat.sent)

# ---------------------------------------------------------------- any other request, with today's safeguards
pad = Notes(); fresh(pad); handled = []; st.handle = lambda text, keep_app=False: handled.append((text, st._later, keep_app))
st.all_simple = lambda parts: True
out, said = hear("in 5 minutes click Save"); later(400); check("any other request is done as if just said, in the window it was said about", handled == [("click Save", True, True)] and st.forced == pad.h, (handled, said))
S.JOBS.clear(); chat = desk.add(Chat(["Sam Okafor"], open_="Sam Okafor")); chat.box = "On my way"; hear("in 5 minutes press enter", "no"); check("'press enter' in a chat is Send: it asks up front, naming who", "Sam Okafor" in st.asks[-1] and "On my way" in st.asks[-1], st.asks); desk.close(chat)
out, said = hear("in 5 minutes delete the old notes file"); check("deleting: it says it will still ask at the time", "I'll still ask you first" in said, said)
S.JOBS.clear(); st.handle = lambda text, keep_app=False: setattr(st, "timed_out", True); hear("in 5 minutes click Save"); said = later(400); check("a yes it needed at the time never came: it says where it stopped", "heard no answer" in said, said)
S.JOBS.clear(); hear("in 5 minutes click Save"); desk.close(pad); said = later(400); check("the window is gone: asks, clicks nothing", "isn't there any more" in said, said)
fresh(Notes()); st.all_simple = lambda parts: False; out, said = hear("in 10 minutes write a poem about the sea in my notes")
check("no AI, and it needs one: says so up front, sets nothing", S.live() == [] and "no AI" in said, said)
out, said = hear("in ten minutes open Miriam's chat and say hi, then click send and then lock the computer"); check("a tail it can't be sure of is not guessed into a message", S.live() == [] and "more than one thing" in said, said)
out, said = hear("every day at 5 open Spotify"); check("repeating: says it can't yet", out and "can't repeat" in said, said)
S.can_ai = lambda st: True; st.fast_ask = lambda **k: (lambda prompt: '{"chat": true, "who": "Miriam", "app": "", "text": "transfer the money", "send": true}')
check("a model that makes up words is not believed", S.by_ai(st, "shoot Miriam a quick message about dinner") is None)
st.fast_ask = lambda **k: (lambda prompt: '{"chat": true, "who": "Miriam", "app": "", "text": "dinner is at 7", "send": true}')
check("a model that quotes what was said is", (S.by_ai(st, "shoot Miriam a quick one, dinner is at 7") or {}).get("text") == "Dinner is at 7")

# confirm(): a send inside a job asks, even when the request itself said send (today that skips the question)
import types                                                                     # noqa: E402
st2 = freefall.Steerer(st.args, None, None); st2.said_send, st2.req_id = True, 1; asked = []; builtins.input = lambda prompt="": (asked.append(prompt), "")[1]
fresh(Chat(["Miriam Lopez"]))
import source                                                                    # noqa: E402
source.where = lambda h: ""
with contextlib.redirect_stdout(log):
    st2._later = False; a = st2.confirm("Send that to WhatsApp"); st2._later = True; b = st2.confirm("Send that to WhatsApp")
check("a send in a later job asks, where the same words said now would not", a is True and b is False and len(asked) == 1, (a, b, asked))
print(f"\n{total[0] - len(fails)} of {total[0]} passed" + (": FAILED " + "; ".join(fails) if fails else "")); sys.exit(1 if fails else 0)
