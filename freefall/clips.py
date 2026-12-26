"""Bubbl's own clipboard ("my clips"): a shelf of text, pictures and files, kept apart from the Windows clipboard.

    clip this                      the selection in the front app goes on the shelf (Windows' clipboard is put back)
    clip the screen / window       a picture of it goes on the shelf
    paste clip 2 / the last clip   into whatever has the keyboard
    paste the clip about invoices  the newest clip whose words match
    paste my last screenshot       the newest picture clip
    copy clip 3                    onto the Windows clipboard, for ctrl+v yourself
    show my clips / hide my clips  the shelf: click a clip to paste it, drag it into any app, right-click for more
    read my clips, delete clip 4, pin clip 2, clear my clips
    keep everything I copy         every ordinary copy lands on the shelf too (Settings has the same switch)

Clip 1 is always the newest. Everything lives in %APPDATA%\\Bubbl\\clips (clips.json and one PNG per picture).
The shelf keeps the newest 60 clips; pinned ones are never pushed off.
"""
import ctypes
import hashlib
import json
import os
from platforms import P
import re
import time

import hands
import screen
import zoomer

DIR = os.path.join(P.data_root(), "Bubbl", "clips")
INDEX = os.path.join(DIR, "clips.json")
KEEP = 60
from platforms.winapi import user32 as _user32  # not ported yet: see platforms/winapi.py
quiet_until = 0.0          # Bubbl's own clipboard borrowing ends before this: the copy watcher ignores it


def _settings():
    try:
        with open(os.path.join(os.path.dirname(DIR), "settings.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load():
    try:
        with open(INDEX, encoding="utf-8") as f:
            return [c for c in json.load(f) if isinstance(c, dict) and c.get("id")]
    except Exception:
        return []


def save(items):
    os.makedirs(DIR, exist_ok=True)
    keep, extra = [], 0
    for c in sorted(items, key=lambda c: -int(c["id"])):                    # newest first
        if c.get("pin") or len([k for k in keep if not k.get("pin")]) < KEEP:
            keep.append(c)
        else:
            extra += 1
            if c.get("file"):
                try: os.remove(c["file"])
                except OSError: pass
    tmp = INDEX + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(keep, f, indent=1)
    os.replace(tmp, INDEX)
    return keep


def ordered():
    """Newest first: position 1 is clip 1."""
    return sorted(load(), key=lambda c: -int(c["id"]))


def _hash(kind, data):
    return hashlib.md5((kind + ":").encode() + (data if isinstance(data, bytes) else str(data).encode("utf-8", "replace"))).hexdigest()


def _add(entry):
    items = load()
    for c in items:                                       # the same thing again: it moves to the top instead of doubling up
        if c.get("hash") == entry["hash"]:
            c["id"] = max(int(x["id"]) for x in items) + 1; c["t"] = entry["t"]; c["src"] = entry.get("src") or c.get("src")
            save(items); _refresh(); return c
    entry["id"] = max([int(c["id"]) for c in items] + [0]) + 1
    items.append(entry); save(items); _refresh()
    return entry


def add_text(text, src=""):
    text = text.replace("\r\n", "\n").strip("\n")
    if not text.strip():
        return None
    return _add({"kind": "text", "text": text[:200000], "src": src[:80], "t": time.strftime("%Y-%m-%d %H:%M"), "hash": _hash("t", text)})


def add_image(image, src=""):
    os.makedirs(DIR, exist_ok=True)
    image = image.convert("RGB")
    h = _hash("i", image.resize((32, 32)).tobytes() + bytes(str(image.size), "ascii"))
    for c in load():
        if c.get("hash") == h:
            return _add({"kind": "image", "hash": h, "t": time.strftime("%Y-%m-%d %H:%M"), "src": src[:80], "file": c.get("file"), "size": c.get("size")})
    path = os.path.join(DIR, f"clip {time.strftime('%Y-%m-%d %H.%M.%S')} {h[:6]}.png")
    image.save(path)
    return _add({"kind": "image", "file": path, "size": list(image.size), "src": src[:80], "t": time.strftime("%Y-%m-%d %H:%M"), "hash": h})


def add_files(paths, src=""):
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return None
    return _add({"kind": "files", "files": paths, "src": src[:80], "t": time.strftime("%Y-%m-%d %H:%M"), "hash": _hash("f", "|".join(paths))})


def _refresh():
    try: zoomer._send({"cmd": "clips", "op": "refresh"})
    except Exception: pass


def seq():
    if P.name == "mac":
        from AppKit import NSPasteboard
        return int(NSPasteboard.generalPasteboard().changeCount())
    return int(_user32.GetClipboardSequenceNumber())


def from_windows(src=""):
    """Whatever is on the Windows clipboard now, as a new clip (or None when it holds nothing we can keep)."""
    from PIL import ImageGrab, Image
    try:
        got = ImageGrab.grabclipboard()
    except Exception:
        got = None
    if isinstance(got, Image.Image):
        return add_image(got, src)
    if isinstance(got, list) and got:
        pics = [p for p in got if os.path.splitext(p)[1].lower() in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")]
        if len(got) == 1 and pics:
            try:
                return add_image(Image.open(pics[0]), src or os.path.basename(pics[0]))
            except Exception:
                pass
        return add_files(got, src)
    text = hands._clip_text()
    return add_text(text, src) if text else None


def _front_name():
    try:
        title = screen.window_title(screen.foreground_window()) or ""
        return re.split(r"\s+[-|–—]\s+", title)[-1][:40] if title else ""
    except Exception:
        return ""


def grab():
    """Copy the selection in the front app onto the shelf, then put the Windows clipboard back the way it was."""
    global quiet_until
    quiet_until = time.time() + 3
    src = _front_name(); before = hands.clip_snapshot(); start = seq()
    hands.press("ctrl+c")
    for _ in range(20):
        time.sleep(0.05)
        if seq() != start:
            break
    else:
        return None                                       # nothing was selected, or the app does not copy
    time.sleep(0.12)                                      # some apps add their formats one after another
    clip = from_windows(src)
    hands.clip_restore(before)
    quiet_until = time.time() + 1.5
    return clip


def grab_screen(window_only=False):
    from PIL import ImageGrab
    hwnd = screen.foreground_window() if window_only else None
    src = _front_name() if window_only else "Screen"
    zoomer.release(); zoomer.bubble_hide(); time.sleep(0.35)
    try:
        box = None
        if hwnd:
            l, t, r, b = screen._window_rect(hwnd); box = (max(0, l), max(0, t), r, b)
        shot = P.screen_grab(bbox=box, all_screens=box is None)
    finally:
        zoomer.bubble("", "listening", ttl=15)
    return add_image(shot, src)


def to_windows(clip):
    """Put a clip on the clipboard (no paste)."""
    global quiet_until
    quiet_until = time.time() + 1.5
    if clip["kind"] == "text":
        return hands._clip_set(hands.CF_TEXT, clip["text"].replace("\n", "\r\n"), private=False)
    if clip["kind"] == "image":
        import io
        from PIL import Image
        buf = io.BytesIO(); Image.open(clip["file"]).convert("RGB").save(buf, "BMP")
        return hands._clip_set(hands.CF_DIB, buf.getvalue()[14:], private=False)
    return hands.set_files(clip.get("files") or [], private=False)


def mirror():
    """Work like the Windows clipboard (on unless turned off): every copy lands here, and a pasted clip stays on the clipboard."""
    return bool(_settings().get("clips_watch", True))


def paste(clip):
    """Paste a clip into whatever has the keyboard. Working like the Windows clipboard (the default), the clip stays on it
    afterwards, so Ctrl+V gives it again; otherwise the Windows clipboard is put back as it was."""
    global quiet_until
    quiet_until = time.time() + 3
    if mirror():
        try:
            to_windows(clip); time.sleep(0.08); hands.press("ctrl+v")
            return True
        finally:
            quiet_until = time.time() + 1.5
    try:
        if clip["kind"] == "text":
            return hands.paste_text(clip["text"])
        if clip["kind"] == "image":
            from PIL import Image
            return hands.paste_image(Image.open(clip["file"]))
        return hands.paste_files(clip.get("files") or [])
    finally:
        quiet_until = time.time() + 1.5


def describe(clip, n=None):
    head = f"Clip {n}: " if n else ""
    if clip["kind"] == "text":
        words = clip["text"].split()
        return head + " ".join(words[:40]) + ("..." if len(words) > 40 else "")
    if clip["kind"] == "image":
        return head + f"a picture{' of ' + clip['src'] if clip.get('src') else ''}"
    names = [os.path.basename(p) for p in clip.get("files") or []]
    return head + (f"{len(names)} files" if len(names) > 1 else f"the file {names[0]}" if names else "files")


# ------------------------------------------------------------------ the copy watcher ("keep everything I copy")
_seen = [None]


def watch_tick():
    """Called about once a second. With clips_watch on, an ordinary copy in any app lands on the shelf too."""
    now = seq()
    if _seen[0] is None or not mirror():
        _seen[0] = now; return
    if now == _seen[0]:
        return
    _seen[0] = now
    if time.time() < quiet_until:
        return                                            # Bubbl borrowed the clipboard itself: not a copy of yours
    if _user32.IsClipboardFormatAvailable(_user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")):
        return                                            # marked private: a password manager, or the clip shelf pasting
    time.sleep(0.15)
    try:
        from_windows(_front_name())
    except Exception as e:
        print(f"   (clips watcher: {type(e).__name__}: {e})")


# ------------------------------------------------------------------ what you say
NUMS = {"one": 1, "first": 1, "two": 2, "second": 2, "three": 3, "third": 3, "four": 4, "fourth": 4, "five": 5, "fifth": 5,
        "six": 6, "sixth": 6, "seven": 7, "seventh": 7, "eight": 8, "eighth": 8, "nine": 9, "ninth": 9, "ten": 10, "tenth": 10,
        "last": 1, "latest": 1, "newest": 1, "most recent": 1, "previous": 2}
_N = r"(?:\d+|" + "|".join(sorted(NUMS, key=len, reverse=True)) + r")"
_OWN = r"(?:own |bubbl |bubble |freefall )"
_SHELF = r"(?:(?:my |the |our )?" + _OWN + r"?(?:clips|clip shelf)|(?:my |the |our )?(?:own|bubbl|bubble|freefall) clip ?board)"
_THIS = r"(?: this| that| it| these| them| the selection| the selected text| what'?s selected| what i selected| the text| the picture| the image| the link)?"

OUR_CLIP_GRAB = re.compile(r"^(?:(?:clip|grab|stash)" + _THIS + r"(?: (?:to|into|in|on|onto) " + _SHELF + r")?"
                           r"|(?:copy|save|keep|put|add|send|stash)" + _THIS + r" (?:to|into|in|on|onto) " + _SHELF + r")$", re.I)
OUR_CLIP_SCREEN = re.compile(r"^(?:clip|grab|stash)(?: a picture of)? (?:the |this |my )?(?:whole |entire |full )?(?P<what>screen|window|app|page)(?: (?:to|into|in|on|onto) " + _SHELF + r")?$"
                             r"|^(?:take a |save a |put a )?screen ?shot(?: of (?:the |this |my )?(?P<what2>screen|window|app))? (?:to|into|in|on|onto) " + _SHELF + r"$", re.I)
OUR_CLIP_PASTE = re.compile(r"^(?:paste|put|drop|insert|stick)(?: in| here)?(?: (?:my|the))? (?:(?P<which>" + _N + r")(?:st|nd|rd|th)? )?" + _OWN + r"?clip"
                            r"(?: (?:number )?(?P<n>" + _N + r"))?(?: (?:that says|saying|about|with|from|of) (?P<about>.+?))?(?: (?:in )?(?:here|there|in here))?$", re.I)
OUR_CLIP_PASTE_PIC = re.compile(r"^(?:paste|put|drop|insert)(?: in| here)? (?:my |the )?(?:last |latest |newest )?(?:screen ?shot|picture clip|image clip|clipped picture)(?: (?:in )?(?:here|there))?$", re.I)
OUR_CLIP_COPY = re.compile(r"^copy (?:my |the )?(?:(?P<which>" + _N + r")(?:st|nd|rd|th)? )?" + _OWN + r"?clip(?: (?:number )?(?P<n>" + _N + r"))?(?: (?:to|onto) (?:the )?(?:windows )?clip ?board)?$", re.I)
OUR_CLIP_SHOW = re.compile(r"^(?:show|open|pull up|bring up|let me see|display|get)(?: me)? " + _SHELF + r"$", re.I)
OUR_CLIP_HIDE = re.compile(r"^(?:hide|close|put away|dismiss) " + _SHELF + r"$", re.I)
OUR_CLIP_READ = re.compile(r"^(?:read|what'?s (?:in|on)|what is (?:in|on)|what are)(?: me)? (?:(?:my|the) )?(?:(?P<all>" + _SHELF.replace("(?:my |the |our )?", "") + r")|(?:(?P<which>" + _N + r")(?:st|nd|rd|th)? )?" + _OWN + r"?clip(?: (?:number )?(?P<n>" + _N + r"))?)(?: (?:to me|out loud))?$", re.I)
OUR_CLIP_DEL = re.compile(r"^(?:delete|remove|throw away|bin|drop) (?:my |the )?(?:(?P<which>" + _N + r")(?:st|nd|rd|th)? )?" + _OWN + r"?clip(?: (?:number )?(?P<n>" + _N + r"))?$", re.I)
OUR_CLIP_PIN = re.compile(r"^(?P<un>un)?pin (?:my |the )?(?:(?P<which>" + _N + r")(?:st|nd|rd|th)? )?" + _OWN + r"?clip(?: (?:number )?(?P<n>" + _N + r"))?$", re.I)
OUR_CLIP_CLEAR = re.compile(r"^(?:clear|empty|wipe|delete all(?: of)?|throw away all(?: of)?|clean out)(?: all)?(?: of)? " + _SHELF + r"$", re.I)
OUR_CLIP_WATCH = re.compile(r"^(?:(?P<off>stop|don'?t|quit) (?:keeping|saving|collecting|catching|remembering|keep|save|collect)|(?:keep|save|collect|catch|remember)) (?:everything|whatever|all(?: of)?(?: what)?|what) i copy(?: (?:in|on|to) " + _SHELF + r")?$"
                            r"|^(?:make|let|have) " + _SHELF + r" (?P<off2>stop (?:working|acting) |not (?:work|act) )?(?:work|act|be|behave)? ?(?:like|the same as|as) (?:the |my )?(?:regular|windows|normal|real|system) clip ?board$"
                            r"|^(?P<off3>un)?(?:sync|link|connect) " + _SHELF + r" (?:with|to) (?:the |my )?(?:windows |regular )?clip ?board$"
                            r"|^turn (?P<onoff>on|off) (?:clip collecting|collecting clips|the copy (?:catcher|collector))$", re.I)


def _num(word):
    if not word:
        return None
    w = word.lower().strip()
    return int(w) if w.isdigit() else NUMS.get(w)


def pick(which=None, n=None, about=None, kind=None):
    items = ordered()
    if kind:
        items = [c for c in items if c["kind"] == kind]
    if about:
        words = [w for w in re.findall(r"[a-z0-9']+", about.lower()) if w not in ("the", "a", "an", "my")]
        for c in items:
            hay = (c.get("text", "") + " " + c.get("src", "") + " " + " ".join(c.get("files") or [])).lower()
            if words and all(w in hay for w in words):
                return c, ordered().index(c) + 1
        if re.search(r"\b(?:picture|screen ?shot|image|photo)\b", about, re.I):
            pics = [c for c in items if c["kind"] == "image"]
            if pics: return pics[0], ordered().index(pics[0]) + 1
        return None, None
    k = _num(n) or _num(which) or 1
    if 1 <= k <= len(items):
        return items[k - 1], ordered().index(items[k - 1]) + 1
    return None, None


def handle(st, plain, command, save_settings=None):
    p = plain.strip(" .?!")
    dry = st.args.dry_run

    m = OUR_CLIP_SCREEN.match(p)
    if m:
        what = (m.group("what") or m.group("what2") or "screen").lower()
        print(f"\n> {command}   (clip the {what})")
        if not dry:
            c = grab_screen(window_only=what in ("window", "app", "page"))
            zoomer._send({"cmd": "clips", "op": "show"})
            st.say(f"Clipped. It's clip 1 now.", "happy")
        else:
            st.say("Clipped.", "happy")
        st.acted = True
        return True

    if OUR_CLIP_GRAB.match(p):
        print(f"\n> {command}   (clip the selection)")
        if dry:
            st.say("Clipped.", "happy"); return True
        c = grab(); st.acted = True
        if not c:
            st.say("Nothing was selected to clip. Select it first, or say: clip the screen.", "sad"); return True
        zoomer._send({"cmd": "clips", "op": "show"})
        st.say("Clipped. It's clip 1." if c["kind"] != "image" else "Clipped the picture. It's clip 1.", "happy")
        return True

    m = OUR_CLIP_PASTE.match(p) or OUR_CLIP_PASTE_PIC.match(p)
    if m:
        pic = m.re is OUR_CLIP_PASTE_PIC
        gd = m.groupdict()
        c, k = pick(gd.get("which"), gd.get("n"), gd.get("about"), kind="image" if pic else None)
        print(f"\n> {command}   (paste {'clip ' + str(k) if c else 'a clip: none found'})")
        if not c:
            st.say("I don't have that clip. Say: show my clips, to see them." if load() else "Your clips are empty. Select something and say: clip this.", "sad")
            return True
        if not dry:
            ok = paste(c); st.acted = True
            if not ok:
                st.say("The clipboard was busy. Try again.", "sad"); return True
        st.say(f"Pasted clip {k}.", "happy")
        return True

    m = OUR_CLIP_COPY.match(p)
    if m:
        c, k = pick(m.group("which"), m.group("n"))
        print(f"\n> {command}   (clip {k} to the Windows clipboard)")
        if not c:
            st.say("I don't have that clip.", "sad"); return True
        if not dry: to_windows(c)
        st.say(f"Clip {k} is on the clipboard. Press control V where you want it.", "happy")
        return True

    if OUR_CLIP_SHOW.match(p):
        n = len(load())
        print(f"\n> {command}   (clip shelf: {n})")
        if not dry: zoomer._send({"cmd": "clips", "op": "show"})
        st.say(f"Here are your {n} clips. Click one to paste it, or drag it where you want it." if n else
               "No clips yet. Select something and say: clip this. Or say: clip the screen.", "happy")
        return True

    if OUR_CLIP_HIDE.match(p):
        print(f"\n> {command}   (clip shelf put away)")
        if not dry: zoomer._send({"cmd": "clips", "op": "hide"})
        st.say("Put them away.", "happy")
        return True

    m = OUR_CLIP_READ.match(p)
    if m:
        if m.group("all"):
            items = ordered()[:8]
            print(f"\n> {command}   (reading {len(items)} clips)")
            st.say(" ".join(describe(c, i) + "." for i, c in enumerate(items, 1))[:900] if items else "Your clips are empty.", "heard")
            return True
        c, k = pick(m.group("which"), m.group("n"))
        print(f"\n> {command}   (read clip {k})")
        st.say(describe(c)[:900] if c else "I don't have that clip.", "heard")
        return True

    m = OUR_CLIP_DEL.match(p)
    if m:
        c, k = pick(m.group("which"), m.group("n"))
        print(f"\n> {command}   (delete clip {k})")
        if not c:
            st.say("I don't have that clip.", "sad"); return True
        if not dry:
            items = [x for x in load() if x["id"] != c["id"]]
            if c.get("file") and not any(x.get("file") == c["file"] for x in items):
                try: os.remove(c["file"])
                except OSError: pass
            save(items); _refresh()
        st.say(f"Clip {k} is gone.", "happy")
        return True

    m = OUR_CLIP_PIN.match(p)
    if m:
        c, k = pick(m.group("which"), m.group("n"))
        print(f"\n> {command}   ({'unpin' if m.group('un') else 'pin'} clip {k})")
        if not c:
            st.say("I don't have that clip.", "sad"); return True
        if not dry:
            items = load()
            for x in items:
                if x["id"] == c["id"]: x["pin"] = not m.group("un")
            save(items); _refresh()
        st.say(f"Clip {k} {'can scroll off again' if m.group('un') else 'is pinned. It stays until you delete it'}.", "happy")
        return True

    if OUR_CLIP_CLEAR.match(p):
        items = load()
        print(f"\n> {command}   (clear {len(items)} clips)")
        if not items:
            st.say("There are no clips to clear.", "heard"); return True
        if dry or not st.confirm(f"Throw away all {len(items)} clips"):
            st.say("Kept them.", "heard"); return True
        for c in items:
            if c.get("file"):
                try: os.remove(c["file"])
                except OSError: pass
        save([]); _refresh(); st.say("All your clips are cleared.", "happy")
        return True

    m = OUR_CLIP_WATCH.match(p)
    if m:
        on = not (m.group("off") or m.group("off2") or m.group("off3") or (m.group("onoff") or "").lower() == "off")
        print(f"\n> {command}   (keep every copy: {'on' if on else 'off'})")
        if save_settings and not dry: save_settings({"clips_watch": on})
        st.say(f"Okay. My clips works like your {'Mac' if P.name == 'mac' else 'Windows'} clipboard: everything you copy lands there, and a clip you paste stays ready for {'Cmd' if P.name == 'mac' else 'Ctrl'}+V." if on
               else "Okay. My clips is separate now: only what you clip goes in, and pasting a clip puts your clipboard back.", "happy")
        return True
    return False
