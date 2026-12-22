"""Fixing a look (freefall/webcam_looks.py) to a real person, a hand or a thing in the picture, frame by frame.

Every place has a flat drawing area with known points on it. Here those points are found in the live picture and the drawing is laid over
them. On the face it is bent like rubber: some seventy points of MediaPipe's face model (brows, eyes, lips, jaw) pull the drawing with them.
Everywhere else (chest, arms, fingers, a mug) it is moved, turned and stretched as a flat piece. Changing the color of hair or clothes works
on the picture itself, inside the outline MediaPipe's selfie model gives.

Everything here is plain arithmetic on a frame and what was seen in it: no camera and no threads, so the tests can feed it anything.
"""
import math
import time

import cv2
import numpy as np
from PyQt6.QtCore import QByteArray, QRectF
from PyQt6.QtGui import QImage, QPainter, QTransform
from PyQt6.QtSvg import QSvgRenderer

import webcam_looks as looks

# The face model's points that pull a drawing, and where each is on the standard face (from MediaPipe's own canonical face, 24 units to the cm).
_PINS = {10: (500, 440), 338: (545, 440), 297: (585, 446), 332: (623, 458), 284: (651, 479), 251: (670, 508), 389: (681, 539), 356: (686, 581), 454: (684, 622), 323: (681, 663), 361: (675, 707), 288: (661, 753),
         397: (643, 787), 365: (622, 810), 379: (598, 830), 378: (577, 843), 400: (555, 853), 377: (531, 861), 152: (500, 864), 148: (469, 861), 176: (445, 853), 149: (423, 843), 150: (402, 830), 136: (378, 810), 172: (357, 787),
         58: (339, 753), 132: (325, 707), 93: (319, 663), 234: (316, 622), 127: (314, 581), 162: (319, 539), 21: (330, 508), 54: (349, 479), 103: (377, 458), 67: (415, 446), 109: (455, 440), 70: (363, 536), 63: (380, 523),
         105: (404, 515), 66: (434, 516), 107: (467, 518), 336: (533, 518), 296: (566, 516), 334: (596, 515), 293: (620, 523), 300: (637, 536), 33: (393, 574), 133: (455, 576), 159: (424, 567), 145: (424, 583), 362: (545, 576),
         263: (607, 574), 386: (576, 567), 374: (576, 583), 168: (500, 559), 6: (500, 579), 1: (500, 665), 2: (500, 688), 98: (466, 679), 327: (534, 679), 61: (441, 742), 291: (559, 742), 0: (500, 720), 17: (500, 767),
         205: (408, 675), 425: (592, 675), 50: (386, 655), 280: (614, 655)}
PINS = np.array(list(_PINS)); PIN_AT = np.array(list(_PINS.values()), np.float32)
SEAT = (500.0, 431.0)                # where Pose.seat is on it, and how wide Pose.width is
WIDE = 374.0
MAX_TEXTURE = 1400
OVER = 0.6                           # how far past its place a drawing may go, on every side, as a part of it


# ------------------------------------------------------------------ what was seen in one frame
class Seen:
    """faces: [(pose, pins)], bodies: [33 x 3: x, y, how sure], hands: [(21 x 2, "left" or "right" on the screen)], things: [(name, how sure, box)]. All in pixels."""
    __slots__ = ("faces", "bodies", "hands", "things")

    def __init__(self, faces=(), bodies=(), hands=(), things=()):
        self.faces, self.bodies, self.hands, self.things = list(faces), list(bodies), list(hands), list(things)


def body_of(pose, bodies):
    """The body under this face, or None: the one whose nose is nearest, if it is on the face at all."""
    best = min(bodies, key=lambda b: math.dist(b[0, :2], pose.middle), default=None)
    return best if best is not None and math.dist(best[0, :2], pose.middle) < 0.9 * pose.width else None


def hands_of(pose, body, hands, others=()):
    """{"left": points, "right": points} for this person: by the wrists of the body, else the nearest hands that aren't nearer somebody else."""
    out = {}
    for pts, side in hands:
        size = max(1.0, math.dist(pts[0], pts[9]))
        if body is not None:
            d = {s: math.dist(body[i, :2], pts[0]) for s, i in (("left", 16), ("right", 15)) if body[i, 2] > 0.3}
            if d:
                s = min(d, key=d.get)
                if d[s] < 1.3 * size + 0.3 * pose.width and s not in out: out[s] = pts
                continue
        mine = math.dist(pts[0], pose.chin)
        if mine < 5 * pose.width and all(mine <= math.dist(pts[0], o.chin) for o in others) and side not in out: out[side] = pts
    return out


# ------------------------------------------------------------------ where a flat place is in the picture: 2 x 3 arrays, drawing -> picture
def _fit(src, dst):
    a = np.c_[np.asarray(src, float), np.ones(len(src))]; m, *_ = np.linalg.lstsq(a, np.asarray(dst, float), rcond=None)
    return m.T


def _along(a, b, across, flip=False):
    """A limb: (500, 100) on a, (500, 900) on b, and `across` pixels to a unit sideways."""
    a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; n = float(np.hypot(*d))
    if n < 2: return None
    y = d / 800.0; x = np.array([d[1], -d[0]]) / n * across * (-1 if flip else 1); o = a - y * 100 - x * 500
    return np.array([[x[0], y[0], o[0]], [x[1], y[1], o[1]]])


def _at(c, up, unit, flip=False):
    """A joint: (500, 500) on c, its top toward `up`."""
    n = math.hypot(*up) or 1.0; y = -np.array(up, float) / n * unit; x = np.array([y[1], -y[0]]) * (-1 if flip else 1); o = np.asarray(c, float) - x * 500 - y * 500
    return np.array([[x[0], y[0], o[0]], [x[1], y[1], o[1]]])


_LIMBS = {"upper_arm": (12, 14), "forearm": (14, 16), "thigh": (24, 26), "shin": (26, 28)}        # the screen's left; the right is one less
_JOINTS = {"shoulder": 12, "elbow": 14, "knee": 26}
_BONES = [(5, 6), (6, 7), (7, 8), (9, 10), (10, 11), (11, 12), (13, 14), (14, 15), (15, 16), (17, 18), (18, 19), (19, 20), (1, 2), (2, 3), (3, 4)]
_KNUCKLES = (5, 6, 7, 9, 10, 11, 13, 14, 15, 17, 18, 19, 2, 3); _TIPS = (4, 8, 12, 16, 20)
_PALM = ((0, (500, 900)), (5, (620, 420)), (9, (530, 390)), (13, (430, 410)), (17, (345, 470)), (1, (610, 850)), (2, (660, 780)))


def spots(place, pose, body, hands, w, h):
    """Where a place is right now: a list of arrays (fingers are fifteen), empty when it can't be seen."""
    if place == "room": return [np.array([[w / 1600, 0, 0], [0, h / 900, 0]], float)]
    side, _, what = place.partition("_"); i = 0 if side == "left" else -1
    if place == "torso" or what in _LIMBS or what in _JOINTS:
        if body is None: return []
        a, b = body[12, :2], body[11, :2]; wide = max(math.dist(a, b), 1.5 * pose.width if pose else 0)
        if min(body[12, 2], body[11, 2]) < 0.4 or wide < 6: return []
        mid = (a + b) / 2; line = (b - a) / max(1.0, math.dist(a, b)); down = np.array([-line[1], line[0]]) if line[0] >= 0 else np.array([line[1], -line[0]]); down = down + np.array([0, 0.6]); down /= np.hypot(*down)
        if place == "torso":
            hips = body[24, :2], body[23, :2]; sure = min(body[24, 2], body[23, 2]) > 0.5 and max(hips[0][1], hips[1][1]) < h * 1.4 and np.dot((hips[0] + hips[1]) / 2 - mid, down) > 0.7 * wide
            if not sure: c = mid + down * wide * 1.33; hips = c + (a - mid) * 0.7, c + (b - mid) * 0.7
            half = line * wide / 2
            return [_fit([(200, 200), (800, 200), (290, 1000), (710, 1000)], [mid - half, mid + half, *hips])]
        ok = lambda k: body[k, 2] > 0.35 and -0.6 * w < body[k, 0] < 1.6 * w and -0.6 * h < body[k, 1] < 1.8 * h
        if what in _JOINTS:
            k = _JOINTS[what] + i; return [_at(body[k, :2], -down, wide / 1000, i < 0)] if ok(k) else []
        k, m = (x + i for x in _LIMBS[what]); m = _along(body[k, :2], body[m, :2], wide / 1000 * (0.82 if what in ("forearm", "shin") else 1.0), i < 0) if ok(k) and ok(m) else None
        return [m] if m is not None else []
    pts = (hands or {}).get(side)
    if pts is None: return []
    pts = np.asarray(pts, float); size = max(math.dist(pts[0], pts[9]), 0.75 * math.dist(pts[5], pts[17]) * 1.3, 4.0)
    if what == "hand": return [_fit([c for _, c in _PALM], [pts[k] for k, _ in _PALM])]
    if what == "wrist": return [_at(pts[0], pts[9] - pts[0], 0.62 * size / 300)]
    if what == "fingers": return [m for a, b in _BONES if (m := _along(pts[a], pts[b], 0.19 * size / 400)) is not None]
    if what in ("knuckles", "fingertips"): return [_at(pts[k], pts[9] - pts[0], 0.2 * size / 500) for k in (_KNUCKLES if what == "knuckles" else _TIPS)]
    return []


def thing_spot(box):
    l, t, r, b = box; return np.array([[(r - l) / 600, 0, l - (r - l) / 3], [0, (b - t) / 600, t - (b - t) / 3]], float)


def beside_spot(pose, w, h, was=None):
    """The floating space next to a head, on the side with room, and which side that is."""
    k = 2.0 * pose.width / 1000; k = min(k, 0.85 * w / 1000, 0.8 * h / 800); x, y = pose.middle; gap = 0.42 * pose.width
    right, left = w - (x + gap + 1000 * k), x - gap - 1000 * k                 # what would be left over
    side = was if was and (right if was == "right" else left) > -0.12 * 1000 * k else ("right" if right >= left else "left")
    ox = x + gap if side == "right" else x - gap - 1000 * k; ox = min(max(ox, 4), max(4, w - 1000 * k - 4))
    oy = min(max(y - 0.25 * pose.width - 800 * k, 4), max(4, h - 800 * k - 4))
    return np.array([[k, 0, ox], [0, k, oy]], float), side


# ------------------------------------------------------------------ a drawing, ready to lay down
class Piece:
    """One part of a look, drawn into pictures of a few sizes. Made off the window's thread; a drawing that takes too long is dropped there."""

    def __init__(self, part):
        self.on = part["on"]; self.places = looks.places(part); self.behind = part.get("layer") == "behind"; self.motion = part.get("motion"); self.side = None; self.back = None
        self.size = looks.PLACES[self.places[0]][:2] if self.places[0] in looks.PLACES else (1000, 1000)
        self.k = 1.0; self.images = {}; self.mips = self._draw(part["svg"]); self.other = self._draw(looks.mirrored(part["svg"], self.size[0])) if self.on == "beside" else None

    def _draw(self, svg):
        r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        if not r.isValid(): raise looks.Bad("one of the drawings could not be drawn")
        w, h = self.size

        def drawn(x, y, x1, y1, k):
            img = QImage(max(1, round((x1 - x) * k)), max(1, round((y1 - y) * k)), QImage.Format.Format_ARGB32_Premultiplied); img.fill(0); r.setViewBox(QRectF(x, y, x1 - x, y1 - y))
            p = QPainter(img); p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); r.render(p, QRectF(0, 0, img.width(), img.height())); p.end()
            return np.frombuffer(img.constBits().asstring(img.sizeInBytes()), np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :img.width()].copy()
        if self.on == "room" or self.motion and self.motion["type"] in ("fall", "rise"): x, y, x1, y1 = 0, 0, w, h
        else:                                    # a small one first, to see how far it reaches: wings go well past a chest
            x, y = -OVER * w, -OVER * h; ys, xs = np.where(drawn(x, y, x + (1 + 2 * OVER) * w, y + (1 + 2 * OVER) * h, 0.25)[..., 3] > 0)
            if not len(xs): raise looks.Bad("one of the drawings is empty, or far outside its viewBox")
            x, y, x1, y1 = x + xs.min() * 4 - 6, y + ys.min() * 4 - 6, x + xs.max() * 4 + 10, y + ys.max() * 4 + 10
        k = min(1.0, MAX_TEXTURE / max(x1 - x, y1 - y)); a = drawn(x, y, x1, y1, k); out = [(k, a, x, y)]; self.box = (x, y, x1, y1)
        if not a[..., 3].any(): raise looks.Bad("one of the drawings is empty, or outside its viewBox")
        while min(a.shape[:2]) > 60 and len(out) < 5: a = cv2.resize(a, (a.shape[1] // 2, a.shape[0] // 2), interpolation=cv2.INTER_AREA); out.append((a.shape[1] / (x1 - x), a, x, y))
        return out

    def mip(self, scale, mips=None):
        """The smallest kept picture that is still sharp at this many pixels to a unit."""
        return next((x for x in reversed(mips or self.mips) if x[0] >= scale * 0.95), (mips or self.mips)[0])

    def image(self, scale, mips=None):
        k, a, x, y = self.mip(scale, mips); key = id(a)
        if key not in self.images: self.images[key] = QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format.Format_ARGB32_Premultiplied)
        return k, self.images[key], x, y

    def moved(self, t):
        """How its motion has moved it at time t: a 2 x 3 array in the drawing's own coordinates, and how far a passing pattern has got."""
        if not self.motion: return self._grown(None), 0.0
        m = self.motion; x, y = m["at"]; s = m["speed"]; kind = m["type"]; a, k, dy = 0.0, 1.0, 0.0
        if kind in ("fall", "rise"): return self._grown(None), (t * s * 160.0) % self.size[1] * (1 if kind == "fall" else -1)
        if kind == "spin": a = t * s * 2.6
        elif kind == "sway": a = 0.16 * math.sin(t * s * 3.0)
        elif kind == "bob": dy = 0.022 * self.size[1] * math.sin(t * s * 3.4)
        elif kind == "pulse": k = 1 + 0.09 * math.sin(t * s * 5.0)
        c, n = k * math.cos(a), k * math.sin(a)
        return self._grown(np.array([[c, -n, x - c * x + n * y], [n, c, y - n * x - c * y + dy]])), 0.0

    def _grown(self, m):
        """Made bigger or smaller about its own middle ("make the beard bigger")."""
        if self.k == 1.0: return m
        x, y = (self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2; g = np.array([[self.k, 0, x - self.k * x], [0, self.k, y - self.k * y]])
        return _mul(m, g) if m is not None else g


class Worn:
    """A whole look, ready to wear."""

    def __init__(self, look):
        self.name = look["name"]; self.look = look; self.pieces = [Piece(p) for p in look["parts"] if p.get("svg")]
        self.colors = [p for p in look["parts"] if p.get("recolor")]; self.needs = looks.needs(look)

    def grow(self, k):
        for x in self.pieces: x.k = min(3.0, max(0.4, x.k * k))


def _mul(m, n):
    """m after n, both 2 x 3."""
    return np.c_[m[:, :2] @ n[:, :2], m[:, :2] @ n[:, 2] + m[:, 2]] if n is not None else m


def lay_flat(p, piece, m, t, mips=None):
    """Lay a piece down as a flat, stretched picture."""
    mo, slide = piece.moved(t); m = _mul(m, mo); scale = math.sqrt(abs(np.linalg.det(m[:, :2])))
    if not np.isfinite(m).all() or scale < 1e-3 or scale > 40: return
    k, img, x, y = piece.image(scale, mips); m = np.c_[m[:, :2] / k, m[:, 2] + m[:, :2] @ (x, y)]
    p.save(); p.setTransform(QTransform(m[0, 0], m[1, 0], m[0, 1], m[1, 1], m[0, 2], m[1, 2]), True)
    if slide:
        p.setClipRect(QRectF(0, 0, img.width(), img.height())); p.drawImage(QRectF(0, slide * k, img.width(), img.height()), img); p.drawImage(QRectF(0, (slide - math.copysign(piece.size[1], slide)) * k, img.width(), img.height()), img)
    else: p.drawImage(0, 0, img)
    p.restore()


def bend(piece, pose, pins, t, w, h, step=12):
    """A drawing on the face, bent onto this one. Returns (x, y, picture) or None. For every pixel of the picture it works out which point of the
    flat face is there: first as if the head were stiff, then pulled by the pins nearby; far from the face (a hat, a long beard) the pull fades."""
    k = pose.width / WIDE; ux, uy = pose.up
    if k < 0.02: return None
    rot = np.array([[-uy, -ux], [ux, -uy]]) * k                                # flat face -> picture, as a stiff head
    x0, y0, x1, y1 = piece.box; mo, slide = piece.moved(t)
    if slide or mo is not None: x0, y0, x1, y1 = min(x0, 0), min(y0, 0), max(x1, piece.size[0]), max(y1, piece.size[1])
    if piece.k > 1 or (piece.motion or {}).get("type") in ("spin", "sway"): mx, my, far = (x0 + x1) / 2, (y0 + y1) / 2, max(piece.k, 1.0) * math.hypot(x1 - x0, y1 - y0) / 2; x0, y0, x1, y1 = mx - far, my - far, mx + far, my + far
    corners = (np.array([(x0, y0), (x1, y0), (x0, y1), (x1, y1)]) - SEAT) @ rot.T + pose.seat; pad = 0.35 * pose.width
    l, u = np.floor(corners.min(0) - pad).astype(int); r, d = np.ceil(corners.max(0) + pad).astype(int); l, u, r, d = max(0, l), max(0, u), min(w, r), min(h, d)
    if r - l < 2 or d - u < 2: return None
    inv = np.linalg.inv(rot); gx, gy = np.meshgrid(np.arange(l, r + step, step), np.arange(u, d + step, step)); shape = gx.shape
    at = (np.stack([gx.ravel(), gy.ravel()], 1) - pose.seat) @ inv.T + SEAT
    if pins is not None:
        now = (pins - pose.seat) @ inv.T + SEAT; pull = PIN_AT - now; dist = ((at[:, None, :] - now[None]) ** 2).sum(2)
        g = 1.0 / (dist + 90.0) ** 2; gs = g.sum(1, keepdims=True); move = (g @ pull) / gs
        out = np.maximum(0, np.sqrt(dist.min(1)) - 45.0); reach = np.where(at[:, 1] < 440, 55.0, np.where(at[:, 1] > 800, 260.0, 130.0)); at = at + move * np.exp(-(out / reach) ** 2)[:, None]
    if mo is not None: a = np.linalg.inv(np.r_[mo, [[0, 0, 1]]])[:2]; at = at @ a[:, :2].T + a[:, 2]
    scale, tex, tx, ty = piece.mip(k); grid = ((at - (tx, ty)) * scale - 0.5).astype(np.float32).reshape(*shape, 2)
    if slide: grid[..., 1] -= slide * scale
    full = cv2.warpAffine(grid, np.array([[step, 0, 0], [0, step, 0]], np.float32), (r - l, d - u), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if slide: full[..., 1] %= tex.shape[0]
    return l, u, cv2.remap(tex, full, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def as_image(a):
    a = np.ascontiguousarray(a); return QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()


ORDER = ("room", "torso", "thigh", "shin", "knee", "upper_arm", "shoulder", "forearm", "elbow", "face", "wrist", "hand", "fingers", "knuckles", "fingertips", "thing", "beside")


def _rank(piece):
    q = piece.places[0]; q = q if q in ORDER else "thing" if q.startswith("thing:") else q.partition("_")[2]
    return ORDER.index(q) if q in ORDER else 0


def draw_look(p, worn_list, pose, pins, seen, t, w, h, behind=False, others=()):
    """Everything one person wears, in an order that makes sense: chest, arms, face, hands."""
    pieces = sorted((x for worn in worn_list for x in worn.pieces if x.behind == behind), key=_rank)
    if not pieces: return
    body = body_of(pose, seen.bodies) if any(x.places[0] not in ("face", "beside", "room") for x in pieces) else None; hands = hands_of(pose, body, seen.hands, others) if seen.hands else {}
    for x in pieces:
        for place in x.places:
            if place == "face":
                got = bend(x, pose, pins, t, w, h)
                if got: p.drawImage(got[0], got[1], as_image(got[2]))
            elif place == "beside":
                m, x.side = beside_spot(pose, w, h, x.side); lay_flat(p, x, m, t, x.other if x.side == "left" else None)
            elif place.startswith("thing:"):
                for name, _, box in seen.things:
                    if name == place[6:]: lay_flat(p, x, thing_spot(box), t)
            else:
                for m in spots(place, pose, body, hands, w, h): lay_flat(p, x, m, t)


# ------------------------------------------------------------------ who has the ball
def holder(name, seen, faces):
    """The face (its place in the list) of whoever has this thing, or None. By their hands when those can be seen, else by who it is next to."""
    boxes = [b for n, _, b in seen.things if n == name]; best = None
    for l, t, r, b in boxes:
        for i, pose in enumerate(faces):
            gap = lambda q: math.hypot(max(l - q[0], 0, q[0] - r), max(t - q[1], 0, q[1] - b)) / max(1.0, pose.width)
            body = body_of(pose, seen.bodies); pts = [x[9] for x in hands_of(pose, body, seen.hands, [f for f in faces if f is not pose]).values()]
            if body is not None: pts += [body[k, :2] + 0.35 * (body[k, :2] - body[k - 2, :2]) for k in (15, 16) if body[k, 2] > 0.4]
            d = min((gap(q) for q in pts), default=9.0)
            if d > 0.75: d = 1.0 + gap(pose.chin) if gap(pose.chin) < (1.2 if pts else 2.4) else 9.0
            if d < 5 and (best is None or d < best[0]): best = (d, i)
    return best[1] if best else None


# ------------------------------------------------------------------ the color of hair and clothes
class Outline:
    """Hair, clothes and background from the selfie model, as three small pictures of how sure it is, and where the head was then."""
    __slots__ = ("hair", "clothes", "back", "pose", "at")

    def __init__(self, hair, clothes, back, pose=None, at=0.0): self.hair, self.clothes, self.back, self.pose, self.at = hair, clothes, back, pose, at


def _now(mask, outline, pose, w, h):
    """An outline from a moment ago, moved to where the head is now, at the size w x h."""
    mh, mw = mask.shape; m = np.array([[w / mw, 0, 0], [0, h / mh, 0]], float)
    if pose is not None and outline.pose is not None:
        o = outline.pose; k = min(1.25, max(0.8, pose.width / max(1.0, o.width))); a = math.radians(max(-20, min(20, pose.tilt - o.tilt))); c, n = k * math.cos(a), k * math.sin(a)
        far = math.dist(o.middle, pose.middle)
        if far < 1.0 * o.width: m = _mul(np.array([[c, -n, pose.middle[0] - c * o.middle[0] + n * o.middle[1]], [n, c, pose.middle[1] - n * o.middle[0] - c * o.middle[1]]]), m)
    return cv2.warpAffine(mask, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _snug(mask, gray, r):
    """Pull a soft outline onto the edges of the picture itself."""
    try: return np.clip(cv2.ximgproc.guidedFilter(gray, mask, r, 1e-3), 0, 1)
    except (AttributeError, cv2.error): return cv2.GaussianBlur(mask, (0, 0), 1.5)


def _like(hsv, was, seed=None):
    """Which pixels are this color, light or shaded: a picture of 0 and 1. seed: where the clothes surely are; the exact shade is learned there,
    so that a red shirt is told from the skin beside it."""
    r, g, b = (int(was[i:i + 2], 16) for i in (1, 3, 5)); hh, ss, vv = cv2.cvtColor(np.uint8([[[b, g, r]]]), cv2.COLOR_BGR2HSV)[0, 0].astype(int)
    h, s, v = hsv[..., 0].astype(np.int16), hsv[..., 1], hsv[..., 2]
    if vv < 60: return (v < 85).astype(np.uint8)
    if ss < 50: return ((s < 60) & (v > (165 if vv > 200 else 60)) & (v < (256 if vv > 200 else 200))).astype(np.uint8)
    off = (h - hh + 90) % 180 - 90; got = ((np.abs(off) < (11 if 5 <= hh <= 35 else 16)) & (s > 60) & (v > 30)).astype(np.uint8)
    pick = got > 0 if seed is None else (got > 0) & seed
    if seed is None or pick.sum() < 60: return got
    mid, full = float(np.median(off[pick])), float(np.median(s[pick]))
    return ((np.abs(off - mid) < 9) & (s > max(60, 0.6 * full)) & (v > 25)).astype(np.uint8)


def recolor(bgr, outline, jobs, pose=None, others=(), body=None, kept=None):
    """The frame with hair or clothes in another color. jobs: the recolor parts of a look. Folds, strands and light are kept: only the color changes.
    kept: a dict that lives as long as the look, to hold the brightness steady. Returns (frame, [what couldn't be found])."""
    h, w = bgr.shape[:2]; k = 2 if w > 700 else 1; small = cv2.resize(bgr, (w // k, h // k), interpolation=cv2.INTER_AREA) if k > 1 else bgr; sh, sw = small.shape[:2]
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32); out = bgr; missing = []; kept = {} if kept is None else kept; hsv = None; sp = None
    if pose is not None: sp = type(pose).of([v / k if i not in (2, 3) else v for i, v in enumerate(pose.numbers())])
    then = Outline(outline.hair, outline.clothes, outline.back, type(pose).of([v / k if i not in (2, 3) else v for i, v in enumerate(outline.pose.numbers())]) if pose is not None and outline.pose is not None else None)
    for n, job in enumerate(jobs):
        mask = _now(outline.hair if job["recolor"] == "hair" else outline.clothes, then, sp, sw, sh)
        if others and sp is not None:                                          # only this person's: every pixel belongs to the nearest neck
            yy, xx = np.mgrid[0:sh, 0:sw]; near = lambda q: ((xx - q.chin[0]) / q.width) ** 2 + (0.35 * (yy - q.chin[1]) / q.width) ** 2; mine = near(sp)
            for o in others: mask = np.where(near(type(o).of([v / k if i not in (2, 3) else v for i, v in enumerate(o.numbers())])) < mine, 0, mask).astype(np.float32)
        if job.get("from"):                                                    # "my red shirt": the red that touches clothes, right up to its edges
            hsv = cv2.cvtColor(cv2.GaussianBlur(small, (0, 0), 1.2), cv2.COLOR_BGR2HSV) if hsv is None else hsv; like = _like(hsv, job["from"], mask > 0.6); seed = (mask > 0.5).astype(np.uint8) & like
            r = max(3, int(0.15 * max(sw, sh))); room = cv2.dilate((mask > 0.4).astype(np.uint8), np.ones((r, r), np.uint8)); like = cv2.morphologyEx(like & room, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)); _, lab = cv2.connectedComponents(like, connectivity=4)
            hits = np.bincount(lab[seed > 0], minlength=lab.max() + 1); size = np.bincount(lab.ravel()); good = (hits > 0.12 * size) & (hits > 20); good[0] = False; mask = cv2.GaussianBlur(good[lab].astype(np.float32), (0, 0), 1.0)
        else: mask = _snug(mask, gray / 255.0, max(3, sw // 90)); mask = np.clip((mask - 0.3) / 0.4, 0, 1)
        if (mask > 0.5).mean() < 0.0012: missing.append(job); continue
        mean = float((gray * mask).sum() / max(1.0, mask.sum())); mean = kept[n] = 0.9 * kept.get(n, mean) + 0.1 * mean
        t = np.array([int(job["to"][i:i + 2], 16) for i in (5, 3, 1)], np.float32); light = (gray + 14.0) / (mean + 14.0); light = np.clip(light, 0.3, 2.2)[..., None]
        new = t * np.minimum(light, 1.0) + (255 - t) * np.clip(light - 1.0, 0, 1) * 0.55
        new = 0.93 * new + 0.07 * small                                        # a trace of what was there keeps it from looking like paint
        if k > 1: new = cv2.resize(new, (w, h), interpolation=cv2.INTER_LINEAR); mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_LINEAR); fine = bgr.astype(np.float32); new += 0.5 * (fine - cv2.GaussianBlur(fine, (0, 0), 1.6))
        ys, xs = np.where(mask[::8, ::8] > 0.01)
        if not len(xs): continue
        y0, y1, x0, x1 = ys.min() * 8, min(h, ys.max() * 8 + 16), xs.min() * 8, min(w, xs.max() * 8 + 16); a = mask[y0:y1, x0:x1, None]
        if out is bgr: out = bgr.copy()
        out[y0:y1, x0:x1] = np.clip(out[y0:y1, x0:x1] * (1 - a) + new[y0:y1, x0:x1] * a, 0, 255).astype(np.uint8)
    return out, missing


def _inside(bodies, w, h):
    """What is surely a person, from the joints alone: the trunk and the arms. It fills the holes an outline can have in plain clothes."""
    k = 4; m = np.zeros((h // k + 1, w // k + 1), np.uint8); at = lambda q: (int(np.clip(q[0], -4 * w, 5 * w) / k), int(np.clip(q[1], -4 * h, 5 * h) / k))
    for b in bodies:
        l, r = b[12], b[11]; wide = math.dist(l[:2], r[:2])
        if min(l[2], r[2]) < 0.5 or wide < 12: continue
        hips = [b[24, :2], b[23, :2]] if min(b[24, 2], b[23, 2]) > 0.5 else [l[:2] + (0.08 * (r[0] - l[0]), 1.4 * wide), r[:2] - (0.08 * (r[0] - l[0]), -1.4 * wide)]
        cv2.fillPoly(m, [np.array([at(l), at(r), at(hips[1]), at(hips[0])], np.int32)], 255)
        for a, c, thick in ((12, 14, 0.2), (14, 16, 0.13), (11, 13, 0.2), (13, 15, 0.13)):
            if min(b[a, 2], b[c, 2]) > 0.5: cv2.line(m, at(b[a]), at(b[c]), 255, max(1, int(thick * wide / k)))
    return cv2.resize(cv2.GaussianBlur(m, (0, 0), 1.5), (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0


def behind(layer, outline, pose, w, h, bodies=()):
    """Cut the person out of a layer (a QImage w x h) so that it lies behind them."""
    a = np.frombuffer(layer.bits().asstring(layer.sizeInBytes()), np.uint8).reshape(h, layer.bytesPerLine() // 4, 4)[:, :w]
    back = _now(outline.back, outline, pose, w, h); back = np.clip((back - 0.35) / 0.4, 0, 1)
    if len(bodies): back = np.minimum(back, 1 - _inside(bodies, w, h))
    return as_image((a * back[..., None]).astype(np.uint8))
