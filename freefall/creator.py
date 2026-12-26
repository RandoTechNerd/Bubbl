"""Bubbl as a video assistant: it takes notes while someone records or streams, and hands them to the video editor.

Said on camera, with no "Hey Bubbl": "cut that", "take that again", "that's a highlight", "new chapter, unboxing", "note: zoom in
here", or magic words the person taught ("when I say banana split, save a highlight"). By keyboard: Settings, Recording, Videos and
streaming. A line said twice is marked by itself. When the recording ends the notes go next to the video, in files editors open.

The pieces: videonotes.py keeps the notes, creator_words.py understands the words, creator_files.py writes the editors' files,
obslink.py follows OBS, prompter.py runs the prompter, mag/creator_lens.py does the keyboard. This file joins them to Bubbl.

Nothing here needs an AI or the internet, and nothing leaves the computer. A recorder of Bubbl's own only has to call
recording_started(path) and recording_stopped(path); everything else follows.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

import creator_files
import creator_words as W
import obslink
import prompter
import videonotes as V
import zoomer

save = lambda changes: None          # freefall sets these two when it imports this module
load = lambda: {}
SAID = {"keep": "Highlight", "cut": "Cut", "retake": "Retake", "chapter": "Chapter", "note": "Note"}
WILL = {"keep": "save a highlight", "cut": "mark a cut", "retake": "mark a retake", "chapter": "start a chapter", "note": "leave a note"}
MANY = {"keep": "highlight", "cut": "cut", "retake": "retake", "chapter": "chapter", "note": "note", "again": "line said twice"}
FILE_WAIT = 25.0                # a recorder may take this long to finish its file after the end
_lock = threading.RLock(); _took = {}; _lines = []; _woke = [None]; _retake = [None]; WATCH = [None]; _rec_path = {}; _say = [None]; _looked = {}


def _wall(mono): return V.CLOCK[0]() - (time.monotonic() - mono)


def words():
    """Their magic words: {phrase: kind}."""
    w = load().get("creator_words"); return {str(k): v for k, v in w.items() if v in V.KINDS} if isinstance(w, dict) else {}


def ready():
    """Has this person set Bubbl up for videos? (Then the keys work, and "pull up the Word document" means the prompter.)"""
    return bool(load().get("creator_ready"))


def on(): return V.on()


def on_camera():
    """Someone is filming or reading a script: what they say is for the audience unless it starts with Bubbl's name."""
    return V.on() or prompter.up()


def hush():
    """Should Bubbl keep its voice out of the recording? Its words still show in the bubble."""
    c = load(); return V.on() and c.get("creator_quiet", True) is not False and not c.get("headphones")


def flash(words_, mood="happy", ttl=2.5):
    try: zoomer.bubble(words_, mood, ttl=ttl)
    except Exception: pass


def when(where=None, at=None): return V.clock(V.now_in(V.read(where or V.folder()), at))


# ------------------------------------------------------------------ what is heard while they film (the listening thread)
def _place(text, a, b, detail, zero):
    """Characters -> the moment they were said. The recogniser's own word times when it has them, else how far through the breath."""
    times = [w for w in (detail or {}).get("words") or [] if isinstance(w, dict) and w.get("to") is not None]; n = max(1, len(text)); out = None
    if times and sum(len(w["w"]) for w in times) > .7 * len(text.replace(" ", "")):
        marks = []; at = 0
        for w in times:
            i = text.find(w["w"].strip(), at)
            if i >= 0: marks.append((i, i + len(w["w"].strip()), max(a, zero + w["from"]), zero + w["to"])); at = i + 1
        if marks:
            def out(c, end=False):
                hit = min(marks, key=lambda m: abs((m[1] if end else m[0]) - c)); return min(b, hit[3] if end else hit[2])
    return out or (lambda c, end=False: a + (b - a) * min(1.0, c / n))


def hear(text, span, detail=None, named=False):
    """Everything heard while notes are on. span: when it was said, on the monotonic clock. Quick: files only, no windows."""
    text = (text or "").strip()
    if not text: return
    a, b = _wall(span[0]), max(_wall(span[1]), _wall(span[0]) + .1); zero = _wall(span[2]) if len(span) > 2 else a
    if named: _woke[0] = (a, b, text)
    if not V.on(): return
    if named: V.add("say", a, a=a, b=b); return                                   # to Bubbl: asked() writes down what for
    at = _place(text, a, b, detail, zero); tags = [t for t in W.in_talk(text, words()) if not prompter.in_script(text[t["from"]:t["to"]])]          # reading "cut that" from the script is not a tag
    solo = lambda t: not re.search(r"\w", text[:t["from"]].rsplit(".", 1)[-1]) if t.get("by") else True
    now = a
    for t in tags:
        ta, tb = at(t["from"]), at(t["to"], True) if t["to"] < len(text) else b
        if ta - now > .3: V.add("say", now, a=now, b=ta)
        said = [round(ta, 3), round(tb, 3)] if t["k"] in ("keep", "note", "chapter") and solo(t) else None
        e = V.add(t["k"], tb if t["k"] != "chapter" else ta, a=ta, b=tb, text=t.get("text") or "", by="voice" if not t.get("by") else "word", said=said); now = tb
        if e:
            with _lock:
                if t["k"] == "retake": _retake[0] = (e["id"], tb)
            c = when(at=e["t"]); flash(f"{SAID[t['k']]} at {c}" + (f": {t['text']}" if t.get("text") else ""))
            print(f"   (video notes: {t['k']} at {c})")
    if b - now > .3: V.add("say", now, a=now, b=b)
    if load().get("creator_auto", True) is not False: _twice(text, tags, at, b)
    with _lock:
        if tags or on_camera(): _took[text] = time.monotonic()
        for k in [k for k, t in _took.items() if time.monotonic() - t > 60]: _took.pop(k)


def _twice(text, tags, at, end):
    """A line that was started again or said again: the earlier go is marked, and the last one is the one to keep."""
    f = prompter.FOLLOW_[0]; place = f.at if f and prompter.up() else None
    with _lock:
        for a, b, s in W._sentences(text):
            if any(t["from"] < b and t["to"] > a for t in tags): continue
            ta, tb = at(a), at(b, True) if b < len(text) else end; line = {"text": s, "a": ta, "b": tb, "place": place}
            hit = next((x for x in reversed(_lines[-5:]) if ta - x["b"] < 60 and W.again(x["text"], s)), None)
            if hit and place is not None and hit["place"] is not None and place - hit["place"] >= max(3, len(s.split()) // 2): hit = None          # the script itself says it twice
            if hit:
                r = _retake[0] or next(((e["id"], e["t"]) for e in reversed(V.live_tags(V.read(V.folder()))) if e["k"] == "retake" and not e.get("since") and hit["b"] - 1 <= e["t"] <= ta + 1), None)        # said, or by its key
                if r and r[1] >= hit["b"] - 1: V.add("fix", ta, of=r[0], since=hit["a"]); _retake[0] = None                 # "take that again", then the line: now it is known where that line began
                else: V.add("again", hit["a"], a=hit["a"], b=ta, text=" ".join(s.split()[:6]))
                del _lines[_lines.index(hit):]
            _lines.append(line)
        del _lines[:-12]


def took(text):
    """Was this said on camera and already dealt with? Then it isn't a request."""
    with _lock: return _took.pop((text or "").strip(), None) is not None


def not_stop(cmd):
    """"Stop video notes" and "stop scrolling the prompter" are requests, not "stop what you're doing"."""
    return W.request(cmd, V.on())[0] is not None or prompter.parse(cmd, prompter.up())[0] is not None


def asked(cmd):
    """A request to Bubbl while filming ("Hey Bubbl, open the browser"): the moment is worth finding again in the edit."""
    if not V.on() or W.request(cmd, True)[0] or W.TAG.match(cmd.strip(" .!?")) or prompter.parse(cmd, True)[0]: return
    w = _woke[0]; now = V.CLOCK[0](); a, b = (w[0], w[1]) if w and now - w[1] < 20 else (now, now)
    V.add("did", a, a=a, b=b, text=cmd[:80])


# ------------------------------------------------------------------ recordings: OBS, and Bubbl's own
def tell(out, what, at=None, path=""):
    """A recording or stream started, paused, went on or stopped. OBS's watcher calls this, and so do the two below."""
    at = V.CLOCK[0]() if at is None else at
    with _lock:
        if what in ("start", "joined"):
            if not V.on():
                if not V.start("obs" if out != "screen" else "screen", at): flash("I can't write video notes: the disk may be full.", "sad", 8); return
                del _lines[:]; _retake[0] = None; tip()
            V.add("rec", at, out=out, what="start", path=path, joined=what == "joined"); _rec_path[out] = path
        elif what == "file": V.add("rec", at, out=out, what="stop", path=_rec_path.get(out) or ""); V.add("rec", at + .001, out=out, what="start", path=path); _rec_path[out] = path
        elif not V.on(): return
        elif what in ("pause", "resume"): V.add("rec", at, out=out, what=what)
        elif what == "stop":
            path = path or _rec_path.pop(out, ""); ev = V.read(V.folder()); worked_out = [e for e in ev if e["k"] == "rec" and e.get("out") == out and e.get("what") == "start"][-1:]; more = {}
            if worked_out and worked_out[0].get("joined") and path:
                p = creator_files.probe(path)
                if p and p["made"] and abs(p["made"] - worked_out[0]["t"]) < 2.5: more["began"] = p["made"]
            elif worked_out and out == "screen" and path:             # a Mac's recorder never says when its first picture was: the end less the length does
                p = creator_files.probe(path); t0 = at - p["dur"] if p and p["dur"] else None
                if t0 and .3 < abs(t0 - worked_out[0]["t"]) < 3: more["began"] = t0
            V.add("rec", at, out=out, what="stop", path=path, **more)
            if not V.open_recs(V.read(V.folder())): V.stop(at)


def recording_started(path="", at=None):
    """For a screen recorder of Bubbl's own: call it as recording begins (at: time.time() of the first frame, if known)."""
    tell("screen", "start", at, path)


def screen_recorder(what, path, at):
    """Bubbl's own screen recorder (screenrec.py) started or saved a recording. It only starts notes for someone who has
    turned the video tools on: anyone else just gets their recording."""
    if what == "start" and (ready() or V.on()): recording_started(path, at)
    elif what == "stop" and V.on(): recording_stopped(path, at)


def recording_paused(at=None): tell("screen", "pause", at)


def recording_resumed(at=None): tell("screen", "resume", at)


def recording_stopped(path="", at=None):
    """And as it ends, with the finished file."""
    tell("screen", "stop", at, path)


def tip():
    """The first few times: what to say. After that only that notes are on."""
    c = load(); n = int(c.get("creator_seen") or 0)
    if n < 5: save({"creator_seen": n + 1})
    flash("Taking video notes. " + ("Say cut that, take that again, that's a highlight, or new chapter." if n < 5 else "Go ahead."), "happy", 7 if n < 5 else 4)


# ------------------------------------------------------------------ writing it up, on a thread of its own
def places():
    """Where recorders leave their files on this computer."""
    h = os.path.expanduser("~"); out = [WATCH[0].folder if WATCH[0] else "", os.environ.get("BUBBL_VIDEO_DIR") or ""]
    try:
        import findfiles
        out.append(findfiles.home_folder("videos") or "")
    except Exception: pass
    return list(dict.fromkeys(p for p in out + [os.path.join(h, d) for d in ("Videos", "Movies", "Desktop", os.path.join("Documents", "Zoom"))] if p and os.path.isdir(p)))


def _match(where):
    """Notes taken with no recorder connected: find the videos made meanwhile, and put them in the notes. True when there are some."""
    ev = V.read(where)
    if any(e["k"] == "rec" and e.get("what") == "start" for e in ev): return True
    a = ev[0]["t"] if ev else 0; b = max([e["t"] for e in ev if e["k"] == "stop"] or [V.last_active(where)]); got = []; skip = []
    for _ in range(12):
        path, p = creator_files.newest(places(), a, b, skip=skip)
        if not path: break
        skip.append(path); t0, loose = creator_files.began(p); t1 = p["changed"]
        if any(t0 < y - 1 and t1 > x + 1 for x, y, *_ in got): continue
        got.append((t0, t1, path, loose, p))
    if any(not p["whole"] for *_, p in got): return False
    for t0, t1, path, loose, p in got: V.add_to(where, "rec", t0, out="file", what="start", path=path, loose=loose); V.add_to(where, "rec", max(t1, t0 + (p["dur"] or 0)), out="file", what="stop", path=path)
    return bool(got)


def _settled(where):
    """Are the files of these recordings finished? OBS writes the end of an MP4 a moment after it says it stopped."""
    for r in V.recordings(V.read(where)):
        p = creator_files.probe(r["path"]) if r["path"] else None
        if p and not p["whole"] and r["out"] != "stream": return False
    return True


def finish(where, say=True, wait=FILE_WAIT):
    """Notes that have ended: find the video, write everything, say so. Returns False while the video isn't finished yet."""
    ev = V.read(where); ended = max((e["t"] for e in ev if e["k"] == "stop"), default=V.last_active(where)); late = V.CLOCK[0]() - ended > wait
    if not (_match(where) and _settled(where)) and not late: return False
    tags = [e for e in V.live_tags(ev) if e["k"] != "did"]
    if not tags and (ev[0].get("src") if ev else "") in ("obs", "screen", "recorder", None):         # a recording nobody tagged: leave nothing behind
        _tidy(where); return True
    done = creator_files.write(where)
    if not done:
        if say: flash("I couldn't write your video notes. The disk may be full. They're safe in Bubbl's folder.", "sad", 10)
        return True
    n = creator_files.counts([i for d in done for i in d["items"]]); there = done[0]["path"]; print(f"   (video notes: tags: {len(tags)}, written to {len(done)} folder{'s' if len(done) > 1 else ''})")
    save({"creator_last": where})
    if say and _say[0]: _say[0](f"Your notes are {'next to the video' if there else 'ready, but I could not find the video'}: {n}. Say open my video notes.", "happy")
    return True


def _tidy(where):
    """Remove an empty notes folder, only ever one of ours with nothing in it but its journal."""
    try:
        if os.path.dirname(os.path.abspath(where)) == os.path.abspath(V.home()) and set(os.listdir(where)) <= set(V.FILES): [os.remove(os.path.join(where, f)) for f in os.listdir(where)]; os.rmdir(where)
    except OSError: pass


def tick():
    """Once a second. Slow work (reading a big file's header, writing) is here, never on the threads that listen or act."""
    s = V.state(); now = V.CLOCK[0]()
    for where in list(s.get("due") or []):
        if not os.path.isdir(where) or finish(where): V._set_state(due=[d for d in V.state().get("due") or [] if d != where])
    if s.get("on"):
        where = s.get("dir") or ""
        if now - _looked.get("idle", 0) > 30:
            _looked["idle"] = now; live = WATCH[0].live if WATCH[0] else {}
            if not os.path.isdir(where): V._set_state(on=False)                             # its folder was deleted: those notes are gone
            elif not live and now - V.last_active(where) > V.IDLE: V.stop(V.last_active(where)); flash("I stopped the video notes: nothing was said for hours.", "heard", 8)
        if s.get("src") == "recorder" and now - _looked.get("file", 0) > 4:                 # "start a screen recording": the system's recorder never says when it ends, but its file does
            _looked["file"] = now; path, p = creator_files.newest(places(), float(s.get("began") or now), now)
            if path and p["whole"] and now - p["changed"] > 3: V.stop(p["changed"])
    if load().get("creator_obs") and WATCH[0] is None: WATCH[0] = obslink.Watcher(tell, lambda: bool(load().get("creator_obs"))); WATCH[0].start()
    words_ = WATCH[0].words if WATCH[0] else ""
    if words_ != _looked.get("obs"): _looked["obs"] = words_; save({"creator_obs_words": words_}) if load().get("creator_obs_words", "") != words_ else None
    prompter.tick()


def after_a_crash():
    """Notes were on when Bubbl last ended. A short gap: carry on, they may still be filming. A long one: finish them as of then."""
    s = V.state()
    if not s.get("on"): return
    where = s.get("dir") or ""; quiet = V.CLOCK[0]() - V.last_active(where) if os.path.isdir(where) else 9e9
    if quiet > 30 * 60: V.stop(V.last_active(where)) if os.path.isdir(where) else V._set_state(on=False)
    else: print("   (video notes: carrying on with the ones that were running)"); flash("Carrying on with your video notes.", "happy", 5)


def start(st):
    """Called once Bubbl is up."""
    _say[0] = lambda t, mood: st.say(t, mood)
    import screenrec
    if screen_recorder not in screenrec.LISTENERS: screenrec.LISTENERS.append(screen_recorder)
    def loop():
        try: after_a_crash()
        except Exception as e: print(f"   (video notes: {type(e).__name__}: {e})")
        while True:
            try: tick()
            except Exception as e: print(f"   (video notes: {type(e).__name__}: {str(e)[:120]})")
            time.sleep(1.0)
    threading.Thread(target=loop, daemon=True, name="video notes").start()


# ------------------------------------------------------------------ asked of Bubbl (the working thread)
def _last():
    """The newest notes: the ones running, or the last finished."""
    s = V.state(); return s.get("dir") if s.get("on") else (s.get("last") or {}).get("dir") or load().get("creator_last") or ""


def _open(path):
    try: os.startfile(path) if hasattr(os, "startfile") else subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
    except OSError as e: print(f"   (video notes: {e})")


def _out(where): return creator_files.write(where) if where and os.path.isdir(where) else []


def tag(kind, text=""):
    """A tag asked for by name ("Hey Bubbl, mark that as a highlight"): it belongs where they said it, not where this runs."""
    w = _woke[0]; now = V.CLOCK[0](); a, b = (w[0], w[1]) if w and now - w[1] < 20 else (now, now)
    return V.add(kind, b if kind != "chapter" else a, a=a, b=b, text=text, by="asked", said=[a, b] if b > a else None)


RECORD = re.compile(W._L + r"(?:(?:start|begin)(?: a| the| my)? (?:new )?screen ?(?:record(?:ing)?|capture)|(?:start )?record(?:ing)? (?:the |my )?screen|start recording)$", re.I)


def handle(st, plain, command):
    """True when it was about their video, their notes or the prompter."""
    if prompter.handle(st, plain, command, ready() or V.on()): return True
    p = " ".join(plain.split()).strip(" .!?,"); live = V.on()
    if RECORD.match(p) and ready() and not live and not st.args.dry_run: V.start("recorder"); del _lines[:]; tip()          # and on to the part of Bubbl that starts it
    what, m = W.request(p, live)
    if what is None:
        t = W.TAG.match(p); got = [{"k": W.kind_of(t.groupdict().get("kind") or t.groupdict().get("kind2")), "text": ""}] if t else W.in_talk(p, words()) if live else []
        recent = V.CLOCK[0]() - float((V.state().get("last") or {}).get("ended") or 0) < V.LATE
        if not got or not (live or recent or (t and ready() and re.search(r"\b(?:high|low) ?light|\bre-?take\b|\bchapter\b", p, re.I))): return False
        print(f"\n> {command}   (video notes: {got[0]['k']})")
        if st.args.dry_run: return True
        e = tag(got[0]["k"], got[0].get("text") or ""); st.acted = True
        st.say(f"{SAID[got[0]['k']]} at {when(V.folder() or _last(), e['t'])}." if e else "I couldn't save that. The disk may be full.", "happy" if e else "sad"); return True
    print(f"\n> {command}   (video notes: {what})")
    if st.args.dry_run: return True
    st.acted = True; globals()["_do_" + what](st, p, m, live); return True


def _do_teach(st, p, m, live):
    phrase, kind = W.teach(p); why = W.why_not(phrase)
    if why: st.say(why, "heard"); return
    mine = {k: v for k, v in words().items() if W._letters([k]) != W._letters([phrase])}
    if len(mine) >= 40: st.say("You have 40 magic words already. Say forget the magic word, and one of them, first.", "heard"); return
    mine[phrase] = kind; save({"creator_words": mine, "creator_ready": True})
    st.say(f"Got it. While I'm taking video notes, say {phrase} and I'll {WILL[kind]}." + ("" if live else " Say start video notes when you film."), "happy")


def _do_words(st, p, m, live):
    w = words()
    if not w: st.say("You have none yet. Say: when I say banana split, save a highlight.", "heard"); return
    st.say("Your magic words: " + "; ".join(f"{k} for a {MANY[v]}" for k, v in list(w.items())[:12]) + ".", "happy")


def _do_forget(st, p, m, live):
    w = words(); want = m.group("w") or m.group("w2") or ""
    gone = list(w) if m.group("all") else [k for k in w if W.spot(want, k) or W._letters([k]) == W._letters([want])]
    if not gone: st.say(f"I don't have {want} as a magic word." if want else "You have no magic words.", "heard"); return
    save({"creator_words": {k: v for k, v in w.items() if k not in gone}}); st.say("Forgotten: " + ", ".join(gone) + ".", "happy")


def _do_start(st, p, m, live):
    if live: st.say(f"I'm already taking notes, {when()} in. Say stop video notes when you're done.", "heard"); return
    first = not ready(); del _lines[:]; _retake[0] = None
    if not V.start("you"): st.say("I can't write the notes: the disk may be full, or Documents is locked.", "sad"); return
    if first: save({"creator_ready": True, **({"creator_obs": True} if obslink.installed() else {})})
    st.say("Taking notes. Say cut that, take that again, that's a highlight, or new chapter and its name. No need to say my name first.", "happy")


def _do_stop(st, p, m, live):
    if not live: st.say("I'm not taking video notes right now.", "heard"); return
    items = [e for e in V.live_tags(V.read(V.folder())) if e["k"] != "did"]; V.stop()
    st.say(f"Done: {creator_files.counts([dict(e, kind=e['k']) for e in items])}. I'll put them next to your video." if items else "Stopped. Nothing was tagged.", "happy")


def _do_undo(st, p, m, live):
    where = _last(); kind = W.kind_of(m.groupdict().get("kind") or ""); tags = [e for e in V.live_tags(V.read(where)) if e["k"] in V.KINDS and (not kind or e["k"] == kind)] if where else []
    if not tags: st.say(f"There's no {MANY.get(kind, 'tag')} to take back.", "heard"); return
    e = tags[-1]; V.add_to(where, "undo", V.CLOCK[0](), of=e["id"]); st.say(f"Took back the {MANY[e['k']]} at {when(where, e['t'])}.", "happy"); _redo(where, live)


def _redo(where, live):
    """Notes changed after the video ended: the files are written again."""
    if not live: V._set_state(due=[d for d in V.state().get("due") or [] if d != where] + [where]) if os.path.isdir(where) and not creator_files.write(where) else None


def _do_chapters(st, p, m, live):
    where = _last(); got = V.resolve(V.read(where)) if where else []
    if not got: st.say("I have no video notes yet. Say start video notes, then new chapter and its name as you film.", "heard"); return
    r, items, _ = got[0]; ch = creator_files.chapters(items, V.place(r, r["to"])); mine = [i for i in items if i["kind"] == "chapter"]
    if not mine: st.say("There are no chapters yet. Say new chapter, and its name, while you film.", "heard"); return
    if len(ch) < 3: st.say(f"You have {len(mine)}. YouTube wants at least three chapters, each ten seconds or longer, before it shows them.", "heard"); return
    import hands
    ok = hands.set_clip_text(creator_files.chapter_text(ch)); st.say(f"{len(ch)} chapters" + (" copied. Paste them into the video's description on YouTube, and they show on the timeline there." if ok else ". They're in Chapters.txt, with your notes."), "happy")


def _do_rename(st, p, m, live):
    where = _last(); ch = [e for e in V.live_tags(V.read(where)) if e["k"] == "chapter"] if where else []
    if not ch: st.say("There's no chapter to name yet.", "heard"); return
    V.add_to(where, "fix", V.CLOCK[0](), of=ch[-1]["id"], text=W._name(m.group("name"))); st.say(f"That chapter is {W._name(m.group('name'))}.", "happy"); _redo(where, live)


def _do_lineup(st, p, m, live):
    where = _last(); want = W.seconds(m.group("time")); kind = W.kind_of(m.group("what")) if m.group("what").lower() != "tag" else ""
    if want is None or not where: st.say("Tell me the time in the video, like: my first highlight is at one minute twelve.", "heard"); return
    items = [i for i in V.resolve(V.read(where))[0][1] if i["kind"] in V.KINDS and (not kind or i["kind"] == kind)]
    if not items: st.say(f"There's no {MANY.get(kind, 'tag')} in those notes.", "heard"); return
    i = items[0] if m.group("which").lower() == "first" else items[-1]; V.add_to(where, "shift", V.CLOCK[0](), by=round(want - i["at"], 3)); _redo(where, live)
    st.say(f"Lined up. Everything moved {abs(want - i['at']):.0f} seconds {'later' if want > i['at'] else 'earlier'}.", "happy")


def _do_open(st, p, m, live):
    where = _last(); done = _out(where) if not live else []; path = done[0]["folder"] if done else where
    if not path or not os.path.isdir(path): st.say("There are no video notes yet. Say start video notes before you film.", "heard"); return
    _open(path); st.say("Here are your video notes." + ("" if live else " Start with Notes."), "happy")


def _do_read(st, p, m, live):
    where = _last(); items = [dict(i) for _, its, _ in V.resolve(V.read(where)) for i in its] if where else []
    if re.match(r"^(?:am i|are you)\b", p, re.I): st.say(f"Yes, {when()} in: {creator_files.counts(items) or 'nothing tagged yet'}." if live else "No. Say start video notes.", "happy" if live else "heard"); return
    if not items: st.say("Nothing is tagged yet." if live else "There are no video notes yet.", "heard"); return
    last = [i for i in items if i["kind"] != "did"][-3:]; st.say(f"{creator_files.counts(items)}. " + ("The latest: " + "; ".join(f"{creator_files.label(i)} at {V.clock(i['at'])}" for i in last) + "." if last else ""), "happy")


def _do_export(st, p, m, live):
    where = _last(); app = (m.groupdict().get("app") or m.groupdict().get("app2") or "").lower()
    if not where or not os.path.isdir(where): st.say("There are no video notes yet. Say start video notes before you film.", "heard"); return
    if live: st.say("You're still recording. Stop first, then ask me again.", "heard"); return
    if not _match(where): print("   (video notes: no video found for them)")
    done = _out(where)
    if not done: st.say("I couldn't write them. The disk may be full.", "sad"); return
    d = done[0]
    if "helm" in app: st.say(*to_vidhelm(d, bool(re.search(r"\bfirst cut\b", p, re.I)))); return
    _open(d["folder"])
    how = {"prem": "In Premiere Pro choose File, Import, and pick Premiere and Resolve.xml.", "resol": "In Resolve right-click the timeline, Timelines, Import, Timeline Markers from EDL, and pick Markers for Resolve.", "vinci": "In Resolve right-click the timeline, Timelines, Import, Timeline Markers from EDL, and pick Markers for Resolve.",
           "final": "In Final Cut Pro choose File, Import, XML, and pick Final Cut Pro.fcpxml.", "cut": "CapCut can't take markers, so import Notes as captions.srt: the notes show as captions you delete after."}
    st.say(next((v for k, v in how.items() if k in app), "Here they are. Notes says which file goes with which editor."), "happy")


VIDHELM = "http://127.0.0.1:%s" % (os.environ.get("VH_AGENT_PORT") or 5959)


def _vh(path, body=None, limit=20.0):
    r = urllib.request.Request(VIDHELM + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"} if body is not None else {})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=limit) as f: return json.loads(f.read(2_000_000) or b"{}")


def to_vidhelm(d, cut=False):
    """Hand a video and its notes to VidHelm while it is open: (words, mood). Added after what is on its timeline, never over it."""
    c = d["clip"]
    if not d["path"]: return "I couldn't find the video for these notes, so there's nothing to send.", "sad"
    try: _vh("/ping", limit=2.0)
    except (OSError, ValueError):
        _open(d["folder"]); return "VidHelm isn't open. Open it and ask me again, or open VidHelm.json from this folder in it.", "heard"
    try:
        at = float((_vh("/state", limit=8.0) or {}).get("duration") or 0); r = _vh("/command", {"action": "add_media", "path": d["path"], "place": not cut, "start": at})
        if r.get("error"): return f"VidHelm wouldn't take the video: {str(r['error'])[:120]}", "sad"
        p = creator_files.vidhelm(c, cut)
        if cut:
            for k in p["clips"]: _vh("/command", {"action": "add_clip", "media": r["mediaId"], "track": "v1", "start": round(at + k["start"], 3), "sourceStart": k["sourceStart"], "duration": round(k["duration"] - .001, 3)})
        for k in p["markers"]: _vh("/command", {"action": "add_tag", "t": round(at + k["t"], 3), "label": k["label"]})
    except (OSError, ValueError, KeyError) as e: print(f"   (vidhelm: {type(e).__name__}: {e})"); return "VidHelm stopped answering partway. Check what arrived there before you ask again.", "sad"
    return f"It's in VidHelm{', cut to the first cut,' if cut else ''} with {len(p['markers'])} tag{'' if len(p['markers']) == 1 else 's'}.", "happy"


def _do_setup(st, p, m, live):
    has = obslink.installed(); save({"creator_ready": True, **({"creator_obs": True} if has and load().get("creator_obs") is None else {})}); zoomer.panel("settings", "videos")
    st.say("You're set up for videos. " + ("I'll start notes when OBS records or goes live. The rest is in Settings, Recording." if has else "Say start video notes when you film. Your keys and magic words are in Settings, Recording."), "happy")


def _do_obs(st, p, m, live):
    """"Connect to OBS", "is OBS connected?": the link makes itself once it is wanted; this says how it stands."""
    if not obslink.installed():
        st.say("I can't find OBS on this computer. Once it's installed and has been opened once, say connect to OBS.", "heard"); return
    save({"creator_ready": True, "creator_obs": True}); tick(); end = time.monotonic() + 3.0
    while time.monotonic() < end and WATCH[0] and WATCH[0].words == "Not connected yet.": time.sleep(0.1)
    st.say(WATCH[0].words if WATCH[0] else "Connecting to OBS now.", "happy" if WATCH[0] and WATCH[0].linked else "heard")


def _do_how(st, p, m, live):
    zoomer.panel("faq", "Making videos"); st.say("Say start video notes, then film. Say cut that, take that again, that's a highlight, or new chapter and its name. The notes land next to your video. The steps are in the FAQ here.", "happy")


def _do_prep_save(st, p, m, live):
    import extras
    exes = _apps(); save({"creator_ready": True, "creator_apps": exes}); was = st.say; got = []
    st.say = lambda t, mood="heard": got.append(t)
    try: ok = extras.windows_cmd(st, "save layout as stream", "save layout as stream", save)
    finally: st.say = was
    st.say(f"Remembered {len(exes)} apps and where they sit. Say: set me up for the stream." if ok and exes else "I couldn't read which windows are open.", "happy" if ok and exes else "sad")


def _apps():
    """The programs whose windows are open now, by the file that starts each."""
    import screen
    out = {}
    for h, t in screen.list_windows():
        if not t: continue
        try:
            import psutil
            exe = psutil.Process(screen._pid(h)).exe()
        except Exception: continue
        if sys.platform == "darwin": exe = re.sub(r"(\.app)/.*$", r"\1", exe)
        if exe and os.path.basename(exe).lower() not in ("explorer.exe", "bubbl.exe", "bubbl beta.exe", "python.exe", "pythonw.exe", "applicationframehost.exe", "finder.app", "bubbl.app", "textinputhost.exe"): out.setdefault(os.path.basename(exe).lower(), exe)
    return list(out.values())[:12]


def _do_prep(st, p, m, live):
    """Open what they stream with, put the windows back, connect OBS. It never presses Go live: that is theirs."""
    want = [a for a in load().get("creator_apps") or [] if isinstance(a, str) and os.path.exists(a)]
    if not want: st.say("I don't know your setup yet. Open the apps you stream with, put them where you like them, and say: remember this as my stream setup.", "heard"); return
    st.say("Setting up.", "working"); here = {os.path.basename(a).lower() for a in _apps()}; new = [a for a in want if os.path.basename(a).lower() not in here]
    for a in new:
        try: subprocess.Popen(["open", a]) if sys.platform == "darwin" else subprocess.Popen([a], cwd=os.path.dirname(a), creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))          # OBS only starts from its own folder
        except OSError as e: print(f"   (stream setup: {os.path.basename(a)}: {e})")
    end = time.monotonic() + (15 if new else 0)
    while time.monotonic() < end and not {os.path.basename(a).lower() for a in want} <= {os.path.basename(a).lower() for a in _apps()}: time.sleep(1.0)
    import extras
    was, got = st.say, []; st.say = lambda t, mood="heard": got.append(t)
    try: extras.windows_cmd(st, "restore my stream layout", "restore my stream layout", save)
    except Exception as e: print(f"   (stream setup: {type(e).__name__}: {e})")
    finally: st.say = was
    if obslink.installed(): save({"creator_obs": True})
    st.say("Your stream setup is open. Going live is yours to press, and I'll take notes when you do." if obslink.installed() else "Your setup is open. Say start video notes when you begin.", "happy")


def _do_switch(st, p, m, live):
    hide = not (m.group("show") or "").lower() == "show" or bool(m.group("out")); save({"creator_hide": hide})
    import mag.offcamera as off
    st.say(("I'll stay out of your videos." + ("" if off.sure() else " On newer Macs some recorders still see me, so record one window, or put me on another screen.")) if hide else "I'll show in your videos.", "happy")
