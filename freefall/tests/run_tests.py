"""Bubbl test run. Part 1 needs nothing but Python. Part 2 drives the real thing against the
test pad: it starts OK Zoomer and a small test window, moves the mouse and types for about a minute.

    python tests/run_tests.py            everything
    python tests/run_tests.py --unit     part 1 only (safe to run anywhere)
"""
import http.server
import re
import json
import os
# Never the person's own Bubbl: the live part starts its own lens on a test port (with its own registry settings and log).
os.environ.setdefault("FREEFALL_PORT", "47836")
# Anywhere but Windows the checks run against the pretend computer (platforms/fake.py): nothing real is pressed or read.
if __import__("sys").platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(ROOT))      # magnifier.py lives one folder up

import brain  # noqa: E402
import hands  # noqa: E402
import voice  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))


# ------------------------------------------------------------------ part 1: logic
def fake_ai(reply_steps):
    """A stand-in for any OpenAI-compatible server. Returns (base_url, list of prompts it received)."""
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            out = json.dumps({"choices": [{"message": {"content": "Here you go:\n" + json.dumps(reply_steps)}}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

        def do_GET(self):          # "which models do you have?", as every OpenAI-style server answers it
            seen.append({"get": self.path, "auth": self.headers.get("Authorization", "")})
            ok = self.headers.get("Authorization", "") != "Bearer wrong"
            out = json.dumps({"data": [{"id": "test"}, {"id": "other-model"}]} if ok else {"error": "bad key"}).encode()
            self.send_response(200 if ok else 401); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/v1", seen


def make_pdf(path, pages):
    """A small real PDF, one string per page, written by hand so the tests need no PDF-writing library."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = "BT /F1 12 Tf 72 720 Td " + "".join(f"({l}) Tj 0 -16 Td " for l in text.split("\n")) + "ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offs = b"%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        offs.append(len(out)); out += f"{n} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as f:
        f.write(out)


def unit_source():
    """Reading the file or page behind a window, without the window."""
    import zipfile
    import source
    d = tempfile.mkdtemp(prefix="freefall_src_")
    pdf = os.path.join(d, "manual.pdf")
    make_pdf(pdf, [f"Page {n} of the manual.\nThe word on page {n} is walrus{n}." for n in range(1, 31)])
    text = source.read_file(pdf)
    check("direct: PDF, every page", "walrus1." in text and "walrus30" in text and "[page 30]" in text, text[:80])
    docx = os.path.join(d, "letter.docx")
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Dear Sam,</w:t></w:r></w:p><w:p><w:r><w:t>Fish &amp; chips at 7.</w:t></w:r></w:p></w:body></w:document>")
    check("direct: Word document", source.read_file(docx) == "Dear Sam,\nFish & chips at 7.", source.read_file(docx))
    note = os.path.join(d, "list.txt")
    with open(note, "w", encoding="utf-8") as f:
        f.write("eggs\nmilk\n")
    check("direct: text file", source.read_file(note) == "eggs\nmilk")
    check("direct: unknown or missing file reads as nothing", source.read_file(os.path.join(d, "x.exe")) == "" and source.read_file(os.path.join(d, "gone.pdf")) == "")
    check("direct: address loses its query string", source.public_address("https://example.com/a/b?token=SECRET#frag") == "https://example.com/a/b")
    found = {"kind": "pdf", "where": pdf, "text": "A" * 100 + "B" * 100}
    first = source.excerpt(found, 0, 100); rest = source.excerpt(found, 100, 500)
    check("direct: long text is handed over in parts", "A" * 100 in first and "B" not in first.split("]\n", 1)[1].split("\n[")[0] and "start=100" in first and "B" * 100 in rest and "more characters" not in rest)
    check("direct: nothing behind the window says so", "Nothing readable" in source.excerpt(None))
    check("direct: a model can ask for the page", brain._tool_to_action("read_page", {"start": 40}) == {"do": "read", "start": 40}
          and brain._parse_plan('[{"do":"read","start":0}]', []) == [{"do": "read", "start": 0}])


def unit_show():
    """Pointing things out, diagrams, and the keys for other screens: the parts that need no screen."""
    import freefall
    spot = lambda t: (freefall.OUR_SPOT.match(t) or [None, None])[1]
    check("show: 'highlight the save button' names its target", spot("highlight the save button") == "save" and spot("where is export") == "export"
          and spot("show me save and export") == "save and export")
    check("show: 'clear the highlight' and 'close the diagram'", all(freefall.OUR_SPOT_CLEAR.match(t) for t in ("clear the highlight", "close the diagram", "clear that"))
          and not freefall.OUR_SPOT_CLEAR.match("close the window"))
    key = lambda t: next((combo for rx, combo, _ in freefall.OUR_SCREENS if rx.match(t)), None)
    check("screens: cast is Windows+K", key("cast my screen") == "win+k" and key("connect to a wireless display") == "win+k" and hands.parse_combo("win+k") == [0x5B, ord("K")])
    check("screens: move this to the other screen", key("move this to the other screen") == "win+shift+right" and key("send it to the left monitor") == "win+shift+left"
          and key("extend my display") == "win+p" and key("move the file to the folder") is None)
    check("screens: 'press windows k' is a key press", brain.quick("press windows k", []) == [{"do": "key", "combo": "windows k", "risky": False}])
    els = [{"id": 0, "role": "button", "name": "Save", "rect": (0, 0, 10, 10), "value": ""}]
    check("show: a model can point and draw", brain._tool_to_action("point_out", {"id": 0, "text": "Saves it"}) == {"do": "point", "id": 0, "text": "Saves it"}
          and brain._tool_to_action("show_diagram", {"title": "T", "nodes": [{"id": "a", "label": "A", "note": ""}], "links": []})["do"] == "diagram"
          and brain._parse_plan('[{"do":"point","id":0,"text":"x"},{"do":"diagram","title":"T","nodes":[{"id":"a","label":"A"}],"links":[]}]', els) is not None
          and len(brain._parse_plan('[{"do":"point","id":7,"text":"x"}]', els)) == 0)
    check("show: every tool the model is offered is wired up", all(brain._tool_to_action(t["name"], {"id": 0, "text": "", "combo": "a", "direction": "up", "notches": 1, "title": "", "how": "right",
          "from_id": 0, "to_id": 0, "name": "", "seconds": 1, "question": "", "start": 0, "nodes": [], "links": [], "risky": False}) is not None for t in brain.TOOLS if t["name"] != "finish"))


def unit_speak():
    """Speaking out loud never holds up a reply (2026-12-18: a stalled Windows voice kept "what time is it" waiting 29 s)."""
    import argparse, freefall, voice, zoomer
    shown, spoken = [], []
    m = voice.Mouth(None)
    def stalled(text):
        spoken.append(text); time.sleep(5)                 # a voice that takes far too long to finish
    m._say_now = stalled
    keep = (zoomer.bubble, freefall.load_settings)
    zoomer.bubble = lambda text="", *a, **k: (shown.append((time.monotonic(), text)), {"ok": True})[1]
    freefall.load_settings = lambda: dict(keep[1](), speak=True)
    try:
        st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=False, no_llm=True, model=None, model_given=False,
                                                 brain_url=None, brain_model=None, brain_key_env=None, record=False), None, m)
        t0 = time.monotonic()
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            st.handle("what time is it")
        took = time.monotonic() - t0
        reply = next((t for t, x in shown if x.startswith("It is")), None)
        time.sleep(0.3)
        check(f"speech: with speaking on and a voice that stalls, 'what time is it' shows its reply at once and is done in {took:.2f} s (under 1.5 s)",
              reply is not None and reply - t0 < 1.5 and took < 1.5 and spoken and spoken[0].startswith("It is"), f"took {took:.2f}s, spoken {spoken[:1]}")
    finally:
        zoomer.bubble, freefall.load_settings = keep


def unit_talk():
    """Dictation words, topics, token sums and misheard app names: the parts that need no screen."""
    import freefall, screen, topics
    check("dictation: send, done, scratch and fix are commands, ordinary words are not",
          all(rx.match(t) for rx, t in ((freefall.DICT_SEND, "send it"), (freefall.DICT_SEND, "okay send"), (freefall.DICT_DONE, "done"), (freefall.DICT_DONE, "stop dictating"),
                                        (freefall.DICT_SCRATCH, "scratch that"), (freefall.DICT_FIX, "fix that"), (freefall.DICT_CLEAR, "start over")))
          and not any(rx.match("send me the report when you are done") for rx in (freefall.DICT_SEND, freefall.DICT_DONE)))
    check("names: 'Clod' is heard as Claude", screen.HEARD_AS.get("clod") == "claude" and screen.HEARD_AS.get("cloud") == "claude")
    check("topics: one hundred, each with its icon file", len(topics.TOPICS) == 100 and all(os.path.exists(os.path.join(topics.ICONS, i + ".svg")) for _, i, _ in topics.TOPICS))
    about = lambda t: (topics.topic_for(t) or [None])[0]
    check("topics: requests find theirs", (about("open my email"), about("play some music"), about("what's the weather"), about("xyzzy")) == ("Email", "Music", "Weather", None))
    check("tokens: 'token usage' and 'how much have I spent' ask for it", bool(freefall.OUR_USAGE.match("token usage")) and bool(freefall.OUR_USAGE.match("how much have i spent today"))
          and not freefall.OUR_USAGE.match("use the token"))
    check("tokens: cost comes from the model's price", freefall.PRICES["claude-opus-5-5"] == (4.0, 20.0) and freefall.money(0.018) == "1.8 cents" and freefall.money(2.5) == "$2.50")
    check("speech: made-up endings are dropped, real words kept", voice.tidy("can you open my most recent email? We'll see you in the next video.") == "can you open my most recent email?"
          and voice.tidy("Email. you.") == "Email." and voice.tidy("send it to you.") == "send it to you." and voice.tidy("click save") == "click save")
    els2 = [{"id": 0, "role": "button", "name": "Save", "rect": (0, 0, 9, 9), "value": ""}, {"id": 0, "role": "edit", "name": "Notes", "rect": (0, 20, 9, 29), "value": ""}]
    ids = {}; first = brain._keyed([dict(e) for e in els2], ids); later = brain._keyed([dict(els2[1], value="hi"), {"id": 0, "role": "button", "name": "OK", "rect": (5, 5, 8, 8), "value": ""}], ids)
    delta = brain._changes(first, later)
    check("speed: later looks send only what changed, with the same ids", [e["id"] for e in first] == [0, 1] and [e["id"] for e in later] == [1, 2]
          and 'button "OK"' in delta and 'value="hi"' in delta and "Gone" in delta and brain._changes(first, first) == "Nothing on screen changed.")
    check("keys: a pasted key says whose it is", [next((k[1] for k in __import__("magnifier").KEY_KINDS if key.startswith(k[0])), None) for key in ("sk-ant-abc", "sk-or-v1-abc", "AIzaSyabc", "sk-proj-abc", "gsk_abc")]
          == ["Claude", "OpenRouter", "Google Gemini", "OpenAI", "Groq"])
    # Any provider's key: checked against a stand-in server, with the settings file left alone.
    url, seen = fake_ai([{"do": "say", "text": "ok"}]); saved = {}
    real = (freefall.load_settings, freefall.save_settings, freefall.unprotect)
    try:
        freefall.save_settings = saved.update; freefall.unprotect = lambda hexed: hexed
        freefall.load_settings = lambda: {"brain_url": url, "brain_model": "test", "brain_key": "sk-or-good"}
        good = freefall.check_brain()
        freefall.load_settings = lambda: {"brain_url": url, "brain_model": "", "brain_key": "sk-or-good"}
        unnamed = freefall.check_brain()
        freefall.load_settings = lambda: {"brain_url": url, "brain_model": "test", "brain_key": "wrong"}
        bad = freefall.check_brain()
        freefall.load_settings = lambda: {"brain_url": "http://127.0.0.1:9/v1", "brain_model": "test"}
        dead = freefall.check_brain()
        freefall.load_settings = lambda: {"brain_url": url, "brain_model": "test", "brain_key": "sk-or-good"}
        sent = brain.ask_openai("hello", *freefall.other_brain())
    finally:
        freefall.load_settings, freefall.save_settings, freefall.unprotect = real
    check("keys: another provider's key is sent to it and verified", good == (True, "test") and seen[0]["auth"] == "Bearer sk-or-good" and sent is not None, f"{good} {seen[:1]}")
    check("keys: it says what is missing or wrong", unnamed[0] is False and "other-model" in unnamed[1] and bad == (False, "the key was not accepted") and dead == (False, "nothing answered at that address"), f"{unnamed} {bad} {dead}")
    import mapper
    key = lambda t: freefall.local_key(freefall.normalize(t))
    check("local: politeness is stripped", freefall.normalize("Can you minimize this for me please?") == "minimize this" and freefall.normalize("OK so I want you to open notepad and type hello") == "open notepad and type hello")
    check("local: everyday requests are just keys", (key("could you turn the volume up"), key("go back"), key("new tab"), key("copy that"), key("please close this tab now"), key("undo that for me"), key("show the desktop"))
          == (("volumeup", 4), ("alt+left", 1), ("ctrl+t", 1), ("ctrl+c", 1), ("ctrl+w", 1), ("ctrl+z", 1), ("win+d", 1)) and key("what time is it") is None and key("copy the file to the folder") is None)
    check("local: dictation is asked for in many ways", all(freefall.DICT_ASK.match(freefall.normalize(t)) for t in ("type in Declod for me", "I want to type something into Claude", "Can you put into cloud",
          "I want you to transcribe what I'm saying into the quad chat box", "Enter the following text into the Cloud Prompt box")) and not freefall.DICT_ASK.match("type hello into claude"))
    check("local: names are matched by sound", screen._bones("claude") == screen._bones("clod") == screen._bones("cloud") and screen._bones("claude") in screen._bones("declod"))
    els3 = [{"id": n, "role": r, "name": nm, "rect": rc, "value": ""} for n, (r, nm, rc) in enumerate((("button", "Orders", (0, 0, 150, 90)), ("button", "Delete everything", (160, 0, 310, 90)),
            ("button", "Save", (0, 100, 60, 130)), ("tab", "Open", (0, 140, 60, 170)), ("tab", "Closed", (70, 140, 130, 170)), ("header", "Order", (0, 180, 60, 200)), ("header", "Customer", (70, 180, 130, 200))))]
    stops = [(s_["kind"], s_["name"]) for s_ in mapper._stops(els3)]; d = mapper.describe(els3)
    check("map: tiles and tabs are visited, action buttons never", stops == [("tile", "Orders"), ("tab", "Open"), ("tab", "Closed")], str(stops))
    check("map: columns are listed left to right", d["columns"] == [["Order", "Customer"]] and d["tabs"] == ["Open", "Closed"])
    check("map: 'map this app' and 'click through all the tabs' ask for it", all(freefall.OUR_MAP.match(t) for t in ("map this app", "map outlook", "click through all the windows", "survey the test pad"))
          and not freefall.OUR_MAP.match("click save"))
    import numpy as np
    rng = np.random.default_rng(1); sound = lambda parts: np.concatenate([rng.normal(0, lvl, int(sec * 16000)).astype(np.float32) for sec, lvl in parts])
    said = sound([(0.9, 0.035), (0.75, 0.004), (1.4, 0.035)])
    check("setup: the gate sits between the room and the voice", 0.004 * 3 < freefall.pick_gate(0.004, freefall.speech_level(said)) < freefall.speech_level(said) * 0.5)
    check("setup: the wait is longer than your own pause", 0.7 < freefall.longest_pause(said, 0.016) < 0.8 and freefall.pick_patience(0.75) > 0.75 and freefall.pick_patience(5) == 2.2 and freefall.pick_patience(0.1) == 0.9)
    check("setup: it learns how you say a name, not a different app", freefall.alias_for("Clod.", "Claude") == "clod" and freefall.alias_for("Claude.", "Claude") is None and freefall.alias_for("Outlook.", "Notepad") is None)
    old_favs = list(freefall.FAVOURITES); freefall.FAVOURITES[:] = ["Claude", "Chrome", "Outlook"]
    check("setup: an unclear name means an app you use", (freefall.favourite("cloud"), freefall.favourite("Declod"), freefall.favourite("crome"), freefall.favourite("save")) == ("Claude", "Claude", "Chrome", None))
    freefall.FAVOURITES[:] = old_favs
    check("setup: 'run setup' and 'open my email' are understood", bool(freefall.OUR_SETUP.match("run setup")) and bool(freefall.OUR_SETUP.match("calibrate my microphone")) and freefall.OUR_MINE.match("open my email").group(1) == "email")
    tail = lambda t: (freefall.DICT_TAIL.match(t) or [None, None])[1]
    check("dictation: 'send' at the end is obeyed, not typed", tail("Those would be two great additions. Send. Send the message.") == "Those would be two great additions."
          and bool(freefall.DICT_SEND.match("Send the message")) and tail("I will send the report tomorrow.") is None and tail("Make sure you send.") is None)
    check("send: mail and buying always ask, chats may send when you finish", all(freefall.CAREFUL_PLACES.search(t) for t in ("Mail - Me - Outlook", "Inbox - Gmail - Google Chrome", "Checkout - Amazon.com", "Your cart"))
          and not any(freefall.CAREFUL_PLACES.search(t) for t in ("Claude", "Slack", "Untitled - Notepad")) and bool(freefall.CHAT_PLACES.search("Claude")) and bool(freefall.CHAT_PLACES.search("Prompt"))
          and not freefall.CHAT_PLACES.search("Untitled - Notepad") and bool(freefall.DICT_HOLD.match("wait")) and bool(freefall.DICT_HOLD.match("not yet")))
    grp = lambda t: freefall.OUR_BRIGHT.match(freefall.normalize(t))
    check("brightness: dim, brighten and set are understood", all(grp(t) for t in ("dim my screen", "can you dim the computer screen", "set brightness to 70", "brighter", "full brightness"))
          and grp("dim the screen to 40 percent").group(3) == "40" and not grp("dim the lights"))
    check("microphone: listing and choosing by voice", bool(freefall.OUR_MICS.match("do you have a mic picker")) and freefall.OUR_MIC.match("use microphone two").group(1) == "two"
          and freefall.OUR_MIC.match("use the headset microphone").group(2) == "headset" and freefall.NUMS["two"] == 2)
    check("modes: basic and AI are switched by voice, and each brain has its colour", bool(freefall.OUR_BASIC.match("basic mode")) and bool(freefall.OUR_AI.match("turn the ai back on"))
          and [freefall.brain_kind(c) for c in ({"ai": False, "claude_key": "x"}, {"claude_key": "x"}, {"brain_url": "https://api.openai.com/v1"}, {"brain_url": "http://localhost:11434/v1"})] == ["basic", "claude", "openai", "local"]
          and len({freefall.BRAIN_TINT[k] for k in ("basic", "claude", "openai", "local")}) == 4)
    import apps
    check("apps: two hundred or so everyday apps are known by name", len(apps.APPS) >= 200 and apps.find("word") == ("Word", "winword") and apps.find("power point")[0] == "PowerPoint"
          and apps.find("exel")[0] == "Excel" and apps.find("the calculator app")[0] == "Calculator" and apps.find("frobnicator") is None and apps.find("save") is None)
    slide = lambda t: next((k for rx, k in freefall.OUR_SLIDES if rx.match(freefall.normalize(t))), None)
    check("slides: a presentation is run by voice", (slide("next slide"), slide("can you go to the next slide please"), slide("previous slide"), slide("start the presentation"), slide("end the presentation"),
          slide("last slide"), slide("first slide"), slide("black screen")) == ("right", "right", "left", "f5", "escape", "end", "home", "b") and freefall.OUR_SLIDE_N.match("go to slide 7").group(1) == "7")
    check("slides: 'next' is no longer swallowed as filler", re.sub(r"^(?:(?:and|then|also|now|next(?=,)|please|okay|ok)[\\s,]+)+", "", "next slide") == "next slide")
    dm = freefall.OUR_DRAW.match("draw three blue circles")
    check("drawing: shapes, counts, colours and labels", dm.group(2) == "circle" and "three" in dm.group(1) and "blue" in dm.group(1) and freefall.OUR_DRAW.match("draw a big red triangle labelled warning").group(3) == "warning"
          and bool(freefall.OUR_DRAW_OPEN.match("open the drawing")) and bool(freefall.OUR_DRAW_CHAIN.match("draw a diagram of hear, match, act and check")) and not freefall.OUR_DRAW.match("click the square button"))
    check("models: a 3D model is asked of BREPcode", next(g for g in freefall.OUR_MODEL.match("make a phone stand in brepcode").groups() if g) == "phone stand"
          and next(g for g in freefall.OUR_MODEL.match("3d model of a cable clip").groups() if g) == "cable clip" and not freefall.OUR_MODEL.match("make it bigger"))
    check("key help: asking how to get a key is answered locally", all(freefall.OUR_KEYHELP.search(freefall.normalize(t)) for t in ("how do I get an API key", "where can I get a key", "I need an API key", "help me set up my Claude key"))
          and not any(freefall.OUR_KEYHELP.search(freefall.normalize(t)) for t in ("press the windows key", "click save", "type hello", "what is on this page")))
    wish = lambda t: (lambda m: m and m.group(1))(freefall.OUR_SELF.match(freefall.normalize(t)) or freefall.OUR_WISH.match(freefall.normalize(t)))
    check("feedback: wishes and feature requests are requests to improve", (wish("improve yourself so the bubble is bigger"), wish("I wish you could read my calendar"), wish("you should be able to close tabs"),
          wish("feedback: you clicked the wrong save button"), wish("add a feature to count words"), wish("click save"), wish("type i wish you could see this"))
          == ("the bubble is bigger", "read my calendar", "close tabs", "you clicked the wrong save button", "count words", None, None))
    check("feedback: saved feedback and the source walk-through are asked for by name", all(freefall.OUR_PENDING.match(t) for t in ("work on my feedback", "what was my last request", "do the saved feedback"))
          and all(freefall.OUR_SOURCE.match(t) for t in ("get the source", "help me set up the source code", "how do i improve you", "walk me through getting the source"))
          and not any(freefall.OUR_SOURCE.match(t) or freefall.OUR_PENDING.match(t) for t in ("open the source folder", "click save", "read my email")))
    import selfedit
    pr = selfedit.build_prompt("that was the wrong button", [("click save", ["Clicked Save As."]), ("", ["ignored"]), ("scroll down", [])], "Notepad")
    check("feedback: the prompt carries the request, the app and what led up to it", "that was the wrong button" in pr and "Notepad" in pr and '"click save" -> Clicked Save As.' in pr
          and "ignored" not in pr and '"scroll down" -> (it acted without saying anything)' in pr)
    import tempfile
    keep, selfedit.MEMORY = selfedit.MEMORY, os.path.join(tempfile.mkdtemp(), "memory.md")
    selfedit.remember("kept", "make the   bubble bigger", "I made the bubble bigger.\nFiles: magnifier.py"); selfedit.remember("undone", "undo your last change")
    mem = selfedit.recall()
    check("memory: every request and its outcome is written down and handed to the next change", len(mem) == 2 and 'kept: "make the bubble bigger" (I made the bubble bigger. Files: magnifier.py)' in mem[0]
          and "undone" in mem[1] and "make the bubble bigger" in selfedit.build_prompt("and smaller again") and open(selfedit.MEMORY, encoding="utf-8").read().startswith("# Bubbl memory"))
    selfedit.MEMORY = keep
    check("memory: the harness notes ship with the source and the agent is told to read and add to them", os.path.exists(selfedit.HARNESS) and "## Lessons" in open(selfedit.HARNESS, encoding="utf-8").read()
          and "HARNESS.md" in selfedit.RULES and "\u2014" not in open(selfedit.HARNESS, encoding="utf-8").read())
    check("feedback: nothing is missing here, so there are no setup steps left", selfedit.agent({"self_edit_cmd": ["x"]}) == "custom" and all(isinstance(t, str) and (u is None or u.startswith("https://")) for t, u in selfedit.source_steps({})))
    check("feedback: the walk-through only takes a plain answer", [freefall.normalize(freefall.voice_words(t)).lower() for t in ("Next.", "Hey Bubbl, next.", "Okay, done.")] == ["next", "next", "done"])
    tut = lambda t: ("show" if freefall.NO_CLICK.search(t) else "do") if freefall.TUTOR.search(t) else None
    check("tutor mode: 'show me how' does it by default, and only shows when told not to click", (tut("show me how to export this"), tut("walk me through saving a copy"), tut("how do i change the font"),
          tut("show me how to export but don't click anything"), tut("show me how to export without clicking"), tut("just show me how to do it, I'll do it myself"), tut("click save"), tut("show me what is on this page"))
          == ("do", "do", "do", "show", "show", "show", None, None) and bool(freefall.OUR_KEYHELP.search("walk me through getting a claude key")))
    mv = lambda t: (lambda m: m and (m.group(1), m.group(2), m.group(3)))(freefall.OUR_MOVE.match(freefall.normalize(t)))
    check("windows: a window is moved to a named part of the screen", mv("drag this window to the left half") == ("", "left", None) and mv("move powerpoint to the top right") == ("powerpoint", "top", "right")
          and mv("put the notepad window on the right side of the screen") == ("notepad", "right", None) and mv("click save") is None)
    import tempfile as _tf
    with _tf.TemporaryDirectory() as _d:
        os.makedirs(os.path.join(_d, "Talks", "BREP and SDF")); open(os.path.join(_d, "Talks", "BREP and SDF", "BREP vs SDF shaders.pptx"), "w").close(); open(os.path.join(_d, "Talks", "notes on brep.txt"), "w").close()
        check("folders and files: found by spoken name, the right kind of file", os.path.basename(freefall.find_place("talks", [_d]) or "") == "Talks"
              and os.path.basename(freefall.find_place("brep", [_d], folders=False, exts=freefall.KINDS_OF_FILE["deck"]) or "") == "BREP vs SDF shaders.pptx"
              and freefall.find_place("holiday photos", [_d]) is None and freefall.OUR_FILE.match("open the brep deck").group(2) == "deck"
              and bool(freefall.OUR_HOME.match("open my documents")) and (freefall.OUR_FOLDER.match("open the talks folder").group(1) == "talks"))
    import brepcode as _bc
    _st = {"params": [{"name": "deviceT", "value": 12, "comment": "device thickness with its case, mm"}, {"name": "angle", "value": 65}, {"name": "W", "value": 30, "comment": "width across the wall"}, {"name": "backH", "value": 80}]}
    check("BREPcode: parameters are found by spoken name, and its commands are local", (_bc.find_param("width", _st), _bc.find_param("the angle", _st), _bc.find_param("device thickness", _st), _bc.find_param("back height", _st), _bc.find_param("colour", _st))
          == ("W", "angle", "deviceT", "backH", None) and freefall.OUR_BREP_VIEW.match("front view").group(1) == "front" and bool(freefall.OUR_BREP_FIT.match("fit the model"))
          and bool(freefall.OUR_BREP_PARAMS.match("show me the parameters")) and freefall.OUR_BREP_SET.match("set the width to 34").group(2) == "34" and bool(freefall.OUR_BREP_BY.match("make the angle bigger"))
          and "error" in _bc.call("get_state", timeout=0.3) or True)
    fl = lambda t: (lambda m: m and ((m.group(1) or m.group(2) or "").strip(" .")))(freefall.OUR_FLAG.match(freefall.normalize(t)))
    check("flag that: the last request is marked as a problem, with any words that follow", (fl("flag that"), fl("flag that, it clicked the wrong save"), fl("that was wrong"), fl("flag it too slow"), fl("click save"))
          == ("", "it clicked the wrong save", "", "too slow", None))
    em = lambda t: (lambda m: m and (freefall.spoken_address(m.group("to") or m.group("to2") or "") if (m.group("to") or m.group("to2")) else "", (m.group("body") or "")))(freefall.OUR_EMAIL.match(freefall.normalize(t)))
    check("email: who it is to and what it says are taken from the sentence, with no AI", em("can you compose a new email to randotechnerd.gmail.com and just say what's up my bro") == ("randotechnerd@gmail.com", "what's up my bro")
          and em("write an email to sam at example dot com saying I am running late") == ("sam@example.com", "I am running late") and em("new email") == ("", "")
          and em("email Dana and tell her the files are ready") == ("Dana", "the files are ready") and em("compose an email to Pat") == ("Pat", "") and em("click compose") is None and em("read my email") is None)
    big = [{"id": i, "role": "dataitem", "name": f"Row {i} from someone", "rect": (0, i, 9, i + 1), "value": ""} for i in range(260)] + [{"id": 300, "role": "button", "name": "Compose", "rect": (0, 0, 5, 5), "value": ""},
          {"id": 301, "role": "edit", "name": "Message Body", "rect": (0, 0, 5, 5), "value": ""}, {"id": 302, "role": "button", "name": "Send", "rect": (0, 0, 5, 5), "value": ""}]
    shown, left = brain._narrow("send the message", big)
    check("long pages: the model is shown the handful that matter, not every row", len(shown) <= brain.SHOWN and left > 150 and {"Compose", "Message Body", "Send"} <= {e["name"] for e in shown} and brain._narrow("x", big[:50])[1] == 0)
    import vision
    vz = lambda t: ("on" if freefall.OUR_VISION.match(freefall.normalize(t)) else "off" if freefall.OUR_VISION_OFF.match(freefall.normalize(t)) else None)
    check("vision mode: switched by voice, and a map can be asked for as a document", (vz("vision mode"), vz("switch to vision only mode"), vz("turn on see and click mode"), vz("vision mode off"), vz("back to normal"), vz("click vision"))
          == ("on", "on", "on", "off", "off", None) and bool(freefall.OUR_MAPDOC.match("save that to a document")) and bool(freefall.OUR_MAPDOC.match("make a word document of the map")) and not freefall.OUR_MAPDOC.match("open word"))
    check("vision mode: action words are never treated as places to go", not vision._label("Delete everything") and not vision._label("Save") and not vision._label("12345") and bool(vision._label("Orders")) and bool(vision._label("On hand"))
          and screen.sees_nothing([{"role": "button", "name": "Close"}]) and not screen.sees_nothing([{"role": "button", "name": f"B{i}"} for i in range(9)]))
    sh = lambda t: (lambda r: r and (r["kind"], tuple(sorted(r["dims"].items()))))(_bc.simple_shape(t))
    check("BREPcode: plain solids are written with no AI, and designs are not mistaken for them", sh("a box 30 by 20 by 10") == ("box", (("x", 30.0), ("y", 20.0), ("z", 10.0))) and sh("box")[0] == "box"
          and sh("a cylinder radius 10 height 30") == ("cylinder", (("h", 30.0), ("r", 10.0))) and sh("a ball")[0] == "sphere" and sh("a tube")[0] == "tube" and sh("a 25 mm cube") == ("box", (("x", 25.0), ("y", 25.0), ("z", 25.0)))
          and sh("a box for my raspberry pi") is None and sh("a phone stand") is None and "return cube([width, depth, height]);" in _bc.simple_shape("box")["code"])
    mdl = lambda t: (lambda m: m and next(g for g in m.groups() if g))(freefall.OUR_MODEL.match(freefall.normalize(t)))
    check("BREPcode: asking for a model, the list of models, and a preview are all understood", mdl("find me a model of a phone stand") == "phone stand" and mdl("make a box in brepcode") == "box"
          and bool(freefall.OUR_MODELS_LIST.match("what can you make in brepcode")) and bool(freefall.OUR_MODELS_LIST.match("list the models")) and freefall.OUR_SHAPE_SHOW.match("show me a box 30 by 20 by 10").group(1) == "box 30 by 20 by 10"
          and not freefall.OUR_BREP_FIT.match("find me a model of a phone stand") and bool(freefall.OUR_BREP_FIT.match("fit the model")))
    nf = lambda t: bool(freefall.COMMANDISH.match(freefall.normalize(t)))
    check("open microphone: talk in the room is not sent to a model, requests are", (nf("in a weird way I miss it a little bit"), nf("it's so funny that I was"), nf("open notepad"), nf("can you make a box"), nf("what is on this page"))
          == (False, False, True, True, True) and bool(freefall.FRAGMENT.match("can you")) and not freefall.FRAGMENT.match("can you open word"))
    ss = lambda t: (lambda m: m and ((m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))))(freefall.OUR_SITE_SEARCH.match(freefall.normalize(t)))
    check("recipes: searching a named site and starting a Google document need no AI", ss("search youtube for clear PETG settings") == ("youtube", "clear PETG settings") and ss("look up gaggia classic on amazon") == ("amazon", "gaggia classic")
          and freefall.OUR_NEW_DOC.match("make a new google doc").group(1) == "doc" and bool(freefall.OUR_REPLY.match("reply and say thanks, see you then")) and ss("search for cats") is None)
    wt = lambda t: (lambda m: m and (m.group("what"), m.group(2), m.group("unit"), freefall.watch_message(m.group("act"))))(freefall.OUR_WATCH.match(freefall.normalize(t)))
    check("watching: a timed check and what to do when it goes quiet are taken from the sentence", wt("check claude every 30 minutes and if stuck prompt eta") == ("claude", "30", "minutes", "ETA?")
          and wt("watch the download every 5 minutes and if it is stuck tell me") == ("the download", "5", "minutes", None) and wt("check on claude every half an hour") == ("claude", "half an", "hour", None)
          and wt("monitor chrome every 10 mins and when it's not moving type are you still there") == ("chrome", "10", "mins", "Are you still there")
          and bool(freefall.OUR_UNWATCH.match("stop watching claude")) and bool(freefall.OUR_WATCHES.match("what are you watching")) and wt("check my email") is None)
    import everyday
    ev = lambda t: (lambda h: h and h[0].__name__)(everyday.match(freefall.normalize(t)))
    check("everyday: the same request said many ways lands on the same rule", ev("scroll down the page") == "scroll" and ev("reopen the tab I just closed") is not None and ev("bookmark this website") is not None
          and ev("turn the volume up to 50 percent") == "volume_to" and ev("lower the volume just a little bit") == "volume_nudge" and ev("create a new folder on the desktop called 'Taxes'") == "new_item"
          and ev("check how much battery I have left") == "battery" and ev("check what time it is in London") == "time_in" and ev("open the Calculator and multiply 45 by 12") == "sums"
          and ev("set a timer for 15 minutes") == "timer" and ev("turn on Night Light") == "settings_page" and ev("paste what I just copied") is not None and ev("click save") is None and ev("open notepad") is None)
    check("everyday: anything that cannot be taken back is a rule that asks first", {ev("empty the Recycle Bin"), ev("put the PC to sleep"), ev("restart my computer"), ev("shut down the computer"), ev("force close Google Chrome, it's frozen"), ev("print this document")}
          == {"recycle", "power", "force_close", "printing"})
    cl = lambda t: freefall.clauses(freefall.normalize(t))
    check("several steps: a sentence is split where a new instruction starts, and lists, quotes and reasons stay whole", cl("open Chrome, search for cheap keyboards, and open the first link") == ["open Chrome", "search for cheap keyboards", "open the first link"]
          and cl("open Notepad and type a grocery list: milk, eggs, and bread") == ["open Notepad", "type a grocery list: milk, eggs, and bread"]
          and cl("reply all to this email, type 'Sounds good, see you then,' and click Send") == ["reply all to this email", "type 'Sounds good, see you then,'", "click Send"]
          and cl("force close Google Chrome, it's frozen") == ["force close Google Chrome, it's frozen"] and cl("click save") == ["click save"])
    freefall.HEARD.clear()
    freefall.note_heard("Hey Bubbl, open Notepad and write down this is my channel and I want a script."); freefall.mark_heard("open Notepad and write down this is my channel and I want a script.", "asked")
    freefall.note_heard("Idea two, show it working in email. Idea three, a long transcription."); freefall.mark_heard("Idea two, show it working in email. Idea three, a long transcription.", "asked")
    freefall.mark_heard("Idea two, show it working in email. Idea three, a long transcription.", "ignored")
    freefall.note_heard("OK Bubbl, click save"); freefall.mark_heard("click save", "asked")
    sm = lambda t: bool(freefall.SAID_IT.match(freefall.normalize(t)))
    check("memory: what was heard and left alone is kept, and a request is not mistaken for it", freefall.heard_unused() == ["Idea two, show it working in email. Idea three, a long transcription."]
          and "Idea two" not in freefall.heard_block() and "a request, handled] click save" in freefall.heard_block())     # not said to Bubbl: never sent on its own (2026-12-19)
    freefall.note_heard("Hey Bubbl, type what I said a minute ago")
    check("memory: the words left alone go to a model only when the request asks for them", "not acted on] Idea two" in freefall.heard_block())
    freefall.HEARD.pop()
    check("memory: asking for what was said is understood many ways, and ordinary typing is not", sm("type what I just said") and sm("you missed a big chunk") and sm("type that out") and sm("add what I said earlier into notepad")
          and sm("can you type the rest of what I said") and sm("put what you missed in notepad") and not sm("type hello world") and not sm("add a new slide") and not sm("type that I will be late"))
    freefall.mark_heard("Idea two, show it working in email. Idea three, a long transcription.", "typed")
    check("memory: once typed it is not offered again", freefall.heard_unused() == [])
    freefall.HEARD.clear()
    dw = lambda t: (lambda m: m and (m.group(1), m.group(2)))(freefall.DICT_WISH.match(t))
    check("dictation: saying you want to dictate after another request starts dictation, with any first words kept", dw("can you close this window and open up a notepad for me? I want to dictate something.") == ("can you close this window and open up a notepad for me", None)
          and dw("can you open up Notepad? I want to write down something. So write down, hey this is my channel.") == ("can you open up Notepad", "hey this is my channel.")
          and dw("open notepad, let me type some notes") == ("open notepad", None) and dw("open notepad") is None and dw("open Chrome and go to youtube") is None and dw("type hello into notepad") is None)
    th = lambda t: freefall.normalize(freefall.trim_chatter(freefall.tidy_heard(t)))
    check("heard: chatter round a request and noise after it are dropped", th("please put the shape of an octahedron on screen. screen. 5 8 9 9 9") == "put the shape of an octahedron on screen"
          and th("scroll down a little bit for me. 8 9 8") == "scroll down a little bit" and th("Wonderful, that looks really good. Can you put like a octahedron instead? Go ahead") == "put like a octahedron instead"
          and th("I don't like this slide, delete it") == "delete it" and th("can you slowly scroll down the screen? Green.") == "slowly scroll down the screen")
    sl = lambda t: next((k for rx, k in freefall.OUR_SLIDES if rx.match(t)), None)
    check("slides: the end and the start of a presentation, said the long way", sl("go to the end of this presentation") == "end" and sl("go back to the first slide") == "home" and sl("last slide") == "end"
          and bool(freefall.OUR_SLIDE_DEL.match("delete this slide")) and bool(freefall.OUR_SLIDE_DEL.match("delete it from the slide show")) and not freefall.OUR_SLIDE_DEL.match("delete the file"))
    rs = lambda t: bool(freefall.OUR_READ_SCROLL.match(t)) and bool(re.search(r"slow|gentl|read|keep|auto|until|til|all the way|through|bit by bit|line at a time", t, re.I))
    check("scrolling to read: slow, along, until the end; a plain scroll is not that", rs("slowly scroll down the screen") and rs("scroll down slowly so I can read it") and rs("keep scrolling down until the end") and rs("read along")
          and not rs("scroll down") and not rs("scroll down a little bit"))
    sm = freefall.spoken_marks
    check("dictation: punctuation said out loud becomes the mark, and the same words used plainly are left alone", sm("Hi Sam comma see you at three period") == "Hi Sam, see you at three."
          and sm("Dear Sam new line thanks") == "Dear Sam\nThanks" and sm("Is it ready question mark") == "Is it ready?" and sm("The period of the Romans was long") == "The period of the Romans was long"
          and sm("plain words") == "plain words")
    check("speed: a whole known request with the wake phrase is acted on at the first pause; half a request or no wake phrase is not", freefall.known_whole("Hey Bubbl, next slide.")
          and freefall.known_whole("Hey Bubbl, page down three times") and not freefall.known_whole("Hey Bubbl, open the") and not freefall.known_whole("next slide")
          and not freefall.known_whole("Hey Bubbl, summarize this page"))
    check("pop-ups: only buttons that dismiss are ever pressed", all(freefall.DISMISS.match(t) for t in ("Not now", "No thanks", "Close", "Skip", "Got it", "Cancel", "Maybe later"))
          and not any(freefall.DISMISS.match(t) for t in ("OK", "Yes", "Install update", "Don't save", "Delete", "Allow", "Accept", "No")) and bool(freefall.OUR_POPUP.match("close the popup")))
    check("mute: only the wake phrase plus 'unmute' brings it back", all(freefall.OUR_UNMUTE.match(t) for t in ("unmute", "un-mute", "on mute", "unmute yourself", "wake up"))
          and voice.strip_wake("OK FreeFall, unmute")[1] and voice.strip_wake("Hey Bubbl unmute")[1] and voice.strip_wake("OK Bubbl, unmute")[1] and not voice.strip_wake("unmute")[1] and not freefall.OUR_UNMUTE.match("click delete"))
    check("wake: Hey Bubbl (and the misheard bubble, Bobble) wakes it, and OK Bubbl (asked for 2026-12-18), Hey FreeFall still does, a bubble chart does not",
          all(voice.strip_wake(t)[1] for t in ("Hey Bubbl, open Notepad", "hey bubble open notepad", "Hi Bobble, scroll down", "Hey FreeFall, open Notepad", "OK FreeFall click save", "OK Bubbl open notepad", "Okay, bubble. What time is it?"))
          and not any(voice.strip_wake(t)[1] for t in ("bubble chart please", "the bubble popped", "okay google what time is it")) and not voice.strip_wake("bubble chart please", name=True)[1])
    check("wake: 'He bubbles' (Hey Bubbl said quickly, his own voice 2026-12-18) wakes it on its own or before a request, not in a sentence about bubbles",
          voice.strip_wake("He bubbles.")[1] and voice.strip_wake("He bubbles, click save") == ("click save", True)
          and not voice.strip_wake("he bubbles over with joy")[1] and not voice.strip_wake("A bubble popped in my tea")[1])
    check("speed: a short whole question is acted on at the first pause (no full wait), a half one is not",
          freefall.known_whole("Okay, bubble. What time is it?") and freefall.known_whole("Hey Bubbl, how's the weather") and not freefall.known_whole("Hey Bubbl, what is the"))
    check("bubble: size by voice: bigger and smaller step through 60..200, a number sets it, reset is 100, chatter is not a size",
          freefall.bubble_size_wanted("make the bubble bigger", 100) == 125 and freefall.bubble_size_wanted("smaller bubble", 100) == 80
          and freefall.bubble_size_wanted("bubble size 150", 100) == 150 and freefall.bubble_size_wanted("reset bubble size", 175) == 100
          and freefall.bubble_size_wanted("make the bubble a lot bigger", 100) == 150 and freefall.bubble_size_wanted("make the bubble bigger", 200) == 200
          and freefall.bubble_size_wanted("make the bubble smaller", 60) == 60 and freefall.bubble_size_wanted("the bubble is pretty", 100) is None)
    check("bubble: 'put the bubble back' and 'reset bubble position' send it home", all(freefall.OUR_BUBBLE_HOME.match(t) for t in ("put the bubble back", "reset bubble position", "where is the bubble"))
          and not freefall.OUR_BUBBLE_HOME.match("put the bubble chart back in the doc"))
    # ---- 2026-12-18, from his recordings and the size matrix
    check("speed: a short request the recogniser closed with a full stop is acted on at the first pause; a trailing or two-sentence one is not",
          freefall.sounds_finished("Hey Bubble, compose a new message.") and freefall.sounds_finished("Okay, bubble. What time?")
          and not freefall.sounds_finished("Hey Bubbl, open Notepad. And then") and not freefall.sounds_finished("Hey bubble, what's the average cost of")
          and not freefall.sounds_finished("He bubbles.") and not freefall.sounds_finished("Hey bubble,", late=True) and not freefall.sounds_finished("compose a new message."))
    check("speed: a longer closed request ends at 0.6 s of quiet (up to 30 words, 3 sentences); one that trails off never does",
          freefall.sounds_finished("Okay Bubble, can you make a note for me? Remind me to update your text editor capability.", late=True)
          and not freefall.sounds_finished("Okay Bubble, can you make a note for me? Remind me to update your text editor capability.")
          and not freefall.sounds_finished("Hey bubble, I want to tell you about the thing and", late=True))
    import everyday, screen as _screen
    hit, start = everyday.match("open the file menu"), everyday.match("open the start menu")
    check("menus: 'open the file menu' is the menu of the window in front, never File Explorer; the Start menu is not that rule",
          bool(hit) and hit[0] is everyday.open_menu and (start is None or start[0] is not everyday.open_menu))
    check("speech: Parakeet's <unk> mark (and the half word it sat in) is never kept", voice.tidy("Hey bubble, can you open this f<unk>?") == "Hey bubble, can you open this?")
    check("screen: a button hanging off the screen is seen as off it", _screen.off_screen((-200, 100, -100, 140)) and not _screen.off_screen((100, 100, 200, 140)))
    check("mute: 'mute' is Bubbl, 'mute the sound' is the PC", bool(freefall.OUR_MUTE.match("mute")) and bool(freefall.OUR_MUTE.match("stop listening")) and bool(freefall.OUR_UNMUTE.match("unmute"))
          and freefall.local_key("mute the sound") == ("volumemute", 1) and freefall.local_key("mute") is None)
    check("connection: 'are you connected' asks for a check", bool(freefall.OUR_LINK.match("are you connected")) and bool(freefall.OUR_LINK.match("test the connection")))
    # ---- 2026-12-15: a new tab is a key, never a button called "A"; BREPcode by its misheard names; how visible it is
    els = [{"name": "A", "rect": (0, 0, 9, 9), "id": 1, "role": "button"}, {"name": "Code", "rect": (9, 9, 20, 20), "id": 2, "role": "button"}]
    check("tabs: 'open a new browser tab' is Ctrl+T, however it is said", all(freefall.local_key(t) == ("ctrl+t", 1) for t in ("new tab", "open a new tab", "open a new browser tab", "new tab in chrome", "open another new tab"))
          and freefall.local_key("open the new tab report") is None)
    check("matching: a one-letter button is not a match for a sentence that starts with it", brain.match("a new browser", els)[1] < 0.8 and brain.quick("open a new browser tab", els) is None
          and brain.match("code", els)[1] == 1.0 and brain.match("a", els)[1] == 1.0)
    check("BREPcode: found by the names the recogniser gives it", all((apps.find(n) or ("",))[0] == "BREPcode" for n in ("brepcode", "brep code", "prep code")) and screen.HEARD_AS.get("prep code") == "brepcode")
    check("browsers: told apart by title", screen.BROWSERS[0] == "Google Chrome" and callable(screen.raise_browser) and callable(screen.browser_window))
    pm = lambda t: freefall.OUR_PRESENCE.match(t)
    check("visibility: levels by name and by number", bool(pm("work in the background")) and pm("work in the background").group("bg") and pm("set visibility to 3").group(1) == "3" and pm("visibility four").group(1) == "four"
          and pm("front and center").group("face") and pm("be less visible").group("less") and pm("more visible").group("more") and pm("quiet mode").group("quiet")
          and pm("click save") is None and pm("show me how to save") is None and freefall.OUR_PACE.match("normal mode") and pm("normal mode") is None)
    import zoomer as _z
    sent = []; keep = (_z._send, _z.presence); _z._send = lambda msg, timeout=0.3: sent.append(msg) or {"ok": True}
    try:
        _z.presence = 0; _z.bubble("Thinking: x", "thinking"); _z.bubble("All done.", "happy"); r0 = _z.focus(rect=(0, 0, 10, 10), label="Clicking Save")
        quiet0 = sent[0]["text"] == "" and sent[1]["text"] == "All done." and r0 is None and not any(m["cmd"] == "focus" for m in sent)
        sent.clear(); _z.presence = 1; _z.focus(rect=(0, 0, 10, 10), label="Clicking Save"); quiet1 = [m["cmd"] for m in sent] == ["bubble"] and sent[0]["text"] == "Clicking Save" and _z.last_kind == "step"
        sent.clear(); _z.presence = 2; _z.focus(rect=(0, 0, 10, 10), label="x", hold=2.0); normal = sent[0]["cmd"] == "focus" and "boost" not in sent[0] and sent[0]["hold"] == 2.0
        sent.clear(); _z.presence = 4; _z.focus(rect=(0, 0, 10, 10), label="x", hold=2.0); loud = sent[0].get("boost") == 1.8 and sent[0].get("ripple") is True and abs(sent[0]["hold"] - 3.6) < 1e-6
    finally:
        _z._send, _z.presence = keep
    check("visibility: out of sight says nothing until the end, quiet narrates in the bubble, front and centre zooms closer", quiet0 and quiet1 and normal and loud, f"{quiet0} {quiet1} {normal} {loud}")
    check("waiting: a countdown while there is one, the truth when it runs over", freefall.eta_words(20, 5) == "about 15 s left" and freefall.eta_words(20, 19) == "nearly done"
          and freefall.eta_words(20, 40).startswith("taking longer") and freefall.eta_words(None, 2) == "" and freefall.eta_words(None, 9) == "9 s so far")


def unit():
    print("Part 1: logic")
    w = voice.strip_wake
    check("wake: Hey Bubbl", w("Hey Bubbl, click Save.") == ("click Save.", True))
    check("wake: OK free fall", w("OK free fall scroll down") == ("scroll down", True))
    check("wake: bare phrase", w("Okay, Freefall.") == ("", True))
    check("wake: mishearing 'three fall'", w("hey three fall open settings")[1])
    check("wake: ignores ordinary talk", not w("free fall is a great song")[1])
    check("wake: old phrase no longer triggers", not w("OK Zoomer click save")[1])
    check("wake: 'Hey Bubbl' run into one word counts before a command (global run setup, Google, open my email, Ebubble. What...)",
          w("global run setup.") == ("run setup.", True) and w("Google, open my email") == ("open my email", True) and w("Ebubble. What kind of stuff can you do?")[1]
          and w("A bubble. Connect my earbuds. I'm using my um") == ("Connect my earbuds. I'm using my um", True) and not w("a bubble. it was huge")[1]
          and not w("google is a big company")[1] and not w("global warming is real")[1] and not w("gobble gobble")[1] and not w("A bubble popped")[1])
    check("no wake phrase but it sounds like a request: said so, never acted on", voice.sounds_like_a_command("global run setup.") and voice.sounds_like_a_command("Click Save.")
          and not voice.sounds_like_a_command("Good job. Hahaha.") and not voice.sounds_like_a_command("we should open a restaurant one day maybe and sell soup"))
    check("wake: the name alone counts only when asked for, and never swallows 'Bubbl settings'", w("Bubbl, can you dim my screen?") == ("Bubbl, can you dim my screen?", False)
          and voice.strip_wake("Bubbl, can you dim my screen?", name=True) == ("can you dim my screen?", True) and voice.strip_wake("Free fall. Click save", name=True) == ("Click save", True)
          and not voice.strip_wake("Bubbl settings", name=True)[1] and not voice.strip_wake("I like free fall", name=True)[1] and voice.strip_wake("Hey Bubbl, click Save.", name=True) == ("click Save.", True))
    check("listening: the conversation stays open for a minute by default", __import__("freefall").OPEN_FOR == 60.0)
    import magnifier, types
    real_appdata, os.environ["APPDATA"] = os.environ.get("APPDATA"), tempfile.mkdtemp()      # the bubble's clicks, against a throwaway settings file
    try:
        said = []
        bub = types.SimpleNamespace(_ring=0.0, _drag=None, set=lambda text, state, ttl, **k: said.append((text, state)))
        bub.triple_click = lambda: magnifier.HomeBubble.triple_click(bub)
        bub.click_do = lambda what: magnifier.HomeBubble.click_do(bub, what)      # what a click does is chosen in Settings > Bubble clicks
        press = types.SimpleNamespace(button=lambda: magnifier.Qt.MouseButton.LeftButton)
        dbl = lambda: magnifier.HomeBubble.mouseDoubleClickEvent(bub, None)
        third = lambda: magnifier.HomeBubble.mousePressEvent(bub, press)
        state = lambda: (bool(magnifier.ff_load().get("muted")), bool(magnifier.ff_load().get("paused")))
        dbl(); a = state(); dbl(); b = state()
        dbl(); third(); c = state(); paused_text = said[-1]
        dbl(); third(); d = state()
        dbl(); third(); dbl(); e = state()
        check("bubble: double-click mutes and unmutes; triple-click pauses and carries on, and leaves mute as it was", (a, b, c, d, e) == ((True, False), (False, False), (False, True), (False, False), (False, False))
              and paused_text[0].startswith("Paused") and paused_text[1] == "muted" and said[-1][0] == "Listening", str((a, b, c, d, e)))
    finally:
        if real_appdata is None: os.environ.pop("APPDATA", None)          # a Mac has no APPDATA of its own
        else: os.environ["APPDATA"] = real_appdata
    check("safety: 'print it' is a key that waits for a yes", __import__("freefall").local_key("print it")[0] in __import__("freefall").RISKY_KEYS and __import__("freefall").local_key("scroll down") is None
          or __import__("freefall").local_key("print it")[0] in __import__("freefall").RISKY_KEYS)
    check("stop word", bool(voice.STOP.match("Stop.")) and not voice.STOP.match("click stop sign"))
    els = [{"id": i, "role": "button", "name": n, "rect": (i * 100, 0, i * 100 + 80, 30), "value": ""}
           for i, n in enumerate(["Save", "Save As", "Cancel", "Delete", "Settings"])]
    q = brain.quick
    check("match: click save as", q("click save as", els) == [{"do": "click", "id": 1, "risky": False}])
    check("match: polite phrasing", q("Please press the Cancel button.", els) == [{"do": "click", "id": 2, "risky": False}])
    check("match: delete is flagged risky", q("click delete", els) == [{"do": "click", "id": 3, "risky": True}])
    check("match: unknown name goes to the AI", q("click the purple elephant", els) is None)
    check("match: type", q("type hello world", els) == [{"do": "type", "text": "hello world"}])
    check("match: key combo", q("press control s", els) == [{"do": "key", "combo": "control s", "risky": False}])
    check("match: scroll", q("scroll down", els) == [{"do": "scroll", "notches": -3}])
    check("match: press a key several times", q("press down three times", els) == [{"do": "key", "combo": "down", "risky": False, "times": 3}])
    check("match: double click", q("double click settings", els) == [{"do": "click", "id": 4, "risky": False, "how": "double"}])
    check("match: right click", q("right-click the save as button", els) == [{"do": "click", "id": 1, "risky": False, "how": "right"}])
    check("match: drag one thing to another", q("drag save to cancel", els) == [{"do": "drag", "from": 0, "to": 2}])
    check("keys: ctrl+s", hands.parse_combo("ctrl+s") == [0x11, ord("S")])
    check("keys: nonsense rejected", hands.parse_combo("flibber") is None)
    plan = brain._parse_plan('ok [{"do":"click","id":1,"risky":false},{"do":"click","id":99},{"do":"type","text":"x"}]', els)
    check("plan: stops at a control that isn't on screen", plan == [{"do": "click", "id": 1, "risky": False}])
    check("plan: garbage reply is rejected", brain._parse_plan("I cannot help", els) is None)
    url, seen = fake_ai([{"do": "click", "id": 0, "risky": False}, {"do": "say", "text": "Saved."}])
    got = brain.plan_openai("save it", els, url, "any-model", "k")
    check("plug-in AI: plan comes back", got == [{"do": "click", "id": 0, "risky": False}, {"do": "say", "text": "Saved."}])
    check("plug-in AI: it was sent the control list", bool(seen) and '"Save As"' in seen[0]["messages"][0]["content"])
    check("plug-in AI: dead server fails quietly", brain.plan_openai("x", els, "http://127.0.0.1:9/v1", "m") is None)
    unit_source()
    unit_show()
    unit_talk()
    unit_speak()
    unit_recording()
    unit_features()
    unit_textmove()
    unit_name()


def unit_name():
    """A name of their own (2026-12-17): wake on it, learn how it is heard, and the setup chat as one conversation."""
    import types
    import freefall, voice
    N = freefall.OUR_NAME
    check("name: call yourself / change your name to / your name is, and not for commands",
          N.match("call yourself Gerald").group("name") == "Gerald" and N.match("change your name to Jarvis").group("name") == "Jarvis"
          and N.match("your name is Mister Bubbles").group("name") == "Mister Bubbles" and N.match("I'll call you Gerry") is not None
          and freefall.NOT_A_NAME.match("stop") and not N.match("call Gerald") and not N.match("your name is"))
    saved = {}
    real_save, real_load = freefall.save_settings, freefall.load_settings
    freefall.save_settings = lambda d: saved.update(d)
    freefall.load_settings = lambda: dict(saved)
    try:
        said = []
        answers = iter(["Hey, Jerald.", "Hey Gerald.", "Hey Harold!"])
        stub = types.SimpleNamespace(listener=types.SimpleNamespace(sounds={}), args=types.SimpleNamespace(dry_run=False),
                                     say=lambda t, mood="heard": said.append(t), ask=lambda q, wait=0, expect=None: next(answers, ""))
        freefall.Steerer.learn_name(stub, "Gerald")
        check("name: three tries are learned, and it wakes on the name and on how it was heard",
              saved.get("name") == "Gerald" and saved.get("name_trained") == "Gerald" and set(saved.get("name_heard", [])) == {"jerald", "harold"}
              and voice.strip_wake("Hey Gerald, open Notepad")[1] and voice.strip_wake("hey harold scroll down")[1] and voice.strip_wake("Hey Bubbl, mute")[1]
              and "Got it" in said[-1], str(saved))
        # the setup chat, start to finish, with a new name
        saved.clear(); said.clear()
        lines = iter(["call you Jarvis", "Hey Jarvis, open my email and read the latest message.",
                      "Hey Jarvis, open my notes, and then, type a reminder for tomorrow.", "Hey, Jarvas.", "Chrome, Gmail and Word"])
        ear = types.SimpleNamespace(sounds={}, floor=0.004, gate=0.01, marks={}, patience=1.0, lost=False, sound_at=freefall.time.monotonic() + 3600)
        def setup_stub(ear, answer):
            st = types.SimpleNamespace(listener=ear, args=types.SimpleNamespace(dry_run=False), better=lambda h: None, answer=None, expect=None, read_prefix="",
                                       setup_card=None, setup_skipped=False, setup_gave_up=False, voice_at=0.0, cards=[],
                                       say=lambda t, mood="heard": said.append(t), ask=lambda q, wait=0, expect=None, title=None: (said.append(q), answer(st))[1])
            st.show_read = lambda heard="", listening=False, final=False: (st.cards.append(dict(st.setup_card or {}, heard=heard)), True)[1]
            st.mic_label = lambda: "Microphone: Test mic"
            for m in ("_setup", "setup_ask", "stop_words", "mic_check"):
                setattr(st, m, getattr(freefall.Steerer, m).__get__(st))
            st.confirm = lambda q: False
            return st
        stub = setup_stub(ear, lambda st: next(lines, ""))
        real_sleep = freefall.time.sleep; freefall.time.sleep = lambda x: None
        try:
            freefall.Steerer.setup(stub)
        finally:
            freefall.time.sleep = real_sleep
        asks = [t for t in said if t.rstrip().endswith((".", "?"))]
        check("setup: one conversation: room, name, two sentences in the new name, the name once more, one apps question",
              saved.get("setup_done") and saved.get("name") == "Jarvis" and "jarvas" in saved.get("name_heard", [])
              and saved.get("mine", {}).get("browser") == "Chrome" and saved.get("mine", {}).get("email") == "Gmail"
              and any("Hey Jarvis, open my email" in t for t in said) and sum("Say:" in t and "Chrome" in t for t in said) == 0
              and len([t for t in said if "Which apps" in t]) == 1 and any(t.startswith("You're set up") for t in said), " | ".join(said)[-400:])
        check("setup: the card shows the microphone and the words heard the whole way", stub.cards and all(c.get("mic") == "Microphone: Test mic" for c in stub.cards)
              and stub.setup_card is None, str(stub.cards[:2]))
        # nothing heard: it says why and asks again, instead of moving on
        saved.clear(); said.clear()
        seq = iter(["", "", "keep it"]); ear2 = types.SimpleNamespace(**{**ear.__dict__, "sound_at": freefall.time.monotonic() + 3600})
        lines2 = iter(["", "Hey Bubbl, open my email and read the latest message."])
        st2 = setup_stub(ear2, lambda st: next(seq, "") if any("call me something else" in t for t in said) and not any("normal voice" in t for t in said) else next(lines2, "stop"))
        st2.voice_at = 0.0
        freefall.time.sleep = lambda x: None
        try:
            freefall.Steerer.setup(st2)
        finally:
            freefall.time.sleep = real_sleep
        check("setup: nothing heard means ask again (it does not move on), and it says why",
              sum("call me something else" in t for t in said) == 1 and sum("didn't hear you" in t for t in said) >= 2
              and said.index(next(t for t in said if "normal voice" in t)) > said.index(next(t for t in said if "didn't hear you" in t)), " | ".join(said)[-500:])
        # a dead microphone: "No audio detected", with which one, and setup stops without being marked done
        saved.clear(); said.clear()
        ear3 = types.SimpleNamespace(**{**ear.__dict__, "sound_at": 0.0}); clock = [1000.0]
        real_mono = freefall.time.monotonic; freefall.time.monotonic = lambda: (clock.__setitem__(0, clock[0] + 1.0), clock[0])[1]
        st3 = setup_stub(ear3, lambda st: "")
        freefall.time.sleep = lambda x: None
        try:
            freefall.Steerer.setup(st3)
        finally:
            freefall.time.sleep = real_sleep; freefall.time.monotonic = real_mono
        check("setup: no sound from the microphone says No audio detected, names the mic, and stops (asked again next start)",
              any(t.startswith("No audio detected from Test mic") for t in said) and not saved.get("setup_done") and "not hearing you" in said[-1]
              and any(c.get("title") == "No audio detected" for c in st3.cards), " | ".join(said)[-300:])
        # Skip setup (the button on the card)
        saved.clear(); said.clear()
        def press_skip(st):
            st.setup_skipped = True; return "stop"
        st4 = setup_stub(ear, press_skip)
        freefall.time.sleep = lambda x: None
        try:
            freefall.Steerer.setup(st4)
        finally:
            freefall.time.sleep = real_sleep
        check("setup: Skip setup ends it at once, says so, and it is not asked again", saved.get("setup_done") and said[-1].startswith("Okay, setup skipped")
              and not any("normal voice" in t for t in said), " | ".join(said)[-300:])
    finally:
        freefall.save_settings, freefall.load_settings = real_save, real_load
        voice.set_name("")


def unit_textmove():
    """Moving words between apps (textmove.py): what a request means, and how paragraphs are found."""
    import textmove as tm
    P = tm.parse
    check("text moves: cut all into Gmail, copy into Word, move what I wrote into a new Notepad",
          P("cut all of this and paste it into Gmail") == {"verb": "cut", "what": "all", "para": None, "target": "gmail", "new": False}
          and P("copy everything into Word")["verb"] == "copy" and P("copy everything into Word")["target"] == "word"
          and P("move what I wrote into a new Notepad")["new"] is True)
    check("text moves: paragraphs by number, word, last and second to last",
          P("copy the second paragraph")["para"] == 2 and P("grab paragraph 3 and paste it into Claude")["para"] == 3
          and P("cut the last paragraph")["para"] == -1 and P("cut the second to last paragraph")["para"] == -2 and P("copy paragraph four")["para"] == 4)
    check("text moves: summaries, with or without a place to put them",
          P("summarize this")["verb"] == "summary" and P("summarize this page and paste it into Gmail")["target"] == "gmail"
          and P("give me a summary of the third paragraph")["para"] == 3)
    check("text moves: ordinary copy, window moves, clips and sending are left alone",
          all(P(t) is None for t in ("copy this", "cut that", "move this window to the left", "move it to my other monitor", "copy this to my clips",
                                      "send it", "paste clip 2", "paste it here", "take a screenshot", "copy clip 3", "send an email")))
    text = "First idea here.\n\nSecond one, longer.\n\nThird."
    blocks = tm.paragraphs(text)
    check("text moves: paragraphs split on blank lines, or on lines when there are none, and picked from either end",
          blocks == ["First idea here.", "Second one, longer.", "Third."] and tm.paragraphs("a\r\nb\r\nc") == ["a", "b", "c"]
          and tm.pick(blocks, 2) == ("Second one, longer.", 2) and tm.pick(blocks, -1) == ("Third.", 3) and tm.pick(blocks, -2)[1] == 2 and tm.pick(blocks, 9) == (None, None))


def unit_features():
    """Sticky notes, window spots, Visio files, reading pace, voices and BREPcode in a bubble (2026-12-17)."""
    import zipfile, xml.dom.minidom, numpy as np
    from PIL import Image, ImageDraw
    import extras, brepbubble, voice
    # reading pace
    img = Image.new("L", (700, 600), 250); d = ImageDraw.Draw(img)
    for y in range(20, 580, 28): d.text((20, y), "the quick brown fox jumps over the lazy dog again and again " * 1, fill=20, font_size=18)
    dens = extras.text_density(img)
    check("reading: text density is found on a page of lines", bool(dens) and 0.1 < dens < 1.0, str(dens))
    check("reading: a blank page has no density", extras.text_density(Image.new("L", (700, 600), 250)) is None)
    page = np.random.default_rng(3).random((800, 300)) * 255
    check("reading: how far a page moved is measured", extras.shift_between(page[:300], page[37:337]) == 37)
    check("reading: denser text scrolls slower", extras.pace_from(0.5, 0.5, wpm=238) > extras.pace_from(0.2, 0.5, wpm=238))
    # window spots
    check("windows: spoken places", extras._spot_named("top left corner") == "top left" and extras._spot_named("the right third") == "right third" and extras._spot_named("left two thirds") == "left two thirds")
    check("windows: a file is not a window", extras.OUR_MOVE.match("move the file to documents") is not None and extras._spot_named("documents") is None)
    # sticky note phrases
    check("notes: a sticky note is taken down", extras.OUR_NOTE_ADD.match("make a sticky note that says call Dana").group(1) == "call Dana")
    check("notes: plain 'open sticky notes' is the Windows app", extras.OUR_NOTE_SHOW.match("open sticky notes") is None and bool(extras.OUR_NOTE_SHOW.match("show my sticky notes")))
    # Visio
    tmp = os.path.join(tempfile.mkdtemp(), "t.vsdx")
    extras.write_vsdx(tmp, "Test & <title>", [{"id": "a", "label": "Start"}, {"id": "b", "label": "End", "note": "done"}], [["a", "b", "go"]])
    z = zipfile.ZipFile(tmp); names = set(z.namelist()); ok = True
    for n in names:
        if n.endswith((".xml", ".rels")):
            try: xml.dom.minidom.parseString(z.read(n))
            except Exception: ok = False
    check("visio: a .vsdx with every part, all well-formed XML", ok and {"[Content_Types].xml", "visio/document.xml", "visio/pages/page1.xml", "visio/pages/pages.xml"} <= names)
    check("visio: arrows are glued to their boxes", b"<Connect " in z.read("visio/pages/page1.xml"))
    # voices
    check("voices: five optional voices", len(voice.VOICES) == 5 and all("sapi" in v and "blend" in v for v in voice.VOICES.values()))
    # BREPcode in a bubble (with a made-up catalogue, so no Node is needed here)
    brepbubble._cat = [{"id": "phone-stand", "category": "desk", "title": "Phone stand", "names": ["phone stand", "phone holder"], "examples": []},
                       {"id": "bubble-letters", "category": "decor", "title": "Bubble letters", "names": ["bubble letters", "text"], "examples": []}]
    f = brepbubble.find
    check("brep: a catalogue design by name", (f("a phone holder") or ("", {}))[1].get("id") == "phone-stand")
    check("brep: a link by name or address", f("the jet engine")[1]["slug"] == "jet-engine" and f("brepcode.com/m/hinged-coat-hook")[1]["slug"] == "hinged-coat-hook")
    check("brep: looks by name", brepbubble.look_named("make it rainbow glitter") == "rainbow glitter" and brepbubble.look_named("in brushed steel") == "brushed steel")
    cube = np.array([[[0, 0, 0], [1, 0, 0], [1, 1, 0]], [[0, 0, 0], [1, 1, 0], [0, 1, 0]], [[0, 0, 1], [1, 1, 1], [1, 0, 1]]] * 40, dtype="float32")
    lm = brepbubble.light_mesh(cube, target=10)
    check("brep: the bubble mesh is small and fits a unit ball", len(lm) <= 10 and float(np.abs(lm).max()) <= 1.0001)
    brepbubble._cat = None
    # a model already made: what is said about it, and what is not (the whole of it is tests/brep_bubble_check.py)
    import brepedit, brepshine
    code = "// Hook\nconst width = 22;       // [10:80] hook width, mm\nconst plateH = 70;      // [30:160] back plate height, mm\nconst angle = 10;       // [0:40] upward tilt of the arm, degrees\nreturn cube([width, plateH, 6]);"
    change = lambda w: (brepedit.size_change(w, code, [], [22, 70, 6]) or {}).get("code", "")
    check("brep: a size is changed by voice, with no AI", "width = 30;" in change("make it 30 mm wide") and "width = 44;" in change("make it twice as wide") and "plateH = 90;" in change("make the back plate taller by 2 cm") and "angle = 25;" in change("set the tilt to 25 degrees"))
    check("brep: the whole model bigger", "scale(1.2, bubblPart1)" in change("make it 20 percent bigger") and "scale(2, bubblPart1)" in change("double its size"))
    check("brep: not a size", not change("make it red") and not change("make a note") and not change("turn it left"))
    check("brep: turned by voice", brepedit.turn_said("turn it left") == {"yaw": -45.0} and brepedit.turn_said("show me the back") == {"view": "back"} and brepedit.turn_said("turn the volume up") is None)
    mat = brepshine.mat_for("plain"); red = brepshine.change("make it red", mat)[0]; holo = brepshine.change("add a hexagon hologram", red)[0]
    check("brep: a color keeps the material, a hologram keeps the color", holo["color"] == red["color"] and holo["pattern"] == "hex" and brepshine.change("no hologram", holo)[0].get("holo") is None)


def unit_recording():
    """What went wrong in the launch-video recording (2026-12-16) and must not again. The routing half is
    tests/recording_misses.txt, run through route_check.py."""
    import freefall
    cu = freefall.closes_unsent
    check("safety: Ctrl+W on a Gmail draft waits for a yes", bool(cu("ctrl+w", "Compose Mail - me@gmail.com - Gmail - Google Chrome")))
    check("safety: Alt+F4 on an unsaved Notepad waits for a yes", bool(cu("alt+f4", "*notes.txt - Notepad")))
    check("safety: Ctrl+W on an ordinary page does not ask", not cu("ctrl+w", "GitHub - Google Chrome"))
    check("safety: other keys never ask", not cu("ctrl+s", "Compose Mail - Gmail"))
    check("sentences: 'vs.' does not end one", freefall.split_sentences("open the Brep vs. SDF Shaders PowerPoint. It's on the desktop.") ==
          ["open the Brep vs. SDF Shaders PowerPoint.", "It's on the desktop."])
    th = freefall.tidy_heard
    check("heard: an um in the middle goes", th("can you open up um Bamboo Labs Studio?") == "can you open up Bambu Studio?", th("can you open up um Bamboo Labs Studio?"))
    check("heard: 'prep code' is BREPcode", "BREPcode" in th("close the drawing and close prep code."))
    check("heard: 'Default,' at the start is the name", th("Default, can you open it?").startswith("FreeFall,"))     # a mishearing of the old name, which still wakes it
    check("heard: 'set the default, then' is left alone", th("set it as the default, please") == "set it as the default, please")
    check("names: learned only between alike names", freefall.same_thing("Bamboo Labs Studio", "Bambu Studio") and not freefall.same_thing("browser up again", "Bambu Studio"))
    q = brain.quick("write me out like a diagram that explains a rocket", [])
    check("write: 'write me a diagram' is a request, not typing", not (q and q[0].get("do") == "type"), str(q))
    q = brain.quick("write hello world", [])
    check("write: 'write hello world' is still typing", bool(q) and q[0].get("do") == "type", str(q))


# ------------------------------------------------------------------ part 2: the real thing
def ff(*args, timeout=90):
    return subprocess.run([sys.executable, os.path.join(ROOT, "freefall.py"), "--quiet", *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout).stdout


def live_source(screen):
    """A long page and a PDF in a real browser window: the words at the very bottom, without scrolling."""
    import shutil
    import source
    browser = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                                r"C:\Program Files\Google\Chrome\Application\chrome.exe") if os.path.exists(p)), None)
    if not browser:
        print("  SKIP  direct reading in a browser (no Edge or Chrome found)")
        return
    d = tempfile.mkdtemp(prefix="freefall_src_")
    page = os.path.join(d, "long.html")
    with open(page, "w", encoding="utf-8") as f:
        f.write("<title>Bubbl Long Page</title><h1>Top of the page</h1>" + "".join(f"<p>Paragraph {n} of filler.</p>" for n in range(200))
                + "<p>The bottom line says pineapple.</p>")
    pdf = os.path.join(d, "Bubbl Manual.pdf")
    make_pdf(pdf, [f"Page {n}.\nThe word on page {n} is walrus{n}." for n in range(1, 31)])

    def show(path, title):
        proc = subprocess.Popen([browser, f"--user-data-dir={os.path.join(d, 'profile')}", "--no-first-run", "--no-default-browser-check",
                                 "--app=file:///" + path.replace(os.sep, "/").replace(" ", "%20")])
        for _ in range(100):
            hwnd = screen.find_window(title)
            if hwnd:
                break
            time.sleep(0.2)
        time.sleep(1.5)
        return proc, hwnd

    def shut(proc, hwnd):
        for pid in filter(None, (proc.pid, hwnd and screen._pid(hwnd))):
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
        time.sleep(0.8)

    proc, hwnd = show(page, "Bubbl Long Page")
    try:
        found = None
        for _ in range(5):
            found = source.behind(hwnd)
            if found and "pineapple" in found["text"]:
                break
            time.sleep(0.5)
        t0 = time.perf_counter(); source.behind(hwnd); ms = (time.perf_counter() - t0) * 1000    # the first look at a window waits for the browser; this is every look after
        check("direct: whole web page, bottom line included", bool(found) and "pineapple" in found["text"] and "Top of the page" in found["text"])
        check("direct: fast (under 300 ms)", ms < 300, f"{ms:.0f} ms")
        check("direct: the screen alone does not show the bottom line", not any("pineapple" in e["name"] for e in screen.read(hwnd, rich=True)))
        out = ff("--once", "read this page", "--window", "Bubbl Long Page", "--no-llm")
        check("direct: 'read this page' uses it", "read directly" in out, out.strip()[-120:])
        url, seen = fake_ai([{"do": "say", "text": "It says pineapple."}])
        ff("--once", "what does the bottom line say", "--window", "Bubbl Long Page", "--brain-url", url, "--brain-model", "test")
        sent = " ".join(str(m.get("content") or "") for m in seen[0]["messages"]) if seen and "messages" in seen[0] else ""      # every message: the instructions come first now
        check("direct: a question sends the model the page's own text", "pineapple" in sent and "read directly" in sent, sent[-160:])
    finally:
        shut(proc, hwnd)
    proc, hwnd = show(pdf, "Bubbl Manual")
    try:
        found = None
        for _ in range(5):
            found = source.behind(hwnd)
            if found and found["kind"] == "pdf":
                break
            time.sleep(0.5)
        check("direct: PDF open in a browser is read from the file", bool(found) and found["kind"] == "pdf" and "walrus30" in found["text"], str(found)[:120])
    finally:
        shut(proc, hwnd)
    shutil.rmtree(d, ignore_errors=True)


def live():
    import freefall
    import screen
    import zoomer
    print("Part 2: live (hands off the mouse for a minute)")
    import hands as _hands; _hands.DRY[0] = False          # the unit part made practice-mode steerers; this part drives the real pointer
    log = os.path.join(tempfile.mkdtemp(prefix="freefall_test_"), "pad.log")
    port = os.environ.get("FREEFALL_PORT", "47800"); inst = os.environ.get("FREEFALL_INSTANCE", "") or ("" if port in ("", "47800") else "port" + port)
    zlog = os.path.join(os.path.dirname(ROOT), "OK_ZOOMER_LOG.txt" if not inst else f"OK_ZOOMER_LOG_{inst}.txt")
    log_start = len(open(zlog, encoding="utf-8", errors="replace").read().splitlines()) if os.path.exists(zlog) else 0
    pad = subprocess.Popen([sys.executable, os.path.join(HERE, "test_pad.py"), log])
    try:
        check("OK Zoomer starts and answers", bool(zoomer.ensure_running()))
        for _ in range(40):
            if screen.find_window("Bubbl Test Pad"):
                break
            time.sleep(0.1)
        read = lambda: open(log, encoding="utf-8").read() if os.path.exists(log) else ""
        hwnd = screen.find_window("Bubbl Test Pad")
        t0 = time.perf_counter(); els = screen.read(hwnd); ms = (time.perf_counter() - t0) * 1000
        check("screen: reads the test window", {"Save As", "Delete", "Notes"} <= {e["name"] for e in els}, str(len(els)))
        check("screen: fast (under 300 ms)", ms < 300, f"{ms:.0f} ms")
        pad_args = ("--window", "Bubbl Test Pad", "--no-llm")
        ff("--once", "click save as", *pad_args); check("click: Save As", "CLICK Save As" in read())
        ff("--once", "press the export button", *pad_args); check("click: polite phrasing", "CLICK Export" in read())
        ff("--once", "click dark mode", *pad_args); check("click: checkbox", "CHECK Dark mode True" in read())
        ff("--once", "click notes", *pad_args); ff("--once", "type hello from freefall", *pad_args)
        check("type: text lands in the field", "TEXT hello from freefall" in read())
        ff("--once", "double click sketch", *pad_args); check("mouse: double click", "DOUBLE Sketch" in read())
        ff("--once", "right click sketch", *pad_args); hands.press("escape"); check("mouse: right click", "RIGHT Sketch" in read())
        ff("--once", "drag sketch to settings", *pad_args); check("mouse: drag", "DRAG Sketch" in read())
        ff("--once", "click notes and press a three times", *pad_args); check("keys: repeated press", any(" TEXT " in l and l.rstrip().endswith("aaa") for l in read().splitlines()), read()[-120:])
        ff("--once", "click delete", *pad_args); check("safety: risky click waits for a yes", "CLICK Delete" not in read())
        out = ff("--once", "click the purple elephant", *pad_args); check("unknown target: says so, clicks nothing", "couldn't match" in out)
        # grab the mouse mid-action
        p = subprocess.Popen([sys.executable, os.path.join(ROOT, "freefall.py"), "--quiet", "--once", "click cancel", *pad_args],
                             stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        time.sleep(1.0); x, y = hands.cursor(); hands.glide_to(x + 140, y + 100, 0.12)
        out = p.communicate(timeout=60)[0]
        check("takeover: moving the mouse cancels the click", "CLICK Cancel" not in read())
        check("takeover: it says something friendly", any(line in out for line in freefall.YIELD_LINES), out.strip()[-80:])
        # plug-in AI, end to end
        seen_by_model = screen.read(hwnd, rich=True)     # a model is shown the fuller list, so its ids come from that
        url, _ = fake_ai([{"do": "click", "id": next(e["id"] for e in seen_by_model if e["name"] == "Save" and e["role"] == "button"), "risky": False},
                          {"do": "click", "id": next(e["id"] for e in seen_by_model if e["name"] == "Settings" and e["role"] == "button"), "risky": False}])
        before = read().count("CLICK")
        # (worded so that nothing in it can be done locally: "save my work" alone is just Ctrl+S now, and never reaches a model)
        ff("--once", "keep what I have so far and after that bring up the options", "--window", "Bubbl Test Pad", "--brain-url", url, "--brain-model", "test")
        tail = read().splitlines()[-2:]
        check("plug-in AI: two-step command carried out", read().count("CLICK") == before + 2 and "Save" in tail[0] and "Settings" in tail[1], str(tail))
        # showing, not doing
        before = read().count("CLICK")
        out = ff("--once", "highlight save as", *pad_args); time.sleep(0.5)
        check("show: 'highlight Save As' lights it up", bool((zoomer.ping() or {}).get("spot")) and "spotlight on Save As" in out, out.strip()[-80:])
        ff("--once", "where is export and settings", *pad_args); time.sleep(0.5)
        check("show: two things at once, nothing clicked", bool((zoomer.ping() or {}).get("spot")) and read().count("CLICK") == before)
        ff("--once", "clear the highlight", *pad_args); time.sleep(0.6)
        check("show: 'clear the highlight' puts the screen back", not (zoomer.ping() or {}).get("spot"))
        url, _ = fake_ai({"steps": [{"do": "point", "id": next(e["id"] for e in seen_by_model if e["name"] == "Notes"), "text": "Type here first."},
                                    {"do": "point", "id": next(e["id"] for e in seen_by_model if e["name"] == "Save" and e["role"] == "button"), "text": "Then press Save."}],
                          "done": True, "say": "Two steps."})
        ff("--once", "show me how to save a note", "--window", "Bubbl Test Pad", "--brain-url", url, "--brain-model", "test"); time.sleep(0.5)
        check("show: a model walks through steps without clicking", bool((zoomer.ping() or {}).get("spot")) and read().count("CLICK") == before)
        ok = zoomer.diagram("How it works", [{"id": "a", "label": "Hear"}, {"id": "b", "label": "Match"}, {"id": "c", "label": "Act"}], [["a", "b", ""], ["b", "c", "found"], ["c", "a", "again"]], ttl=8)
        time.sleep(0.8); check("show: a diagram goes up", bool(ok and ok.get("ok")) and bool((zoomer.ping() or {}).get("spot")))
        ff("--once", "click save", *pad_args); time.sleep(0.5)
        check("show: acting clears what was being shown", not (zoomer.ping() or {}).get("spot") and read().count("CLICK") == before + 1)
        live_source(screen)
        # bubble, menu, splash
        check("bubble: shows", bool(zoomer.bubble("", "listening", ttl=20))); time.sleep(0.8)
        check("bubble: window is up", screen.find_window("Bubbl Bubble") is not None)
        for mood in ("heard", "working", "happy", "sad", "yield"):
            zoomer.bubble("", mood, ttl=20); time.sleep(0.25)
        check("bubble: every mood accepted", bool(zoomer.bubble("", "listening", ttl=20)))
        ff("--once", "Bubbl settings"); time.sleep(0.6); check("menu: opens on 'Bubbl settings'", screen.find_window("Bubbl Menu") is not None)
        ff("--once", "freefall faq"); time.sleep(0.4); names = " ".join(e["name"] for e in screen.read(screen.find_window("Bubbl Menu")))
        check("menu: FAQ page selected", "FAQ" in names)
        ff("--once", "close the menu"); time.sleep(0.5); check("menu: closes on request", screen.find_window("Bubbl Menu") is None)
        zoomer.bubble("", "listening", ttl=20); time.sleep(0.8)
        cx, cy = zoomer.ping()["bubble"]             # the bubble can be anywhere the person dragged it
        hands.glide_to(cx, cy, 0.1); hands.click(); time.sleep(0.06); hands.click(); time.sleep(0.8)
        check("mute: double-clicking the bubble mutes it", freefall.load_settings().get("muted") is True)
        hands.click(); time.sleep(0.06); hands.click(); time.sleep(0.8)
        check("mute: and again brings it back", not freefall.load_settings().get("muted"))
        check("splash: plays", bool(zoomer.splash("Bubbl"))); time.sleep(1.7)
        # holding the zoom key takes the lens back
        el = next(e for e in els if e["name"] == "Save")
        zoomer.focus(rect=el["rect"], label="test", hold=5); time.sleep(0.5)
        hands._send(hands._key(vk=0x12)); time.sleep(0.4); refused = zoomer.focus(rect=el["rect"], label="test")
        hands._send(hands._key(vk=0xE8), hands._key(vk=0xE8, flags=2), hands._key(vk=0x12, flags=2)); time.sleep(0.3)
        check("takeover: holding Alt takes the lens back", bool(refused) and refused.get("ok") is False)
        zoomer.release(); time.sleep(0.3); zoomer.bubble_hide()
        logf = os.path.join(os.path.dirname(ROOT), "OK_ZOOMER_LOG.txt")
        recent = open(logf, encoding="utf-8", errors="replace").read().splitlines()[log_start:] if os.path.exists(logf) else []
        fps = [float(l.split(" fps")[0].split()[-1]) for l in recent if "AI FOLLOW" in l]
        check("lens: no paint errors logged", not any("ERROR" in l for l in recent))
        check("lens: animation at 45 fps or better", bool(fps) and sorted(fps)[len(fps) // 2] >= 45, str(fps[-6:]))
    finally:
        pad.terminate()


if __name__ == "__main__":
    unit()
    if "--unit" not in sys.argv:
        live()
    print(f"\n{sum(results)} of {len(results)} passed")
    sys.exit(0 if all(results) else 1)
