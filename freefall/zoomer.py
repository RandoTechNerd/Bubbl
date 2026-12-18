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


def splash(label="Bubbl"):
    """A drop hits the screen and a wake races out to the edges."""
    return _send({"cmd": "splash", "label": label})


def bubble(text="", state="idle", ttl=15, at=None, avoid=None):
    """Bubbl's home bubble. No text: a small clear bubble. Text: it stretches and tints dark to show it.
    ttl is seconds until it hides on its own, so a crashed steerer never leaves it on screen."""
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
    return _send(msg)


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


def panel(page="settings"):
    """Open Bubbl's bubble menu on "settings" or "faq"."""
    return _send({"cmd": "panel", "page": page})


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


def release():
    return _send({"cmd": "release"})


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
    subprocess.Popen(cmd, cwd=cwd, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    for _ in range(40):
        time.sleep(0.2)
        if ping():
            return True
    return False
