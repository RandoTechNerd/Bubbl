"""The webcam window: a live picture of you with anything on you that was asked for: a hat, a beard, armor, blue hair, a name tag, a picture.

It runs as a program of its own, started by freefall/webcam.py ("put a wizard hat on me"), so nothing here can hold Bubbl up. Four
things run side by side, and none ever waits for another without a limit:

    the window      draws the newest picture, whatever the others are doing
    the camera      opens it, reads it, and opens it again if it stops
    the finders     Google's MediaPipe models, on this computer: faces always, and bodies, hands, things or the outline of a person only while
                    something worn calls for them (each is fetched once, the first time)
    the link        one line of JSON per request from Bubbl, one line back. If Bubbl goes away, the window closes.

It finds faces and never knows whose they are: a name tag is what was asked for, and it stays with the face it was put on by
watching where that face goes. Frames are looked at and dropped. Nothing is recorded, saved or sent, and the camera closes
when the window does.

By hand, without Bubbl:  python mag/webcam_view.py [--source video.avi] [--hat wizard] [--tag Dana] [--picture file.png]
"""
import argparse
import json
import math
import os
import random
import re
import socket
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR"); os.environ.setdefault("GLOG_minloglevel", "2")

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QMenu, QPushButton, QVBoxLayout, QWidget

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in (ROOT, os.path.join(ROOT, "freefall")):                  # from the source copy: Bubbl's other files are in these two
    if os.path.isdir(_d) and _d not in sys.path: sys.path.insert(0, _d)

import webcam_looks as looks
from mag import webcam_hats as hats, webcam_wear as wear

MAX_FACES = 6
AWAY = 300.0          # a hat or a tag waits this long for a face that left
SHOW_AFTER_LOST = 0.35  # and is still drawn this long when the face model misses a few frames
DRAW_LIMIT = 8.0      # seconds a drawing may take to be made
FOV = 63.0            # the camera MediaPipe's face matrices are worked out for (its default, top to bottom, in degrees)
RIMS = [(125, 211, 252), (196, 181, 253), (249, 168, 212), (253, 186, 116), (134, 239, 172)]


# ------------------------------------------------------------------ where a face is
class Pose:
    """A face in the picture's pixels: seat (where a hat's brim sits), up (which way the head points), width, middle, chin."""
    __slots__ = ("seat", "up", "width", "middle", "chin", "pins")

    def __init__(self, seat, up, width, middle, chin, pins=None):
        self.seat, self.up, self.width, self.middle, self.chin = seat, up, width, middle, chin
        self.pins = pins                         # the points that bend a drawing onto this face (webcam_wear.PINS), or None

    @property
    def tilt(self):
        """Degrees, clockwise on the screen."""
        return math.degrees(math.atan2(self.up[0], -self.up[1]))

    def numbers(self):
        return [*self.seat, *self.up, self.width, *self.middle, *self.chin]

    @classmethod
    def of(cls, n):
        k = math.hypot(n[2], n[3]) or 1.0
        return cls((n[0], n[1]), (n[2] / k, n[3] / k), n[4], (n[5], n[6]), (n[7], n[8]))


def pose_of(marks, matrix, w, h):
    """From MediaPipe's landmarks (0..1) and, when there is one, its 4 x 4 face matrix (a head in centimetres, in front of the
    camera). The matrix keeps a hat on when the head turns or nods, where flat landmarks squash. None when it makes no sense."""
    pt = lambda i: (marks[i].x * w, marks[i].y * h)
    fore, chin, a, b = pt(10), pt(152), pt(234), pt(454)
    tall = math.dist(fore, chin); wide = max(math.dist(a, b), tall * 0.72)          # a face turned sideways is narrower; its head is not
    if not (4 < tall < 8 * h) or wide < 4:
        return None
    middle = ((fore[0] + chin[0]) / 2, (fore[1] + chin[1]) / 2)
    up = ((fore[0] - chin[0]) / tall, (fore[1] - chin[1]) / tall)
    seat = (fore[0] + up[0] * tall * 0.04, fore[1] + up[1] * tall * 0.04)
    if matrix is not None:
        f = h / 2 / math.tan(math.radians(FOV / 2))

        def shown(x, y, z):
            X, Y, Z = (sum(matrix[r][c] * v for c, v in enumerate((x, y, z, 1.0))) for r in range(3))
            return (w / 2 + f * X / -Z, h / 2 - f * Y / -Z, -Z) if Z < -1 else None
        s, t = shown(0, 8.6, 1.5), shown(0, 13.6, 1.5)
        if s and t:
            k = math.dist(s[:2], t[:2]); size = 15.6 * f / s[2]
            if k > size * 0.08 and math.dist(s[:2], seat) < wide * 0.6 and 0.5 < size / wide < 2:     # agrees with the landmarks: use it
                seat, up, wide = s[:2], ((t[0] - s[0]) / k, (t[1] - s[1]) / k), size
    return Pose(seat, up, wide, middle, chin, _pins(marks, w, h))


def _pins(marks, w, h):
    import numpy as np
    return np.array([(marks[i].x * w, marks[i].y * h) for i in wear.PINS], np.float32) if len(marks) > 454 else None


class Smooth:
    """The 1-euro filter over a pose, in faces rather than pixels: steady when the head is still, quick when it moves."""

    def __init__(self):
        self.x = self.dx = self.t = None; self.pins = Steady()

    def __call__(self, t, pose):
        pins = self.pins(t, pose.pins, pose.width) if pose.pins is not None else None; got = self._still(t, pose); got.pins = pins
        return got

    def _still(self, t, pose):
        x = pose.numbers(); scale = max(1.0, pose.width)
        if self.x is None or t - self.t > 0.5:
            self.x, self.dx, self.t = x, [0.0] * len(x), t
            return pose
        dt = max(1e-3, t - self.t); self.t = t
        a = lambda cut: 1 / (1 + 1 / (2 * math.pi * cut * dt))
        for i, v in enumerate(x):
            unit = 1.0 if i in (2, 3) else scale
            d = (v - self.x[i]) / dt / unit
            self.dx[i] += a(1.0) * (d - self.dx[i])
            self.x[i] += a(1.6 + 6.0 * abs(self.dx[i])) * (v - self.x[i])
        return Pose.of(self.x)


class Steady:
    """The same filter for many points at once (n x 2): the pins of a face, the joints of a body, a hand."""

    def __init__(self, keen=1.0): self.x = self.dx = self.t = None; self.keen = keen

    def __call__(self, t, x, scale):
        import numpy as np
        x = np.asarray(x, float); scale = max(1.0, scale)
        if self.x is None or t - self.t > 0.5 or self.x.shape != x.shape:
            self.x, self.dx, self.t = x.copy(), np.zeros_like(x), t; return x
        dt = max(1e-3, t - self.t); self.t = t; a = lambda cut: 1 / (1 + 1 / (2 * math.pi * cut * dt))
        self.dx += a(1.0) * ((x - self.x) / dt / scale - self.dx)
        self.x = self.x + a(self.keen * (1.8 + 7.0 * np.abs(self.dx))) * (x - self.x); return self.x


class Calm:
    """Steady for several bodies or hands, each followed by one of its points."""

    def __init__(self, point): self.point, self.on = point, []

    def __call__(self, t, many, scale):
        import numpy as np
        self.on = [o for o in self.on if t - o[1] < 0.5]; out = []; free = list(self.on)
        for x in many:
            size = scale(x); o = min(free, key=lambda o: math.dist(o[2], x[self.point, :2]), default=None)
            if o is None or math.dist(o[2], x[self.point, :2]) > 1.2 * size: o = [Steady(1.2), t, None]; self.on.append(o)
            else: free.remove(o)
            o[1], o[2] = t, tuple(x[self.point, :2]); y = o[0](t, x[:, :2], size); out.append(np.c_[y, x[:, 2:]] if x.shape[1] > 2 else y)
        return out


# ------------------------------------------------------------------ who wears what
class Face:
    def __init__(self, n):
        self.n = n; self.pose = None; self.seen = 0.0; self.smooth = Smooth(); self.wears = {}       # {"hat": .., "tag": .., "picture": ..}


class Scene:
    """The faces in view and what each one wears. No camera, no window: tests feed it made-up faces."""

    def __init__(self):
        self.faces = []; self.waiting = []; self.corner = None; self.order = []; self._n = 0
        self.everyone = {}                       # what a face that turns up later gets too ("give everyone a crown")
        self.held = []                           # what goes to whoever has a thing ("tag the person who has the ball"): {"thing", "wears", "on", "next", "since", "seen"}
        self.seen = wear.Seen(); self.outline = None; self._bodies, self._hands = Calm(0), Calm(0)

    # ---- the faces
    def feed(self, now, poses, outline=None):
        seen = poses if isinstance(poses, wear.Seen) else wear.Seen(poses); poses = seen.faces; self.outline = outline
        seen.bodies = self._bodies(now, seen.bodies, lambda b: max(30.0, math.dist(b[11, :2], b[12, :2])))
        hands = self._hands(now, [p for p, _ in seen.hands], lambda p: max(15.0, math.dist(p[0], p[9]))); seen.hands = [(p, side) for p, (_, side) in zip(hands, seen.hands)]; self.seen = seen
        poses = sorted(poses, key=lambda p: -p.width)[:MAX_FACES]
        self.faces = [f for f in self.faces if now - f.seen < (AWAY if f.wears else 2.0)]
        free = list(range(len(poses))); got = []
        near = sorted((math.dist(f.pose.middle, p.middle) / max(1.0, min(f.pose.width, p.width)), fi, pi)
                      for fi, f in enumerate(self.faces) for pi, p in enumerate(poses))
        used = set()
        for d, fi, pi in near:
            f = self.faces[fi]; reach = 1.0 + 2.5 * min(1.0, now - f.seen)            # the longer it was gone, the further it may have gone
            if fi not in used and pi in free and d <= reach:
                used.add(fi); free.remove(pi); got.append((f, poses[pi]))
        for pi in list(free):                    # back from out of view: the one that left takes its things up again
            gone = [f for i, f in enumerate(self.faces) if i not in used and f.wears and now - f.seen > 0.5]
            if gone:
                f = max(gone, key=lambda g: g.seen); used.add(self.faces.index(f)); free.remove(pi); got.append((f, poses[pi]))
        for pi in free:
            self._n += 1; f = Face(self._n); f.wears.update({k: dict(v) for k, v in self.everyone.items()}); self.faces.append(f); got.append((f, poses[pi]))
        for f, p in got:
            f.pose = f.smooth(now, p); f.seen = now
        self._pass_on(now)
        if self.waiting and got:
            todo, self.waiting = self.waiting, []
            for op in todo:
                self.do(op, now)                 # (a request is looked over before it waits, so nothing odd is found out here)

    def _pass_on(self, now):
        """Whoever has the ball now gets what goes with it. A moment's doubt changes nothing."""
        fs = self.here(now)
        for h in self.held:
            there = any(n == h["thing"] for n, _, _ in self.seen.things); i = wear.holder(h["thing"], self.seen, [f.pose for f in fs]) if there else None
            if there: h["seen"] = now
            f = fs[i] if i is not None else None
            if f is h["on"] or f is not h["next"]: h["next"], h["since"] = f, now
            elif now - h["since"] > (0.25 if f is not None else 1.2): h["on"] = f

    def worn(self, f):
        """Everything this face wears, what came with a ball included."""
        out = f.wears
        for h in self.held:
            if h["on"] is f: out = {**out, **h["wears"]}
        return out

    def _all(self):
        return [f.wears for f in self.faces] + [h["wears"] for h in self.held] + [self.everyone]

    def needs(self):
        """Which finders what is worn calls for."""
        out = {"things", "body"} if self.held else set()
        for w in self._all():
            for k, v in w.items():
                if k.startswith("look:"): out |= v["worn"].needs
        for o in self.waiting:
            if o.get("worn"): out |= o["worn"].needs
        return out

    def wanted_things(self):
        return {h["thing"] for h in self.held} | {p.places[0][6:] for w in self._all() for k, v in w.items() if k.startswith("look:") for p in v["worn"].pieces if p.places[0].startswith("thing:")}

    def colors(self, now):
        """The color changes to make in the picture: [(jobs, where that head is, what is kept from frame to frame)]."""
        return [(v["worn"].colors, f.pose.middle, v.setdefault("kept", {})) for f in self.here(now) for k, v in self.worn(f).items() if k.startswith("look:") and v["worn"].colors]

    def names(self):
        """What is on, in words, for Bubbl: it makes "take the beard off" clear."""
        out = [k[5:] if k.startswith("look:") else {"hat": hats.NAMES.get(v.get("kind"), "a hat").split(" ", 1)[-1], "tag": "name tag"}.get(k, k) for w in self._all()[:-1] for k, v in w.items()]
        return sorted(set(out + (["picture"] if self.corner else [])))

    def here(self, now):
        """The faces in view, left to right."""
        return sorted((f for f in self.faces if f.pose and now - f.seen < 0.8), key=lambda f: f.pose.middle[0])

    def pick(self, who, now):
        """The faces meant by 'me' (the biggest), 'all', 'left', 'right', 'middle' or a name on a tag."""
        fs = self.here(now)
        if not fs or who == "all":
            return fs
        if who == "left": return fs[:1]
        if who == "right": return fs[-1:]
        if who == "middle": return [fs[len(fs) // 2]]
        if who in ("", "me", None): return [max(fs, key=lambda f: f.pose.width)]
        return [f for f in fs if (f.wears.get("tag") or {}).get("text", "").lower() == str(who).lower()]

    # ---- the requests
    def do(self, op, now):
        """Carry out one request. Returns the words to say."""
        kind, who = op.get("op"), op.get("who") or "me"
        if kind == "off":
            return self.off(op.get("what") or "last", who, now)
        if kind == "next":
            return self.next_hat(now)
        if kind == "size":
            return self.resize(op, now)
        if kind == "picture" and op.get("place") == "corner":
            self.corner = {"image": op["image"], "size": 1.0}; self._worn("picture")
            return "It's in the corner of your webcam."
        if kind not in ("hat", "tag", "picture", "look") or kind == "look" and op.get("worn") is None:
            return ""
        if str(who).startswith("has:"):
            return self.hold(who[4:], kind, op, now)
        if kind == "hat" and op.get("kind") and op["kind"] not in hats.NAMES:
            return "I don't have that hat."
        fs = self.pick(who, now)
        if not fs:
            if self.here(now):
                return f"I don't know which one is {who}. Say: tag me as {who}, first."
            if who not in ("me", "all", "left", "right", "middle"):
                return f"I can't see {who} right now."
            same = lambda o: (o["op"], o.get("who"), getattr(o.get("worn"), "name", "")); self.waiting = ([o for o in self.waiting if same(o) != same(op)] + [op])[-12:]
            return "I can't see a face yet. It goes on as soon as I do."
        if kind == "hat":
            style = op.get("kind") or ""
            for i, f in enumerate(fs):
                on = (f.wears.get("hat") or {}).get("kind")
                f.wears["hat"] = {"kind": style or random.choice([k for k in hats.GOOFY if k != on]), "size": 1.0}
            if who == "all": self.everyone["hat"] = dict(fs[0].wears["hat"])
            self._worn("hat")
            return f"There you go: {hats.NAMES[fs[0].wears['hat']['kind']]}{' each' if len(fs) > 1 and style else ''}." if style or len(fs) == 1 else "Hats for everyone."
        if kind == "tag":
            names = [str(n).strip()[:40] for n in op.get("names") or [] if str(n).strip()]
            if not names:
                return "What should the tag say?"
            if len(names) > 1 or who == "all":
                fs = self.here(now)
            for f, name in zip(fs, names):
                f.wears["tag"] = {"text": name}
            left = names[len(fs):]
            self._worn("tag")
            if left:
                return f"I put on {_list(names[:len(fs)])}, left to right. I only see {len(fs)} {'face' if len(fs) == 1 else 'faces'}, so {_list(left)} {'has' if len(left) == 1 else 'have'} no tag yet."
            return f"Tagged {_list(names)}" + (", left to right." if len(names) > 1 else ".")
        if kind == "look":
            worn = op["worn"]; key = "look:" + worn.name
            was = "look:" + str(op.get("replace") or ""); had = [w for w in self._all() if was in w]
            if had:                                              # the same thing changed ("make it purple"): on whoever wears it
                for w in had: w.pop(was); w[key] = {"worn": worn}
                self.order = [k for k in self.order if k != was]; self._worn(key); return op.get("words") or f"There you go: {worn.name}."
            for f in fs:
                old = [k for k in f.wears if k.startswith("look:") and k != key]
                for k in old[:max(0, len(old) - 7)]: f.wears.pop(k)
                f.wears[key] = {"worn": worn}
            if who == "all": self.everyone[key] = {"worn": worn}
            self._worn(key)
            return op.get("words") or f"There you go: {worn.name}."
        for f in fs:
            f.wears["picture"] = {"image": op["image"], "place": op.get("place") or "beside", "size": 1.0}
        if who == "all": self.everyone["picture"] = dict(fs[0].wears["picture"])
        self._worn("picture")
        return {"head": "It's on your head.", "face": "It's on your face."}.get(op.get("place"), "It's on your webcam, next to you.")

    def hold(self, thing, kind, op, now):
        """Something for whoever has the ball, the cup, the phone."""
        short = thing.split()[-1]
        if kind == "tag": item = {"text": ((op.get("names") or [""])[0].strip() or f"Has the {short}")[:40]}
        elif kind == "hat": item = {"kind": op.get("kind") or random.choice(hats.GOOFY), "size": 1.0}
        elif kind == "look": item = {"worn": op["worn"]}
        else: item = {"image": op["image"], "place": op.get("place") or "beside", "size": 1.0}
        key = "look:" + op["worn"].name if kind == "look" else kind; h = next((h for h in self.held if h["thing"] == thing), None)
        if h is None: h = {"thing": thing, "wears": {}, "on": None, "next": None, "since": now, "seen": None, "asked": now}; self.held = self.held[-3:] + [h]
        h["wears"][key] = item; self._worn(key)
        return f"Okay. It goes to whoever has the {short}, and moves when the {short} does."

    def _worn(self, kind):
        self.order = [k for k in self.order if k != kind] + [kind]

    def _match(self, what, on):
        """Which of the things that are on are meant by a word: "beard" is "look:purple beard"."""
        if what == "all": return set(on)
        if what in ("tag", "picture"): return {what} & on
        if "look:" + str(what) in on: return {"look:" + what}
        stem = lambda t: {re.sub(r"(?:es|s)$", "", w) for w in re.findall(r"[a-z]+", t.lower())} - {"the", "my", "a", "of", "color", "colour", "funny", "goofy", "silly"}
        want = stem(what); got = {"hat"} & on if want & set("hat crown beanie cap duck".split()) else set()
        for k in on:
            if not k.startswith("look:"): continue
            colors = {"hair" if c["recolor"] == "hair" else "clothes" for w in self._all() for kk, v in w.items() if kk == k for c in v["worn"].colors}
            if want & stem(k[5:]) or ("hair" in want and "hair" in colors) or (want & {"shirt", "cloth", "clothe", "top", "jacket", "sweater", "hoodie"} and "clothes" in colors): got.add(k)
        return got

    def off(self, what, who, now):
        key = lambda o: "look:" + o["worn"].name if o["op"] == "look" else o["op"]
        on = {k for w in self._all() for k in w} | ({"picture"} if self.corner else set()) | {key(o) for o in self.waiting}
        if what == "last":
            last = next((k for k in reversed(self.order) if k in on), next(iter(sorted(on)), "")); gone = {last} & on
        else: gone = self._match(what, on)
        if not gone:
            return "There's nothing on to take off." if what in ("all", "last", "") else f"There's no {'name tag' if what == 'tag' else what} on."
        some = self.pick(who, now) if who not in ("me", "all", "", None) else None        # "take the hat off Sam"; plain "take it off" clears it everywhere
        if some is not None and not any(k in f.wears for f in some for k in gone):
            return f"{who} isn't wearing that."
        for f in (self.faces if some is None else some):
            for k in gone: f.wears.pop(k, None)
        if some is None:
            for k in gone:
                self.everyone.pop(k, None)
                for h in self.held: h["wears"].pop(k, None)
            self.held = [h for h in self.held if h["wears"]]; self.waiting = [o for o in self.waiting if key(o) not in gone]; self.order = [k for k in self.order if k not in gone]
            if "picture" in gone: self.corner = None
        return "All clear." if what == "all" else "Off."

    def next_hat(self, now):
        with_hats = [f for f in self.here(now) if f.wears.get("hat")] or self.pick("me", now)
        if not with_hats:
            return self.do({"op": "hat", "kind": "", "who": "me"}, now)
        on = (with_hats[0].wears.get("hat") or {}).get("kind")
        kind = hats.ORDER[(hats.ORDER.index(on) + 1) % len(hats.ORDER)] if on else hats.ORDER[0]
        for f in with_hats:
            f.wears["hat"] = {"kind": kind, "size": (f.wears.get("hat") or {}).get("size", 1.0)}
        if "hat" in self.everyone: self.everyone["hat"]["kind"] = kind
        self._worn("hat")
        return f"How about {hats.NAMES[kind]}?"

    def resize(self, op, now):
        what = op.get("what") or "hat"; k = 1.25 if op.get("up") else 0.8
        keys = self._match(what, {k for w in self._all() for k in w} | ({"picture"} if self.corner else set())) - {"tag"}
        things = {id(w[x]): w[x] for w in self._all() for x in keys if x in w}; things.update({0: self.corner} if "picture" in keys and self.corner else {})
        if not things:
            return f"There's no {what} on."
        for t in things.values(): t["size"] = min(3.0, max(0.4, t.get("size", 1.0) * k))
        for x in {id(t["worn"]): t["worn"] for t in things.values() if "worn" in t}.values(): x.grow(k)
        return "Bigger." if op.get("up") else "Smaller."


def _list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# ------------------------------------------------------------------ drawing
def draw_scene(p, scene, now, w, h):
    """Everything worn, in the picture's own pixels (w x h)."""
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
    near = [f for f in scene.faces if f.pose and now - f.seen < SHOW_AFTER_LOST]; poses = [f.pose for f in near]; made = lambda on: [v["worn"] for k, v in on.items() if k.startswith("look:")]
    showing = [(f, on) for f, on in sorted(((f, scene.worn(f)) for f in near), key=lambda x: x[0].pose.width) if on]                    # the nearest on top
    if scene.outline is not None and any(x.behind for _, on in showing for y in made(on) for x in y.pieces):
        layer = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied); layer.fill(0); q = QPainter(layer); q.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform)
        for f, on in showing: wear.draw_look(q, made(on), f.pose, f.pose.pins, scene.seen, now, w, h, True, [o for o in poses if o is not f.pose])
        q.end(); p.drawImage(0, 0, wear.behind(layer, scene.outline, max(poses, key=lambda o: o.width), w, h, scene.seen.bodies))
    for f, on in showing:
        pic = on.get("picture")
        if pic: _draw_picture(p, f.pose, pic, w, h)
        if made(on): wear.draw_look(p, made(on), f.pose, f.pose.pins, scene.seen, now, w, h, False, [o for o in poses if o is not f.pose])
        if on.get("hat"): _draw_hat(p, f.pose, on["hat"], now)
    if scene.corner:
        img = scene.corner["image"]; k = scene.corner["size"] * 0.34 * h / max(1, img.height()); k = min(k, 0.6 * w / max(1, img.width()), 0.9 * h / max(1, img.height()))
        p.drawImage(QRectF(w - img.width() * k - 0.03 * h, 0.03 * h, img.width() * k, img.height() * k), img)
    for f, on in showing:                         # words last, so nothing covers them
        if on.get("tag"): _draw_tag(p, f.pose, on["tag"]["text"], RIMS[f.n % len(RIMS)], w, h)


def _draw_hat(p, pose, hat, now):
    img, seat, unit = hats.hat(hat["kind"]); k = pose.width / 2 * 1.04 * hat.get("size", 1.0)
    p.save(); p.translate(*pose.seat); p.rotate(pose.tilt)
    p.save(); p.scale(k / unit, k / unit); p.drawImage(QPointF(-seat.x(), -seat.y()), img); p.restore()
    if hat["kind"] == "propeller":
        p.scale(k, -k); hats.spin(p, now)
    p.restore()


def _draw_picture(p, pose, pic, w, h):
    img = pic["image"]; iw, ih = max(1, img.width()), max(1, img.height()); s = pic.get("size", 1.0)
    p.save()
    if pic["place"] == "head":                   # standing on the head, its lower edge a little below the hairline
        k = 1.3 * s * pose.width / iw; k = min(k, 1.7 * s * pose.width / ih)
        p.translate(*pose.seat); p.rotate(pose.tilt); p.drawImage(QRectF(-iw * k / 2, -ih * k + 0.14 * pose.width, iw * k, ih * k), img)
    elif pic["place"] == "face":
        k = max(1.25 * pose.width / iw, 1.45 * pose.width / ih) * s
        p.translate(*pose.middle); p.rotate(pose.tilt); p.drawImage(QRectF(-iw * k / 2, -ih * k / 2, iw * k, ih * k), img)
    else:                                        # beside: on the side with more room, kept inside the picture
        k = 1.15 * s * pose.width / max(iw, ih); x, y = pose.middle; pw, ph = iw * k, ih * k
        right = x < w / 2
        cx = x + (0.75 * pose.width + pw / 2) * (1 if right else -1)
        cx = min(max(cx, pw / 2), w - pw / 2) if pw < w else w / 2
        cy = min(max(y, ph / 2), h - ph / 2) if ph < h else h / 2
        p.drawImage(QRectF(cx - pw / 2, cy - ph / 2, pw, ph), img)
    p.restore()


def _draw_tag(p, pose, text, rim, w, h):
    size = max(13.0, min(h * 0.07, pose.width * 0.17)); font = QFont(); font.setBold(True); font.setPixelSize(int(size))
    fm = QFontMetricsF(font); text = fm.elidedText(text, Qt.TextElideMode.ElideRight, w * 0.8)
    bw, bh = fm.horizontalAdvance(text) + size * 1.3, size * 1.7
    x = min(max(pose.chin[0] - bw / 2, 4), max(4, w - bw - 4)); y = min(max(pose.chin[1] + size * 0.55, 4), h - bh - 4)
    p.setPen(QPen(QColor(*rim, 235), max(1.5, size * 0.09))); p.setBrush(QColor(8, 10, 16, 205)); p.drawRoundedRect(QRectF(x, y, bw, bh), bh / 2, bh / 2)
    p.setFont(font); p.setPen(QColor(238, 243, 249)); p.drawText(QRectF(x, y, bw, bh), Qt.AlignmentFlag.AlignCenter, text)


# ------------------------------------------------------------------ a made picture, ready to wear
def load_picture(path, side=900):
    """The picture as a QImage with a plain background cut away (Gemini's pictures have no see-through parts), or a reason why not.
    Returns (image, "") or (None, why)."""
    import cv2
    import numpy as np
    from PIL import Image
    try:
        if os.path.getsize(path) > 60_000_000:
            return None, "that picture is too big"
        with Image.open(path) as im:
            im.draft("RGB", (side * 2, side * 2)); im.thumbnail((side, side), Image.LANCZOS)
            a = np.array(im.convert("RGBA"))
    except Exception as e:
        return None, f"that file isn't a picture I can read ({type(e).__name__})"
    h, w = a.shape[:2]
    if h >= 8 and w >= 8 and a[..., 3].min() > 250:
        edge = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]]).astype(int); back = np.median(edge, axis=0)
        if (np.abs(edge - back).max(axis=1) < 26).mean() > 0.9:                       # one plain colour all the way round
            rgb = a[..., :3].copy(); mask = np.zeros((h + 2, w + 2), np.uint8)
            flags = 4 | (255 << 8) | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE
            step = max(1, min(h, w) // 40)
            for x, y in [(x, y) for x in range(0, w, step) for y in (0, h - 1)] + [(x, y) for y in range(0, h, step) for x in (0, w - 1)]:
                if not mask[y + 1, x + 1] and np.abs(rgb[y, x].astype(int) - back).max() < 26:
                    cv2.floodFill(rgb, mask, (x, y), 0, (24,) * 3, (24,) * 3, flags)
            keep = 255 - mask[1:-1, 1:-1]
            if 0.03 < (keep > 0).mean() < 0.97:
                a[..., 3] = cv2.GaussianBlur(cv2.erode(keep, np.ones((3, 3), np.uint8)), (3, 3), 0)
                ys, xs = np.where(a[..., 3] > 20); a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    a = np.ascontiguousarray(a)
    img = QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format.Format_RGBA8888).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    return img.copy(), ""


# ------------------------------------------------------------------ the finders
_FROM = "https://storage.googleapis.com/mediapipe-models/"
MODELS = {                 # Google's, under the Apache 2.0 license: 6, 8, 16 and 7 MB
    "body": (_FROM + "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task", 5_000_000, "body finder"),
    "hands": (_FROM + "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task", 7_000_000, "hand finder"),
    "people": (_FROM + "image_segmenter/selfie_multiclass_256x256/float32/1/selfie_multiclass_256x256.tflite", 15_000_000, "hair and clothes finder"),
    "things": (_FROM + "object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite", 4_000_000, "object finder"),
}


def make_finder(name, halt):
    """A finder: a function(rgb, milliseconds) -> what it found, in pixels. None when its model can't be had (the reason is printed)."""
    import eyes
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks.python import BaseOptions, vision
    url, least, _ = MODELS[name]; path = os.path.join(os.path.dirname(eyes.MODEL), url.rsplit("/", 1)[1])
    if not fetch_model(halt.is_set, limit=240.0, url=url, path=path, least=least): return None
    with open(path, "rb") as f: base = BaseOptions(model_asset_buffer=f.read())
    video = vision.RunningMode.VIDEO; picture = lambda rgb: mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    try:
        if name == "body":
            m = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(base_options=base, running_mode=video, num_poses=4))
            look = lambda rgb, ms: [np.array([(q.x * rgb.shape[1], q.y * rgb.shape[0], q.visibility) for q in one]) for one in m.detect_for_video(picture(rgb), ms).pose_landmarks]
        elif name == "hands":
            m = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(base_options=base, running_mode=video, num_hands=6))

            def look(rgb, ms):
                r = m.detect_for_video(picture(rgb), ms)          # the picture is mirrored, so the model's "Right" is the hand on the left of the screen
                return [(np.array([(q.x * rgb.shape[1], q.y * rgb.shape[0]) for q in one]), "left" if c[0].category_name == "Right" else "right") for one, c in zip(r.hand_landmarks, r.handedness)]
        elif name == "people":
            m = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(base_options=base, running_mode=video, output_confidence_masks=True, output_category_mask=False))

            def look(rgb, ms):
                import cv2
                got = [np.array(x.numpy_view()).squeeze().astype(np.float32) for x in m.segment_for_video(picture(cv2.resize(rgb, (256, 256), interpolation=cv2.INTER_AREA)), ms).confidence_masks]
                return got[1], got[4], got[0]                     # hair, clothes, background
        else:
            m = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(base_options=base, running_mode=video, max_results=16, score_threshold=0.22))
            look = lambda rgb, ms: [(c.category_name, float(c.score), (b.origin_x, b.origin_y, b.origin_x + b.width, b.origin_y + b.height))
                                    for d in m.detect_for_video(picture(rgb), ms).detections for c, b in ((d.categories[0], d.bounding_box),)]
    except Exception:
        try: os.remove(path)                                      # damaged: fetched again next time
        except OSError: pass
        raise
    return look


class Finders:
    """Bodies, hands, things and outlines, each only while it is wanted. Bodies and hands are found in the same frame as the faces; the slower
    two run at their own pace on the newest frame. One that fails or hangs is left out, and everything else goes on."""
    QUICK, SLOW, LIMIT = ("body", "hands"), ("people", "things"), 2.0

    def __init__(self, halt, make=None):
        self.halt, self.make = halt, make or make_finder; self.want = set(); self.things = set(); self.state = {}; self.look = {}; self.jobs = {}; self.frame = None; self.outline = None; self.boxes = {}; self.n = 0; self.t0 = time.monotonic()
        self.new = threading.Condition(); self.pool = None

    def _load(self, name):
        tries = 0
        while not self.halt.is_set():
            self.state[name] = "loading"
            try: look = self.make(name, self.halt)
            except Exception as e: print(f"   (webcam: {name}: {type(e).__name__}: {e})", flush=True); look = None
            if look is not None: self.look[name] = look; self.state[name] = "on"; break
            self.state[name] = "no model"; tries += 1
            if tries >= 5 or self.halt.wait(15.0): return
        if name in self.SLOW: self._slow(name)

    def _slow(self, name):
        seen = bad = turn = ms = 0
        while not self.halt.is_set():
            with self.new:
                self.new.wait_for(lambda: self.halt.is_set() or (self.frame is not None and self.frame[0] != seen and name in self.want), timeout=0.5)
                if self.halt.is_set(): return
                if self.frame is None or self.frame[0] == seen or name not in self.want: continue
                seen, rgb, poses, now, bodies = self.frame
            turn += 1; ms = max(ms + 1, int((now - self.t0) * 1000))
            try: got = self._closer(self.look[name], rgb, ms, poses, bodies, turn) if name == "things" else self.look[name](rgb, ms); bad = 0
            except Exception as e:
                bad += 1; print(f"   (webcam: {name}: {type(e).__name__}: {e})", flush=True)
                if bad >= 5: self.state[name] = "stopped"; return
                continue
            if name == "people": self.outline = wear.Outline(*got, max(poses, key=lambda p: p.width) if poses else None, now)
            else: self._things(got, now)
            self.halt.wait(0.04)                                          # (not a whole processor for a ball, or for blue hair)

    @staticmethod
    def _closer(look, rgb, ms, poses, bodies, turn):
        """Things in the whole picture on one turn, and around one person after another on the next ones: a ball in a hand is small, and much easier to
        make out from close by."""
        import numpy as np
        h, w = rgb.shape[:2]
        spots = [((b[11, 0] + b[12, 0]) / 2, (b[11, 1] + b[12, 1]) / 2, math.dist(b[11, :2], b[12, :2])) for b in bodies] or [(p.middle[0], p.middle[1] + 1.4 * p.width, 1.7 * p.width) for p in poses]
        k = turn % (len(spots) + 1)
        if not k: return look(rgb, ms)
        x, y, wide = spots[k - 1]; side = int(min(max(240, 4.0 * wide), h, w))
        x0, y0 = int(min(max(0, x - side / 2), w - side)), int(min(max(0, y + 0.6 * wide - side / 2), h - side))
        return [(n, s, (b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0)) for n, s, b in look(np.ascontiguousarray(rgb[y0:y0 + side, x0:x0 + side]), ms)]

    LIKE = {"sports ball": {"apple", "orange", "frisbee", "clock", "vase", "donut", "mouse"}, "cup": {"bowl", "vase", "bottle", "wine glass"}, "cell phone": {"remote", "book", "laptop"}, "bottle": {"vase", "cup", "wine glass"}, "book": {"laptop", "cell phone"}}

    def _things(self, got, now):
        """The things asked for, held on to for a moment when the finder blinks or gives one another name in the same spot."""
        keep = {}
        for name in list(self.things):
            mine = [(s, b) for n, s, b in got if n == name and s > 0.28]; old = self.boxes.get(name); near = lambda b: False
            if old:
                l, t, r, b_ = old[0]; near = lambda b: math.dist(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), ((l + r) / 2, (t + b_) / 2)) < 0.8 * max(r - l, b_ - t)
                mine = mine or [(s, b) for n, s, b in got if (n == name or n in self.LIKE.get(name, ())) and near(b)]
            if old and now - old[1] < 0.35: mine = [m for m in mine if near(m[1])]              # another one across the room doesn't steal it
            if mine:
                s, b = max(mine); b = tuple(float(v) for v in b)
                if near(b): b = tuple(0.35 * u + 0.65 * v for u, v in zip(old[0], b))
                keep[name] = (b, now, s)
            elif old and now - old[1] < 1.0: keep[name] = old
        self.boxes = keep

    def start(self, rgb):
        """Set the quick ones going on this frame."""
        self.n += 1; ms = max(self.n, int((time.monotonic() - self.t0) * 1000)); self.jobs = {}
        for name in list(self.want):
            if name in MODELS and name not in self.state: self.state[name] = "loading"; threading.Thread(target=self._load, args=(name,), daemon=True, name=f"finder {name}").start()
        for name in self.QUICK:
            if name in self.want and self.state.get(name) == "on" and not self.halt.is_set():
                self.pool = self.pool or ThreadPoolExecutor(2, thread_name_prefix="finder"); self.jobs[name] = self.pool.submit(self.look[name], rgb, ms)

    def finish(self, rgb, poses):
        """What they found, and what is known from the slow ones."""
        out = {}
        for name, job in self.jobs.items():
            try: out[name] = job.result(timeout=self.LIMIT)
            except Exception as e: print(f"   (webcam: {name}: {type(e).__name__}: {e})", flush=True); self.state[name] = "stopped"
        now = time.monotonic()
        if self.want & set(self.SLOW):
            with self.new: self.frame = (self.n, rgb, poses, now, out.get("body", ())); self.new.notify_all()
        return wear.Seen(poses, out.get("body", ()), out.get("hands", ()), [(n, s, b) for n, (b, at, s) in list(self.boxes.items()) if n in self.things and now - at < 1.2] if "things" in self.want else ())

    def trouble(self):
        for name in list(self.want):
            s = self.state.get(name)
            if s == "loading": return f"Getting the {MODELS[name][2]} ready..."
            if s == "no model": return f"I couldn't fetch the {MODELS[name][2]}. Are you online? I keep trying."
            if s == "stopped": return f"The {MODELS[name][2]} stopped. Close this and open it again."
        return ""

    def close(self):
        with self.new: self.new.notify_all()
        if self.pool: self.pool.shutdown(wait=False, cancel_futures=True)


def fetch_model(stop=lambda: False, limit=90.0, quiet=15.0, url=None, path=None, least=1_000_000):
    """A model, fetched once and kept. Without url: the face model eye scrolling uses too (about 4 MB). Gives up when nothing comes for `quiet` seconds or after
    `limit` in all, so a stuck connection can't hang it. Returns the path, or None."""
    import eyes
    path = path or eyes.MODEL; url = url or eyes.MODEL_URL
    if os.path.exists(path) and os.path.getsize(path) > least:
        return path
    import urllib.request
    part = f"{path}.{os.getpid()}.part"; end = time.monotonic() + limit
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(url, timeout=quiet) as r, open(part, "wb") as f:
            while True:
                if stop() or time.monotonic() > end:
                    raise TimeoutError("stopped")
                block = r.read1(65536)
                if not block:
                    break
                f.write(block)
        if os.path.getsize(part) < least:
            raise OSError("too small to be the model")
        os.replace(part, path)
        return path
    except Exception as e:
        print(f"   (webcam: could not fetch {os.path.basename(path)}: {type(e).__name__}: {e})", flush=True)
        try: os.remove(part)
        except OSError: pass
        return None


class Tracker(threading.Thread):
    """Looks at the newest frame, over and over. state: loading, on, no library, no model, stopped."""

    def __init__(self, camera, found, make=None, make_finder=None):
        super().__init__(daemon=True, name="faces")
        self.camera, self.found, self.make = camera, found, make or self._mediapipe; self.colors = []; self.missing = {}
        self.state = "loading"; self.halt = threading.Event(); self.beat = time.monotonic(); self.finders = Finders(self.halt, make_finder)

    def _mediapipe(self):
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
        except Exception as e:
            print(f"   (webcam: {type(e).__name__}: {e})", flush=True); self.state = "no library"; return None
        path = fetch_model(self.halt.is_set)
        if not path:
            self.state = "no model"; return None
        try:
            with open(path, "rb") as f: data = f.read()                  # read here: MediaPipe can't open a path with accents in it on Windows
            lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_buffer=data), running_mode=vision.RunningMode.VIDEO, num_faces=MAX_FACES, output_facial_transformation_matrixes=True))
        except Exception as e:
            print(f"   (webcam: the face model would not load, fetching it again next time: {type(e).__name__}: {e})", flush=True)
            try: os.remove(path)
            except OSError: pass
            self.state = "no model"; return None
        t0 = time.monotonic(); last = [-1]

        def look(rgb):
            h, w = rgb.shape[:2]; last[0] = max(last[0] + 1, int((time.monotonic() - t0) * 1000))
            res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), last[0])
            ms = list(res.facial_transformation_matrixes or []); ms += [None] * (len(res.face_landmarks) - len(ms))
            return [q for q in (pose_of(marks, m, w, h) for marks, m in zip(res.face_landmarks, ms)) if q]
        look.close = lm.close
        return look

    def run(self):
        tries = 0
        while not self.halt.is_set():
            self.beat = time.monotonic(); look = None
            try:
                look = self.make()
            except Exception as e:
                print(f"   (webcam: {type(e).__name__}: {e})", flush=True); self.state = "no model"
            if look is None:
                tries += 1
                if self.state == "no library" or tries >= 6:
                    return
                self.halt.wait(20.0 if tries < 3 else 60.0); continue                # the network may come back
            self.state = "on"; seen = None; bad = 0
            try:
                while not self.halt.is_set():
                    self.beat = time.monotonic(); frame = self.camera.newest(seen)
                    if frame is None:
                        self.halt.wait(0.01); continue
                    seen, bgr = frame
                    try:
                        rgb = bgr[:, :, ::-1].copy(); self.finders.start(rgb); poses = look(rgb); got = self.finders.finish(rgb, poses); outline = self.finders.outline if "people" in self.finders.want else None
                        self.found(seen, self._color(bgr, poses, outline), got, outline); bad = 0
                    except Exception as e:
                        bad += 1; print(f"   (webcam: faces: {type(e).__name__}: {e})", flush=True)
                        if bad >= 5: break
            finally:
                try: look.close()
                except Exception: pass
            self.state = "stopped"; tries += 1
            if tries >= 3: return

    def _color(self, bgr, poses, outline):
        """Hair and clothes in their new colors, in the frame itself."""
        if not self.colors or outline is None or not poses: return bgr
        for jobs, at, kept in list(self.colors):
            pose = min(poses, key=lambda q: math.dist(q.middle, at)); bgr, lost = wear.recolor(bgr, outline, jobs, pose, [q for q in poses if q is not pose], kept=kept)
            for j in jobs:
                if any(j is m for m in lost): self.missing.setdefault(id(j), (time.monotonic(), j))
                else: self.missing.pop(id(j), None)
        return bgr


# ------------------------------------------------------------------ the camera
def open_camera():
    """The default webcam, the way each system likes it. A cv2.VideoCapture, or None."""
    import cv2
    ways = [cv2.CAP_DSHOW, cv2.CAP_MSMF] if sys.platform == "win32" else [cv2.CAP_AVFOUNDATION] if sys.platform == "darwin" else [cv2.CAP_ANY]
    for way in ways:
        cam = cv2.VideoCapture(0, way)
        if cam.isOpened():
            cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            ok, _ = cam.read()
            if ok: return cam
        cam.release()
    return None


class VideoFile:
    """A video file in place of the camera (--source), played at its own speed, over and over. For tests and trying things out."""

    def __init__(self, path):
        import cv2
        self.cv2, self.path = cv2, path; self.cam = cv2.VideoCapture(path); self.wait = 1.0 / min(60.0, max(5.0, self.cam.get(cv2.CAP_PROP_FPS) or 30.0))

    def read(self):
        time.sleep(self.wait); ok, frame = self.cam.read()
        if not ok:
            self.cam.release(); self.cam = self.cv2.VideoCapture(self.path); ok, frame = self.cam.read()
        return ok, frame

    def release(self): self.cam.release()


class Camera:
    """Opens the camera and keeps the newest frame, mirrored as in a mirror. state: opening, on, none, lost.

    A camera driver can block for as long as it likes, so each try has a thread of its own. When one goes quiet it is left behind
    and a new one takes over; whatever it was stuck on ends with this program, which is why closing the window always works."""
    OPEN_LIMIT, READ_LIMIT, AGAIN, MAX_STUCK = 15.0, 4.0, 3.0, 4

    def __init__(self, opener=open_camera):
        self.opener = opener; self.state = "opening"; self.frame = None; self.halt = threading.Event(); self.lock = threading.Lock()
        self.turn = 0; self.beat = time.monotonic(); self.phase = "opening"; self.stuck = 0; self.dark = 0; self.ever = False; self.threads = []

    def start(self):
        self.turn += 1; self.beat = time.monotonic(); self.phase = "opening"
        t = threading.Thread(target=self._run, args=(self.turn,), daemon=True, name=f"camera {self.turn}"); self.threads.append(t); t.start()

    def newest(self, seen=None):
        """(number, picture), or None when there is nothing newer than `seen`."""
        with self.lock:
            f = self.frame
        return f if f is not None and f[0] != seen else None

    def check(self):
        """Called by the window now and then: a camera that went quiet is replaced, a few times at most."""
        quiet = time.monotonic() - self.beat
        if self.halt.is_set() or quiet < (self.OPEN_LIMIT if self.phase == "opening" else self.READ_LIMIT):
            return
        self.state = "lost" if self.ever else "none"
        if self.stuck < self.MAX_STUCK:
            self.stuck += 1; print(f"   (webcam: the camera went quiet while {self.phase}: trying again)", flush=True); self.start()

    def _run(self, turn):
        import numpy as np
        mine = lambda: turn == self.turn and not self.halt.is_set()
        n = 0
        while mine():
            self.beat = time.monotonic(); self.phase = "opening"; cam = None
            try:
                cam = self.opener()
            except Exception as e:
                print(f"   (webcam: {type(e).__name__}: {e})", flush=True)
            if not mine():
                if cam is not None: cam.release()
                return
            if cam is None:
                self.state = "lost" if self.ever else "none"
                self.phase = "waiting"
                for _ in range(int(self.AGAIN * 10)):                   # a camera plugged in later, or let go by another app, is picked up
                    self.beat = time.monotonic()
                    if self.halt.wait(0.1) or not mine(): return
                continue
            misses = 0; last_ok = time.monotonic(); self.phase = "reading"
            try:
                while mine():
                    self.beat = time.monotonic(); ok, frame = cam.read()
                    if not mine():
                        return
                    if not ok or frame is None:
                        misses += 1
                        if time.monotonic() - last_ok > 1.5: break
                        time.sleep(0.05); continue
                    last_ok = time.monotonic(); misses = 0; n += 1
                    frame = np.ascontiguousarray(frame[:, ::-1])
                    if n % 15 == 0: self.dark = self.dark + 1 if frame[::16, ::16].max() < 12 else 0
                    with self.lock: self.frame = ((turn, n), frame)
                    self.state = "on"; self.ever = True; self.stuck = 0
            except Exception as e:
                print(f"   (webcam: {type(e).__name__}: {e})", flush=True)
            finally:
                cam.release()
            if mine(): self.state = "lost"

    def close(self, wait=1.5):
        """Let the camera go. True when it did; a stuck driver is left to end with the program."""
        self.halt.set(); end = time.monotonic() + wait
        for t in self.threads: t.join(max(0.0, end - time.monotonic()))
        return not any(t.is_alive() for t in self.threads)


# ------------------------------------------------------------------ the window
QSS = """
QWidget#room { background:#06080C; }
QPushButton { background:rgba(125,211,252,28); color:#EEF3F9; border:1px solid rgba(125,211,252,90); border-radius:13px; padding:6px 14px; font-size:13px; }
QPushButton:hover { background:rgba(125,211,252,64); }
QLineEdit { background:#0B0E14; color:#EEF3F9; border:1px solid rgba(125,211,252,90); border-radius:13px; padding:6px 12px; font-size:13px; }
QMenu { background:#0B0E14; color:#EEF3F9; border:1px solid rgba(125,211,252,110); padding:6px; }
QMenu::item { padding:6px 22px; } QMenu::item:selected { background:rgba(125,211,252,60); }
"""


class Room(QWidget):
    """The picture, a line of words when something is wrong, and five buttons."""
    asked = pyqtSignal(object)            # a request from the link, on the window's own thread
    loaded = pyqtSignal(object)           # a picture read from disk

    def __init__(self, camera, tracker_make=None, tell=None, finder_make=None):
        super().__init__()
        self.setObjectName("room"); self.setWindowTitle("Bubbl Webcam"); self.setStyleSheet(QSS); self.resize(880, 560); self.setMinimumSize(420, 300)
        self.camera = camera; self.scene = Scene(); self.tell = tell or (lambda m: None); self.shot = None; self.looked = 0.0; self.told = None; self.closed = False; self.born = time.monotonic()
        self.lock = threading.Lock(); self._new = None; self.img = None
        self.tracker = Tracker(camera, self._found, tracker_make, finder_make)
        lay = QVBoxLayout(self); lay.setContentsMargins(12, 12, 12, 12); lay.addStretch(1)
        row = QHBoxLayout(); row.setSpacing(8); lay.addLayout(row)
        self.b_hat = QPushButton("Next hat"); self.b_hat.clicked.connect(lambda: self.do({"op": "next"}))
        self.e_tag = QLineEdit(); self.e_tag.setPlaceholderText("Name tag, then Enter"); self.e_tag.setMaxLength(40); self.e_tag.setFixedWidth(200)
        self.e_tag.returnPressed.connect(self._tag)
        self.b_pic = QPushButton("Picture"); m = QMenu(self.b_pic); self.b_pic.setMenu(m)
        m.addAction("The last picture Bubbl made", self._last_picture); m.addAction("Choose a picture...", self._choose); m.addSeparator()
        self.place = "beside"
        for words, place in (("Beside me", "beside"), ("On my head", "head"), ("On my face", "face"), ("In the corner", "corner")):
            a = m.addAction(words, lambda place=place: self._place(place)); a.setCheckable(True); a.setData(place); a.setChecked(place == self.place)
        self.places = [a for a in m.actions() if a.data()]
        self.b_off = QPushButton("Take it off"); self.b_off.clicked.connect(lambda: self.do({"op": "off", "what": "last"}))
        self.b_close = QPushButton("Close"); self.b_close.clicked.connect(self.close)
        for x in (self.b_hat, self.e_tag, self.b_pic, self.b_off): row.addWidget(x)
        row.addStretch(1); row.addWidget(self.b_close)
        self.note = ""; self.note_until = 0.0
        self.asked.connect(self.request); self.loaded.connect(self._wear)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.slow = QTimer(self); self.slow.timeout.connect(self._check); self.slow.start(500)

    def begin(self):
        self.camera.start(); self.tracker.start()

    # ---- frames
    def _found(self, seen, bgr, poses, outline=None):
        with self.lock: self._new = (time.monotonic(), bgr, poses, outline)

    def tick(self):
        now = time.monotonic()
        with self.lock: new, self._new = self._new, None
        if new:
            waited = bool(self.scene.waiting); self.scene.feed(new[0], new[2], new[3]); self._tell_finders(now); self.shot = new[1]; self.looked = now
            if waited and not self.scene.waiting: self.note_until = 0.0           # "I can't see a face yet" is over
        elif now - self.looked > 0.6:                        # the face model is not up (yet, or any more): the picture goes on without it
            f = self.camera.newest(); self.shot = f[1] if f else self.shot
        if self.camera.state in ("none", "lost") and now - self.camera.beat < 60:
            self.shot = None
        self.update()

    def _tell_finders(self, now):
        f = self.tracker.finders; f.things = self.scene.wanted_things(); f.want = self.scene.needs(); self.tracker.colors = self.scene.colors(now)
        if not self.tracker.colors: self.tracker.missing = {}

    def _not_found(self):
        """Something asked for that can't be found in the picture."""
        now = time.monotonic()
        for since, j in list(self.tracker.missing.values()):
            if now - since > 2.5: return "I can't make out your hair." if j["recolor"] == "hair" else "I can't find clothes of that color." if j.get("from") else "I can't make out your clothes."
        for h in self.scene.held:
            if h["on"] is None and now - (h["seen"] or h["asked"]) > 4: return f"I don't see the {h['thing'].split()[-1]} yet. Hold it up to the camera."
        return ""

    def trouble(self):
        """What is wrong right now, in a few words, or ''."""
        c, t = self.camera, self.tracker.state
        if c.state == "opening":
            if time.monotonic() - self.born < 6: return "Opening the camera..."
            return "Still waiting for the camera. If your Mac asks, press Allow." if sys.platform == "darwin" else "Still waiting for the camera. Another app may be using it."
        if c.state == "none":                    # (on a Mac the first try fails while the Mac asks; a later one works once Allow is pressed)
            return ("I can't open the camera yet. If your Mac is asking, press Allow. If not, look in System Settings, Privacy & Security, Camera. I keep trying." if sys.platform == "darwin"
                    else "I can't open a camera. Is one plugged in, free, and allowed for Bubbl in Settings, Privacy, Camera? I keep trying.")
        if c.state == "lost": return "The camera stopped. Is it still plugged in? I keep trying."
        if c.dark >= 4: return "The picture is all black. Is the lens covered?"
        if t == "loading": return "Getting the face finder ready..."
        if t == "no library": return "Hats and tags need MediaPipe, which isn't installed. A picture in the corner still works."
        if t == "no model": return "I couldn't fetch the face finder (about 4 MB, once). Are you online? I keep trying."
        if t == "stopped" or time.monotonic() - self.tracker.beat > 5: return "The face finder stopped. Close this and open it again."
        return self.tracker.finders.trouble() or self._not_found()

    def _check(self):
        self.camera.check()
        state = {"event": "state", "camera": self.camera.state, "tracking": self.tracker.state, "faces": len(self.scene.here(time.monotonic())), "wearing": self.scene.names(), "words": self.trouble()}
        if state != self.told:
            self.told = state; self.tell(state)

    # ---- requests
    def do(self, op):
        words = self.scene.do(op, time.monotonic())
        if words: self.note, self.note_until = words, time.monotonic() + 4
        return words

    def request(self, msg):
        """One request from Bubbl: {"id": 3, "op": "hat", ...}. Always answered, whatever happens."""
        words, ok = "", True
        try:
            if msg.get("op") == "close":
                self.tell({"id": msg.get("id"), "ok": True, "say": "The webcam is closed."}); self.close(); return
            if msg.get("op") == "show":
                self.showNormal(); self.raise_(); self.activateWindow()
            elif msg.get("op") == "picture":
                self._load(msg); return
            elif msg.get("op") == "look":
                self._make_up(msg); return
            else:
                words = self.do(msg)
        except Exception as e:
            print(f"   (webcam: {type(e).__name__}: {e})", flush=True); words, ok = "That didn't work.", False
        self.tell({"id": msg.get("id"), "ok": ok, "say": words, "wearing": self.scene.names()})

    def _load(self, msg):
        def go():
            try: img, why = load_picture(str(msg.get("path") or ""))
            except Exception as e: img, why = None, type(e).__name__
            self.loaded.emit((msg, img, why))
        threading.Thread(target=go, daemon=True).start()

    def _make_up(self, msg):
        """Draw a look off to the side, so the picture keeps moving. One that takes too long is let go."""
        done = threading.Event()

        def finish(worn, why):
            if not done.is_set(): done.set(); self.loaded.emit((msg, worn, why))

        def go():
            try: finish(wear.Worn(looks.check(msg.get("look"))), "")
            except looks.Bad as e: finish(None, str(e))
            except Exception as e: finish(None, type(e).__name__)
        threading.Thread(target=go, daemon=True, name="drawing").start(); late = threading.Timer(DRAW_LIMIT, finish, (None, "drawing it took too long")); late.daemon = True; late.start()

    def _wear(self, got):
        msg, img, why = got
        words = self.do(dict(msg, worn=img) if msg.get("op") == "look" else dict(msg, image=img)) if img is not None else f"I can't put that on: {why}."
        if img is None: self.note, self.note_until = words, time.monotonic() + 5
        if msg.get("id") is not None: self.tell({"id": msg["id"], "ok": img is not None, "say": words, "wearing": self.scene.names()})

    def _tag(self):
        text = self.e_tag.text().strip()
        if text: self.do({"op": "tag", "names": [text], "who": "me"}); self.e_tag.clear(); self.setFocus()

    def _place(self, place):
        self.place = place
        for a in self.places: a.setChecked(a.data() == place)
        now = time.monotonic(); on = [f.wears["picture"] for f in self.scene.faces if "picture" in f.wears]
        img = on[0]["image"] if on else (self.scene.corner or {}).get("image")
        if img is not None:
            self.scene.off("picture", "me", now); self.do({"op": "picture", "image": img, "place": place, "who": "me"})

    def _last_picture(self):
        try:
            import images
            path = images.latest(max_age=7 * 86400.0)
        except Exception: path = ""
        if path: self._load({"op": "picture", "path": path, "place": self.place, "who": "me"})
        else: self.note, self.note_until = "No picture yet. Say: make a picture of a taco and put it on my head.", time.monotonic() + 6

    def _choose(self):
        d = QFileDialog(self, "Pick a picture", os.path.join(os.path.expanduser("~"), "Pictures"), "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        d.setFileMode(QFileDialog.FileMode.ExistingFile); d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        d.fileSelected.connect(lambda f: self._load({"op": "picture", "path": f, "place": self.place, "who": "me"})); d.open()      # open(), not exec(): the picture keeps moving

    # ---- painting
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(6, 8, 12)); area = QRectF(12, 12, self.width() - 24, self.height() - 24 - self.b_hat.height() - 10)
        if self.shot is not None:
            h, w = self.shot.shape[:2]; k = min(area.width() / w, area.height() / h)
            self.img = QImage(self.shot.data, w, h, w * 3, QImage.Format.Format_BGR888)
            p.save(); p.translate(area.center().x() - w * k / 2, area.top() + (area.height() - h * k) / 2); p.scale(k, k); p.setClipRect(QRectF(0, 0, w, h))
            p.drawImage(0, 0, self.img); draw_scene(p, self.scene, time.monotonic(), w, h); p.restore()
        words = self.trouble() or (self.note if time.monotonic() < self.note_until else "")
        if words:
            f = QFont(); f.setPixelSize(15); p.setFont(f); r = area.adjusted(24, 12, -24, -12)
            flags = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignHCenter | (Qt.AlignmentFlag.AlignTop if self.shot is not None else Qt.AlignmentFlag.AlignVCenter)
            box = p.boundingRect(r, int(flags), words).adjusted(-14, -8, 14, 8)
            p.setPen(QPen(QColor(125, 211, 252, 150), 1)); p.setBrush(QColor(8, 10, 16, 215)); p.drawRoundedRect(box, 14, 14)
            p.setPen(QColor(238, 243, 249)); p.drawText(r, int(flags), words)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self.close()

    def closeEvent(self, e):
        self.shut(); e.accept()
        QApplication.instance().quit()

    def shut(self):
        """Stop everything, waiting a moment at most."""
        if self.closed: return True
        self.closed = True; self.timer.stop(); self.slow.stop(); self.tracker.halt.set(); self.tracker.finders.close()
        ok = self.camera.close(1.5); self.tracker.join(1.0)
        self.tell({"event": "closed", "camera_released": ok})
        return ok


# ------------------------------------------------------------------ the link to Bubbl
class Link(threading.Thread):
    """One connection on this computer to the Bubbl that started us (its port and a password come in the environment, never on
    the command line). When it ends, so does the window: a camera is never left on with nobody to close it."""

    def __init__(self, port, word, on_message, on_gone):
        super().__init__(daemon=True, name="link")
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5.0); self.s.sendall((json.dumps({"hello": word}) + "\n").encode())
        self.s.settimeout(None); self.on_message, self.on_gone = on_message, on_gone; self.lock = threading.Lock()

    def tell(self, msg):
        try:
            with self.lock: self.s.sendall((json.dumps(msg) + "\n").encode("utf-8"))
        except OSError:
            pass

    def run(self):
        try:
            for line in self.s.makefile("r", encoding="utf-8"):
                try: msg = json.loads(line)
                except ValueError: continue
                if isinstance(msg, dict): self.on_message(msg)
        except (OSError, ValueError):
            pass
        self.on_gone()


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--source"); ap.add_argument("--hat"); ap.add_argument("--tag"); ap.add_argument("--picture"); ap.add_argument("--place", default="beside"); ap.add_argument("--look", action="append", default=[], help="a ready look (beard, earmuffs, suit of armor...) or a .json file")
    ap.add_argument("--seconds", type=float, default=0, help="close by itself after this long (tests)")
    a, _ = ap.parse_known_args(argv)
    sys.excepthook = lambda kind, e, tb: print("   (webcam: " + "".join(traceback.format_exception(kind, e, tb))[-900:] + ")", flush=True)      # without this, PyQt ends the program at the first slip
    app = QApplication(sys.argv[:1]); app.setApplicationName("Bubbl Webcam")
    try:
        import cv2  # noqa: F401
    except Exception:
        print("no cv2", flush=True); return 3
    room = Room(Camera((lambda: VideoFile(a.source)) if a.source else open_camera))
    port, word = os.environ.pop("BUBBL_WEBCAM_PORT", ""), os.environ.pop("BUBBL_WEBCAM_WORD", "")
    if port:
        link = Link(int(port), word, room.asked.emit, lambda: room.asked.emit({"op": "close"})); room.tell = link.tell; link.start()
    room.show(); room.raise_(); room.activateWindow(); room.begin()
    if a.hat: room.do({"op": "hat", "kind": hats.kind_of(a.hat) or "", "who": "me"})
    if a.tag: room.do({"op": "tag", "names": [a.tag], "who": "me"})
    if a.picture: room._load({"op": "picture", "path": a.picture, "place": a.place, "who": "me"})
    for x in a.look: room._make_up({"op": "look", "who": "me", "look": open(x, encoding="utf-8").read() if x.endswith(".json") else looks.ready(x, loose=True)})
    if a.seconds: QTimer.singleShot(int(a.seconds * 1000), room.close)
    app.exec(); room.shut()
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush() if sys.stdout else None
    os._exit(code)            # not sys.exit: a camera driver that is stuck must not keep the program, and the camera, alive
