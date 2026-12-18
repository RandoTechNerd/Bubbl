"""Moving words between apps by voice, with no AI (summaries need the model you connected).

    cut all of this and paste it into Gmail        everything in this window -> a new Gmail message
    copy everything into Word                      -> the end of the Word document (a blank one if Word is just opening)
    move what I wrote into a new Notepad           -> a new Notepad tab
    copy the second paragraph                      that paragraph -> the clipboard and My clips
    cut the last paragraph                         Word and Notepad (other apps: copied, and said so)
    grab paragraph 3 and paste it into Claude      -> Claude's message box, not sent
    summarize this                                 spoken, and put on the clipboard and in My clips
    summarize this page and paste it into Gmail    -> a new Gmail message
    paste it into Teams                            what is on the clipboard -> Teams

Every cut is also kept in My clips first, so nothing is lost if the other app is slow. Nothing is ever sent:
it stops in the message box for you to read, and "send it" still asks for a yes.
"""
import re
import time

import clips
import hands
import screen
import zoomer

ORD = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3, "three": 3, "fourth": 4, "4th": 4, "four": 4,
       "fifth": 5, "5th": 5, "five": 5, "sixth": 6, "6th": 6, "six": 6, "seventh": 7, "7th": 7, "seven": 7, "eighth": 8, "8th": 8, "eight": 8,
       "ninth": 9, "9th": 9, "nine": 9, "tenth": 10, "10th": 10, "ten": 10, "last": -1, "final": -1, "second to last": -2, "next to last": -2,
       "penultimate": -2, "second last": -2}
_ORDS = "|".join(sorted((re.escape(k) for k in ORD), key=len, reverse=True))

_ALL = (r"(?:(?:all|everything)(?: (?:of )?(?:this|that|it|the text|my (?:text|note|notes|writing|words)))?(?: (?:text|note|notes|words|writing))?"
        r"|the whole (?:thing|note|document|page|text)|(?:the|this|my) (?:text|note|notes|words|writing|document)|what i (?:just )?(?:wrote|said|typed|dictated))")
_PARA = r"(?:the )?(?:(?P<ord>" + _ORDS + r") paragraph|paragraph (?:number )?(?P<num>\d+|one|two|three|four|five|six|seven|eight|nine|ten))"
_PAGE = r"(?:(?:this|the|that) (?:page|document|doc|article|email|e-mail|message|text|note|thread|chat|conversation|file|pdf|website|site|post)|this|that|it)"
_VERB = r"(?P<verb>cut|copy|grab|take|clip|move|transfer|send|put|summari[sz]e|sum up|give me a summary of|make a summary of|write a summary of|summary of)"

HEAD = re.compile(r"^(?:select (?:all|everything)(?: of (?:it|this))?[, ]+(?:and )?(?:then )?)?" + _VERB + r"(?: me)?"
                  r"(?: (?P<what>" + _ALL + r"|" + _PARA + r"|" + _PAGE + r"))?(?: out| over| up)?$", re.I)
TAIL = re.compile(r"(?:[, ]+(?:and )?(?:then )?(?:paste|put|drop|stick|move|place|send|e-?mail|add|type)(?: it| that| them| this| the summary| the text| all| that paragraph| it all)?)?"
                  r" (?:into|in|to|onto|over to|in to|from) (?:an? |the |my )?(?P<new>new |blank |fresh )?(?P<target>[a-z0-9][a-z0-9 .'&+-]*?)"
                  r"(?: app| window| doc| document| file| message| draft| chat| box| tab| note)?$", re.I)
PASTE_INTO = re.compile(r"^(?:paste|put|drop)(?: it| that| this| them| what i copied| the clipboard)? (?:in|into|in to|to) (?:an? |the |my )?(?P<new>new |blank |fresh )?"
                        r"(?P<target>[a-z0-9][a-z0-9 .'&+-]*?)(?: app| window| doc| document| file| message| draft| chat| box| tab| note)?$", re.I)
MAILWORDS = re.compile(r"^(?:gmail|g-mail|g mail|e-?mail|mail|email in gmail|gmail message)$", re.I)
NOT_APPS = re.compile(r"^(?:my clips|clips|the clipboard|clipboard|my clip shelf|the left|the right|the middle|the corner|the top|the bottom|the screen|"
                      r"full screen|my other monitor|the other monitor|the trash|the recycle bin|a folder|the folder|my documents|documents|downloads)$", re.I)
SUMMARY = re.compile(r"^(?:summari[sz]e|sum up|give me a summary of|make a summary of|write a summary of|summary of)$", re.I)


def parse(plain):
    """{verb, what, para, target, new} for a request this module handles, else None."""
    p = re.sub(r"[.!?]+$", "", plain.strip()).strip()
    m = PASTE_INTO.match(p)
    if m and not NOT_APPS.match(m.group("target").strip()):
        return {"verb": "paste", "what": "clipboard", "para": None, "target": m.group("target").strip().lower(), "new": bool(m.group("new"))}
    tail = None
    for t in TAIL.finditer(p):
        tail = t                                                   # the last "into X" is where it goes
    h = HEAD.match((p[:tail.start()] if tail else p).strip())
    if not h and tail:
        tail, h = None, HEAD.match(p)                              # "the second to last paragraph": that "to" was not a place
    if not h:
        return None
    verb = h.group("verb").lower()
    summary = bool(SUMMARY.match(verb))
    what = (h.group("what") or "").lower()
    target = tail.group("target").strip().lower() if tail else ""
    if target and NOT_APPS.match(target):
        return None
    para = None
    if h.group("ord") or h.group("num"):
        key = (h.group("ord") or h.group("num")).lower()
        para = ORD.get(key) if not key.isdigit() else int(key)
        what = "para"
    elif re.match(_ALL + "$", what, re.I):
        what = "all"
    elif what:
        what = "this"
    if summary:
        what = what or "this"
    elif what == "this" or not what:
        if not target:
            return None                                            # "copy this", "cut that": the ordinary keys, not this
        what = "selection"
    if verb in ("send", "put", "move", "take", "transfer") and what in ("all", "selection") and not target:
        return None                                                # "move all" with nowhere to go is not about text
    if verb in ("send", "put", "move", "take", "transfer") and what == "selection" and not re.search(r"\b(?:text|words|writing|note|paragraph|summary)\b", p, re.I):
        return None                                                # "send it to Sam", "move it to the left": not ours
    kind = "summary" if summary else ("cut" if verb in ("cut", "move", "take", "transfer", "send", "put") else "copy")
    return {"verb": kind, "what": what, "para": para, "target": target, "new": bool(tail and tail.group("new"))}


def resolve(target):
    """'gmail' for mail, an app name for an app we can find or start, or None."""
    t = target.lower().strip()
    if MAILWORDS.match(t) or re.search(r"\bgmail\b", t):
        return "gmail"
    import apps
    if screen.match_window(t) or apps.find(t):
        return t
    try:
        import freefall
        fav = freefall.favourite(t)
        if fav:
            return fav
    except Exception:
        pass
    return None


# ------------------------------------------------------------------ reading the words in a window
def _copy_keys(hwnd, keys, cut=False):
    """Press keys that copy (or cut) and return what landed on the clipboard; the clipboard is put back unless cut=True
    and the caller wants the text kept there."""
    before = hands.clip_snapshot()
    for attempt in range(2):                                     # a busy app (Word with a document just opened) can miss the first try
        screen.activate(hwnd); time.sleep(0.25 + 0.5 * attempt)
        if screen.foreground_window() != hwnd and attempt == 0:
            continue
        start = clips.seq(); clips.quiet_until = time.time() + 4
        for k in keys:
            hands.press(k); time.sleep(0.12 + 0.1 * attempt)
        for _ in range(30):
            time.sleep(0.05)
            if clips.seq() != start:
                time.sleep(0.1)
                return hands._clip_text(), before
    return None, before


def all_text(st, hwnd, cut=False):
    """Everything in the window: the page itself for a browser or a document, else select all and copy (or cut)."""
    if not cut and screen.is_browser(hwnd):
        text = st.page_text(hwnd)
        if text and text.strip():
            return text
    text, before = _copy_keys(hwnd, ["ctrl+a", "ctrl+x" if cut else "ctrl+c"])
    if not cut:
        hands.press("ctrl+home")                                  # nothing left selected
        if before: hands.clip_restore(before)
    return text


def paragraphs(text):
    """The paragraphs of some text: blocks between blank lines, or single lines when there are no blank lines."""
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", t) if b.strip()]
    if len(blocks) <= 1:
        blocks = [b.strip() for b in t.split("\n") if b.strip()]
    return blocks


def pick(blocks, n):
    if not blocks:
        return None, None
    i = n - 1 if n > 0 else len(blocks) + n
    if 0 <= i < len(blocks):
        return blocks[i], i + 1
    return None, None


def _is_word(hwnd):
    return screen._class(hwnd) == "OpusApp" or bool(re.search(r"\bword\b", screen.window_title(hwnd), re.I))


def _is_notepad(hwnd):
    return screen._class(hwnd) == "Notepad" or screen.window_title(hwnd).rstrip().endswith("Notepad")


def cut_paragraph(st, hwnd, text_all, blocks, idx):
    """Take paragraph idx (1-based) out of the document. Word: selected with its own paragraph keys and cut, after checking
    the selection is that paragraph. Notepad: the whole note is rewritten without it (Ctrl+Z brings it back). Else None."""
    want = blocks[idx - 1]
    if _is_word(hwnd):
        screen.activate(hwnd); time.sleep(0.2)
        keys = ["ctrl+home"] + ["ctrl+down"] * (idx - 1) + ["ctrl+shift+down"]
        got, before = _copy_keys(hwnd, keys + ["ctrl+c"])
        if not got or re.sub(r"\s+", " ", got).strip() != re.sub(r"\s+", " ", want).strip():
            hands.press("ctrl+home")
            if before: hands.clip_restore(before)
            return None                                           # the selection was not that paragraph: copy instead
        hands.press("ctrl+x"); time.sleep(0.15)
        return want
    if _is_notepad(hwnd):
        rest = [b for i, b in enumerate(blocks) if i != idx - 1]
        sep = "\n\n" if re.search(r"\n\s*\n", text_all.replace("\r\n", "\n")) else "\n"
        screen.activate(hwnd); time.sleep(0.2)
        hands.press("ctrl+a"); time.sleep(0.1)
        if rest:
            hands.paste_text(sep.join(rest))
        else:
            hands.press("delete")
        return want
    return None


# ------------------------------------------------------------------ putting words somewhere
def keep(text, src):
    try:
        clips.add_text(text, src)
    except Exception:
        pass


def to_clipboard(text):
    import win32clipboard as wc
    clips.quiet_until = time.time() + 2
    return hands._clip_set(wc.CF_UNICODETEXT, text.replace("\r\n", "\n").replace("\n", "\r\n"), private=False)


def into_gmail(st, text):
    hwnd = next((h for h, t in screen.list_windows() if re.search(r"\bgmail\b", t, re.I)), None)
    if hwnd:
        screen.activate(hwnd); st.forced = hwnd; time.sleep(0.5)
    else:
        zoomer.bubble("Opening Gmail", "working", ttl=15)
        hwnd = st.open_url("https://mail.google.com/mail/u/0/#inbox?compose=new")
        for _ in range(40):
            hwnd = next((h for h, t in screen.list_windows() if re.search(r"\bgmail\b", t, re.I)), None) or hwnd
            if hwnd and re.search(r"\bgmail\b", screen.window_title(hwnd), re.I):
                break
            time.sleep(0.3)
        if not hwnd:
            return "Gmail didn't open. The words are safe in your clips: say paste the last clip, in a new message."
        st.forced = hwnd
    box, els = st.mail_part(hwnd, ("message body", "message", "page 1 content"), ("edit", "document"), wait=6.0)
    if box is None:
        start, els = st.mail_part(hwnd, ("compose", "new mail", "new email", "new message"), ("button", "splitbutton", "menuitem", "link"), wait=4.0)
        if start is None:
            return "I can't find Gmail's Compose button. The words are in your clips: say paste the last clip."
        out = st.execute({"do": "click", "id": start["id"], "risky": False}, els)
        if out.startswith(("cancelled", "failed")):
            return "Stopped."
        box, els = st.mail_part(hwnd, ("message body", "message", "page 1 content"), ("edit", "document"), wait=6.0)
        if box is None:
            return "The new message did not open. The words are in your clips."
    l, t, r, b = box["rect"]; hands.glide_to((l + r) // 2, t + min(60, (b - t) // 2), 0.15); hands.click(); time.sleep(0.3)
    zoomer.bubble("Pasting into the email", "working", ttl=10)
    if not hands.paste_text(text):
        return "The clipboard was busy. The words are in your clips: say paste the last clip."
    return None


def into_app(st, name, text, new=False):
    """Switch to (or start) the app and paste where its cursor is. Documents get the words at the end; a new one when asked."""
    out = st.open_app(name)
    if str(out).startswith("failed"):
        return f"I couldn't open {name}. The words are in your clips: say paste the last clip, when you're there."
    hwnd = st.forced or screen.foreground_window()
    screen.activate(hwnd); time.sleep(0.6)
    title = screen.window_title(hwnd)
    if _is_word(hwnd) and not re.search(r" - (?:word|microsoft word)\b", title, re.I) and re.match(r"^\s*(?:microsoft )?word\s*$", title, re.I):
        hands.press("escape"); time.sleep(1.2)                    # Word's start screen: Esc opens a blank document
    elif new:
        hands.press("ctrl+n"); time.sleep(0.8)
    elif _is_word(hwnd) or _is_notepad(hwnd):
        hands.press("ctrl+end"); time.sleep(0.1)
        hands.press("enter")                                      # after what is already there, on a line of its own
    zoomer.bubble(f"Pasting into {name}", "working", ttl=10)
    if not hands.paste_text(text):
        return "The clipboard was busy. The words are in your clips: say paste the last clip."
    return None


def deliver(st, target, text, new=False):
    if target == "gmail":
        return into_gmail(st, text)
    return into_app(st, target, text, new)


def _place(target):
    return "a new Gmail message" if target == "gmail" else target


# ------------------------------------------------------------------ one entry point
def handle(st, plain, command):
    req = parse(plain)
    if not req:
        return False
    target = None
    if req["target"]:
        target = resolve(req["target"])
        if not target:
            return False                                          # somewhere we can't place: leave it to the model
    src = st.window(); src_title = screen.window_title(src) if src else ""
    src_name = re.split(r"\s+[-|–—]\s+", src_title)[-1][:40] if src_title else "Text"
    what = {"all": "everything", "para": f"paragraph {req['para']}" if req["para"] and req["para"] > 0 else "the last paragraph" if req["para"] == -1 else "the second to last paragraph",
            "selection": "the selection", "this": "this", "clipboard": "the clipboard"}.get(req["what"], req["what"])
    if req["verb"] == "paste":
        print(f"\n> {command}   (paste the clipboard into {_place(target)})")
    elif req["verb"] == "summary":
        print(f"\n> {command}   (summarize {what} in {src_title[:40]!r}{' into ' + _place(target) if target else ''})")
    else:
        print(f"\n> {command}   ({req['verb']} {what} in {src_title[:40]!r}{' into ' + _place(target) if target else ''})")
    if st.dictating is not None:
        st.end_dictation("")
    if st.args.dry_run:
        return True
    ask = st.model_ask() if req["verb"] == "summary" else None
    if req["verb"] == "summary" and ask is None:
        st.say("Summaries need an AI model. Connect one in Settings, under Connect a model.", "sad"); return True
    if req["verb"] != "paste" and (not src or (target == "gmail" and re.search(r"\bgmail\b", src_title, re.I))):
        st.say("Click into the window with the words first, then say it again.", "sad"); return True

    # 1. the words
    text, label = None, what
    if req["verb"] == "paste":
        text = hands._clip_text() or ""
        if not text.strip():
            st.say("There's nothing on the clipboard to paste.", "sad"); return True
    elif req["what"] == "para":
        whole = all_text(st, src)
        blocks = paragraphs(whole)
        text, n = pick(blocks, req["para"])
        if not text:
            st.say(f"There {'is' if len(blocks) == 1 else 'are'} only {len(blocks)} paragraph{'s' if len(blocks) != 1 else ''} here.", "sad"); return True
        label = f"paragraph {n}"
        if req["verb"] == "cut":
            keep(text, src_name)
            if cut_paragraph(st, src, whole, blocks, n) is None:
                req["verb"] = "copy"; label += " (copied: cutting a paragraph works in Word and Notepad)"
        else:
            keep(text, src_name)
    elif req["what"] == "selection":
        text, before = _copy_keys(src, ["ctrl+x" if req["verb"] == "cut" else "ctrl+c"])
        if not (text or "").strip():
            if before: hands.clip_restore(before)
            text = all_text(st, src, cut=req["verb"] == "cut"); label = "everything"
        if text and text.strip(): keep(text, src_name)
    elif req["what"] == "this" and req["verb"] == "summary":
        sel, before = _copy_keys(src, ["ctrl+c"])
        if before: hands.clip_restore(before)
        text = sel if sel and len(sel.split()) > 25 else all_text(st, src)
    else:
        text = all_text(st, src, cut=req["verb"] == "cut")
        if text and text.strip() and req["verb"] != "summary": keep(text, src_name)
    if not (text or "").strip():
        st.say("There were no words there to take.", "sad"); return True
    st.acted = True

    # 2. a summary, if asked
    if req["verb"] == "summary":
        zoomer.bubble("Summarizing", "thinking", ttl=60)
        try:
            out = ask("Summarize the text below in 3 to 5 short, plain sentences. No heading, no preamble, no bullet points.\n\n" + text[:14000])
        except Exception as e:
            st.say(f"The summary didn't come back ({type(e).__name__}).", "sad"); return True
        summary = (out or "").strip()
        if not summary:
            st.say("The summary came back empty.", "sad"); return True
        keep(summary, "Summary of " + src_name)
        if not target:
            to_clipboard(summary)
            st.say(summary[:700] + " That's on the clipboard and in your clips.", "heard"); return True
        text, label = summary, "the summary"

    # 3. where it goes
    n_words = len(text.split())
    if not target:
        if req["verb"] == "copy" or req["what"] == "para":
            to_clipboard(text)
        st.say(f"{'Cut' if req['verb'] == 'cut' else 'Copied'} {label}, {n_words} word{'s' if n_words != 1 else ''}. It's on the clipboard and in your clips.", "happy")
        return True
    problem = deliver(st, target, text, req["new"])
    if problem:
        st.say(problem, "sad"); return True
    if target == "gmail":
        st.say(f"Put {label} in a new Gmail message, {n_words} words. Add who it's to, then say send it when you're happy with it.", "happy")
    else:
        st.say(f"Pasted {label} into {target}, {n_words} words. Nothing was sent.", "happy")
    return True
