"""Tiny client for OK Zoomer's AI Follow channel (JSON over UDP on 127.0.0.1)."""
import json
import os
import socket
import subprocess
import sys
import time

tint = None      # the colour of the brain in use, (r, g, b): shown when it connects and while it is thinking
presence = 2     # how visible Bubbl is, 0..4 (the "presence" setting): 0 works out of sight, 4 is front and centre
last_text = ""   # what the bubble was last told to say, and whether that was a step of a job being narrated ("step")
last_kind = ""
last_at = 0.0
topic = None     # name of the icon for what the current request is about (see topics.py); the bubble shows it until this is cleared
PORT = int(os.environ.get("FREEFALL_PORT", 47800))   # the same variable moves OK Zoomer, so a test copy can run beside an installed one


def _send(msg, timeout=0.3):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(json.dumps(msg).encode("utf-8"), ("127.0.0.1", PORT))
        return json.loads(s.recvfrom(4096)[0].decode("utf-8"))
    except (socket.timeout, OSError, ValueError):
        return None
    finally:
        s.close()


def ping():
    return _send({"cmd": "ping"})


def lens_on(rect, timeout=1.2):
    """Wait until the lens is actually on rect (raw pixels l, t, r, b), so the person sees the place before anything is
    clicked there, at any pace. True when it got there; False with no lens showing, or after timeout."""
    end = time.monotonic() + timeout; l, t, r, b = rect; showing = False
    while time.monotonic() < end:
        ln = (_send({"cmd": "ping"}) or {}).get("lens")
        if ln:
            showing = True; x, y = ln["at"]
            if abs(x - (l + r) / 2) <= max(12, (r - l) / 4) and abs(y - (t + b) / 2) <= max(12, (b - t) / 4):
                return True                        # settled on the middle of it, not just touching its edge
        elif not showing and time.monotonic() > end - timeout + 0.3:
            return False                           # no lens came up at all (out of sight, or no OK Zoomer): nothing to wait for
        time.sleep(0.025)
    return False


def splash(label="Bubbl"):
    """A drop hits the screen and a wake races out to the edges."""
    return _send({"cmd": "splash", "label": label})


def bubble(text="", state="idle", ttl=15, at=None, avoid=None, heard=None, mark=None):
    """Bubbl's home bubble. No text: a small clear bubble. Text: it stretches and tints dark to show it.
    ttl is seconds until it hides on its own, so a crashed steerer never leaves it on screen.
    heard: what the person said, shown on its own grey line with a microphone above the reply ("" clears it;
    None keeps the line already showing, so a reply lands under the words it answers)."""
    global last_text, last_kind, last_at
    if presence <= 0 and state in ("working", "thinking"):
        text = ""                                  # out of sight: no running commentary, only the result at the end
    last_text, last_kind, last_at = text, "", time.monotonic()
    msg = {"cmd": "bubble", "text": text, "state": state, "ttl": ttl}
    if topic:
        msg["icon"] = topic
    if tint and state in ("thinking", "linked"):
        msg["tint"] = [int(v) for v in tint]
    if avoid is not None and text:
        msg["avoid"] = [int(v) for v in avoid]     # a text box on screen that the words must not cover
    if at is not None:
        msg["at"] = [int(at[0]), int(at[1])]       # park the bubble at this spot on screen until bubble_home()
    if heard is not None:
        msg["heard"] = str(heard)[:300]
    if mark:
        msg["mark"] = str(mark)                    # "paused" or "muted": the small bubble keeps that sign until it is over
    return _send(msg)


def bubble_reset():
    """Put the bubble back where it starts (the middle of the screen, above the taskbar), and keep it there."""
    return _send({"cmd": "bubble", "text": "", "state": "happy", "ttl": 15, "unpin": True, "reset_home": True})


def bubble_home():
    """Send a parked bubble back to where it lives."""
    return _send({"cmd": "bubble", "text": "", "state": "listening", "ttl": 15, "unpin": True})


def level(v):
    """How loud the microphone is right now, 0..1. Sent many times a second while someone is talking, so it does not wait for an answer."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(json.dumps({"cmd": "level", "v": round(float(v), 3)}).encode("utf-8"), ("127.0.0.1", PORT))
        s.close()
    except OSError:
        pass


def bubble_hide():
    return _send({"cmd": "bubble", "hide": True})


def panel(page="settings", section=None):
    """Open Bubbl's bubble menu on "settings" or "faq", scrolled to a section of Settings ("ai", "pictures") if given."""
    return _send({"cmd": "panel", "page": page, **({"section": section} if section else {})})


def panel_close():
    return _send({"cmd": "panel", "close": True})


def focus(rect=None, x=None, y=None, label="", zoom=None, hold=2.5, color=None, ripple=False):
    """Point the lens at a screen rectangle [left, top, right, bottom] or a point, in raw screen pixels."""
    global last_kind
    if presence <= 1:
        # Quiet or out of sight: no lens swooping over the screen. Quiet still says each step in the bubble.
        if label:
            bubble(label, "working", ttl=20); last_kind = "step"
        return None
    msg = {"cmd": "focus", "label": label, "hold": hold}
    if presence >= 3:
        # Show me / front and centre: closer, longer, and a ripple on every target so nobody misses it.
        msg["hold"] = hold * (1.4 if presence == 3 else 1.8); msg["boost"] = 1.35 if presence == 3 else 1.8; ripple = True
    if rect is not None:
        msg["rect"] = [int(v) for v in rect]
    if x is not None and y is not None:
        msg["x"], msg["y"] = int(x), int(y)
    if zoom:
        msg["zoom"] = zoom
    if color:
        msg["color"] = color
    if ripple:
        msg["ripple"] = True
    return _send(msg)


def zoomcard(rect, label="", ttl=40):
    """A close-up of part of the screen [left, top, right, bottom] in raw pixels: outlined where it is, shown large and sharp in a card with an X."""
    return _send({"cmd": "zoomcard", "rect": [int(v) for v in rect], "label": str(label)[:90], "ttl": ttl}, timeout=1.0)


def spot(items, ttl=14, dim=0.62):
    """Show, don't do: dim the screen and light up rectangles. items: [{"rect": [l, t, r, b], "text": "a few words", "n": step number or 0}]."""
    return _send({"cmd": "spot", "items": [{"rect": [int(v) for v in i["rect"]], "text": str(i.get("text", "")), "n": int(i.get("n", 0))} for i in items][:8],
                  "ttl": ttl, "dim": dim})


def wrap(rect, label="", ttl=20):
    """Wrap the bubble round a box on screen (raw pixels), with a few words on a tab above it. Clear it with spot_clear()."""
    return _send({"cmd": "wrap", "rect": [int(v) for v in rect], "label": label, "ttl": ttl})


def sketch(op="open", shapes=(), text="", ttl=600):
    """The drawing bubble: a card of simple shapes that the lens keeps. op is open, add (shapes: [{"kind", "colour", "size", "label"}]),
    label (text), undo, clear or close."""
    return _send({"cmd": "sketch", "op": op, "shapes": list(shapes)[:12], "text": text, "ttl": ttl}, timeout=0.5)


def showing():
    """What the big overlay is showing right now: "sketch", "diagram", "spot", "cover" or ""."""
    return (ping() or {}).get("showing", "")


def model(kind, dims, label="", hint="", ttl=60, colour=None):
    """A simple solid turning in a bubble on screen. kind: box, cylinder, cone, sphere, tube. dims in mm: x, y, z or r, h, r2, inner."""
    msg = {"cmd": "model", "kind": kind, "dims": dims, "label": label, "hint": hint, "ttl": ttl}
    if colour: msg["colour"] = list(colour)
    return _send(msg)


def frame(rect, hint="", ttl=25, new=False, below=None):
    """An outline round a box on screen (raw pixels) with a few words outside it and an X on its corner: shown while dictating into it.
    The answer says whether the X has been pressed ("closed")."""
    msg = {"cmd": "frame", "rect": [int(v) for v in rect], "hint": hint, "ttl": ttl, "new": bool(new)}
    if below is not None: msg["below"] = int(below)                 # the bottom of the window: the hint goes under it, off the app's own bars
    return _send(msg)


def spot_clear():
    return _send({"cmd": "spot", "clear": True})


def diagram(title, nodes, links=(), ttl=60):
    """An explainer diagram on screen. nodes: [{"id", "label", "note"}], links: [[from id, to id, label]]. No links means steps in order."""
    return _send({"cmd": "diagram", "title": title, "nodes": list(nodes)[:12], "links": [list(l) for l in links][:24], "ttl": ttl})


def awake(left, total=300.0):
    """Awake for `left` more seconds (a ring round the bubble that empties as it runs out), or asleep (left 0)."""
    return _send({"cmd": "awake", "left": max(0.0, float(left)), "total": max(1.0, float(total))})


def coin(result, finish="silver", sound=False):
    """The bubble turns into the coin and tosses it; it lands on `result` ("heads" or "tails")."""
    return _send({"cmd": "coin", "result": result, "finish": finish, "sound": bool(sound)})


def setup_end():
    """The short card at the end of setup: what it listens for, what it keeps and sends, where to find more."""
    return _send({"cmd": "setup_end"})


def release():
    return _send({"cmd": "release"})


_JOB = []


def _tie_to_me(proc):
    """Put a lens this process started into a Windows job that is closed, and so ended, when this process ends."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.CreateJobObjectW.restype = wintypes.HANDLE
        job = k.CreateJobObjectW(None, None)

        class BASIC(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                        ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class EXT(ctypes.Structure):
            _fields_ = [("basic", BASIC), ("io", IO), ("pm", ctypes.c_size_t), ("jm", ctypes.c_size_t), ("ppm", ctypes.c_size_t), ("pjm", ctypes.c_size_t)]

        info = EXT(); info.basic.LimitFlags = 0x2000                     # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        k.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(proc._handle)))
        _JOB.append(job)                                                  # kept open as long as this process lives
    except Exception:
        pass


def ensure_running():
    """Start OK Zoomer from source (quietly, in the tray) if nothing answers on the port."""
    if ping():
        return True
    if getattr(sys, "frozen", False):
        cmd, cwd = [sys.executable, "--zoomer", "--tray"], os.path.dirname(sys.executable)   # installed: one exe plays both parts
    else:
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "magnifier.py")
        exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        cmd, cwd = [exe if os.path.exists(exe) else sys.executable, script, "--tray"], os.path.dirname(script)
    proc = subprocess.Popen(cmd, cwd=cwd, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    if PORT != 47800:
        _tie_to_me(proc)        # a test copy's lens goes when the test copy does: never a second bubble left on their screen (2026-12-18)
    for _ in range(40):
        time.sleep(0.2)
        if ping():
            return True
    return False


SHOWN = {"last": None, "window_until": 0.0}     # the last thing shown (for "open that in a window"), and a window asked for


def want_window(seconds=90.0):
    """The next answer goes into a window of its own ("show the weather in a separate window")."""
    import time
    SHOWN["window_until"] = time.monotonic() + seconds


def window(title, text, source="", url="", image=""):
    """A result in a window of its own, which the person can move, keep, copy from and close."""
    SHOWN["window_until"] = 0.0
    return _send({"cmd": "window", "title": str(title)[:160], "text": str(text)[:20000], "source": str(source)[:80], "url": str(url)[:400], "image": str(image or "")[:400]}, timeout=1.0)


def window_last():
    """Open the last thing Bubbl showed in a window. Returns what it opened ("answer", "picture") or ''."""
    last = SHOWN["last"]
    if not last:
        return ""
    if last[0] == "video":
        video("show", last[1].get("path", ""), prompt=last[1].get("prompt", ""))
    elif last[0] == "picture":
        picture("show", last[1].get("path", ""), prompt=last[1].get("prompt", ""), note=last[1].get("note", ""))
    else:
        window(**last[1])
    return last[0]


def answer(title, text, source="", url="", image="", ttl=30):
    """A quick answer in a glass card by the bubble: a title, a few sentences, a picture if there is one, where it came from.
    Right after "... in a separate window", it goes to a window instead."""
    import time
    SHOWN["last"] = ("answer", {"title": str(title), "text": str(text), "source": str(source), "url": str(url), "image": str(image or "")})
    if SHOWN["window_until"] > time.monotonic():
        return window(title, text, source, url, image)
    return _send({"cmd": "answer", "title": str(title)[:80], "text": str(text)[:900], "source": str(source)[:80], "url": str(url)[:400],
                  "image": str(image or "")[:400], "ttl": float(ttl)}, timeout=1.0)


def answer_clear():
    return _send({"cmd": "answer", "clear": True})


def picture(op="show", path="", prompt="", note="", ref=""):
    """The Make a picture window: op "show" (a finished picture, with save, copy and open), "open" (empty, to type into),
    "pick" (open it and ask for a file), "busy" (making one now), "error" (note says why)."""
    if op == "show" and path:
        SHOWN["last"] = ("picture", {"path": str(path), "prompt": str(prompt), "note": str(note)}); SHOWN["window_until"] = 0.0
    return _send({"cmd": "picture", "op": op, "path": str(path)[:500], "prompt": str(prompt)[:600], "note": str(note)[:400], "ref": str(ref)[:500]}, timeout=1.0)


def gaze(op, x=None, y=None, n=0, of=0, text=""):
    """Eye-tracking marks: op "target" (a calibration dot at raw pixels x, y), "dot" (where the eyes are), "clear"."""
    msg = {"cmd": "gaze", "op": op}
    if x is not None:
        msg.update({"x": int(x), "y": int(y)})
    if n:
        msg.update({"n": int(n), "of": int(of)})
    if text:
        msg["text"] = str(text)[:80]
    return _send(msg)


def in_window():
    """Was a window asked for ("... in a new window")? Then a made picture or video opens in its window, not in the bubble."""
    import time
    return SHOWN["window_until"] > time.monotonic()


def media(op="show", kind="picture", path="", prompt="", note=""):
    """A made picture or video shown INSIDE the bubble (the default): op "show" (kind picture|video), "busy" (being made:
    note says what, the bubble counts the seconds), "clear". Icons under it: save, copy, open in a window, use as reference, close."""
    if op == "show" and path:
        SHOWN["last"] = (kind, {"path": str(path), "prompt": str(prompt), "note": str(note)}); SHOWN["window_until"] = 0.0
    return _send({"cmd": "media", "op": op, "kind": kind, "path": str(path)[:500], "prompt": str(prompt)[:600], "note": str(note)[:200]}, timeout=1.0)


def video(op="show", path="", prompt="", note=""):
    """The video window: op "show" (a finished MP4: play, save, open folder), "busy" (being made; note says how long so far), "error"."""
    if op == "show" and path:
        SHOWN["last"] = ("video", {"path": str(path), "prompt": str(prompt)}); SHOWN["window_until"] = 0.0
    return _send({"cmd": "video", "op": op, "path": str(path)[:500], "prompt": str(prompt)[:600], "note": str(note)[:400]}, timeout=1.0)


def lens_shape(spec=None):
    """Give the lens any outline: circle, square, rectangle, heart, star:7, polygon:6, text:B, svg:<path data>. None asks what it is now."""
    msg = {"cmd": "lens_shape"}
    if spec is not None:
        msg["shape"] = str(spec)[:12000]
    return _send(msg, timeout=1.5)


def readalong(target=None, heard="", final=False, title="Say this:", listening=False, clear=False, mic="", skip=False, free=False):
    """A sentence Bubbl asked for, filling in word by word in the bubble as it is heard, with what was actually heard under
    it (live, wrong words and all). final=True: the finished result and a short verdict. clear=True takes it away.
    mic: which microphone it is listening on, shown under the title. skip: a Skip setup button on the card.
    free=True: no sentence asked for; the card shows the words as they are heard (an answer in the person's own words).
    Returns the alignment (see readalong.align), or None when cleared."""
    if not clear and free:
        words = [[w, "said"] for w in str(heard or "").split()][-40:] or [["...", "todo"]]
        _send({"cmd": "read", "title": str(title)[:60], "words": words, "heard": [], "final": bool(final), "note": "", "listening": bool(listening),
               "mic": str(mic or "")[:80], "skip": bool(skip), "free": True}, timeout=0.5)
        return None
    if clear or not target:
        _send({"cmd": "read", "clear": True}); return None
    import readalong as ra
    r = ra.align(target, heard, final)
    _send({"cmd": "read", "title": str(title)[:60], "words": r["words"][:60], "heard": r["heard"][:60], "final": bool(final),
           "note": ra.verdict(r) if final else "", "listening": bool(listening), "mic": str(mic or "")[:80], "skip": bool(skip)}, timeout=0.5)
    return r



def tag(text, ttl=7.0):
    """A small quiet tag under the bubble, like "1,240 tokens, about 0.4 cents"."""
    return _send({"cmd": "tag", "text": str(text)[:80], "ttl": float(ttl)}, timeout=0.3)
