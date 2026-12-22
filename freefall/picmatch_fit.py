"""Lining a 3D model up with a picture: where the camera stood, which slider sizes fit, where the light came from, and how
close the result is. Only numpy and Pillow, no AI, no window, nothing that differs between a Mac and a PC.

Everything here works from the model's own triangles (millimetres, z up, the front of the object facing -y). picmatch.py
runs it; picmatch_blender.py renders with exactly the same camera, so the pictures can be laid on top of each other.
"""
import math

import numpy as np
from PIL import Image


# ------------------------------------------------------------------ colour
def to_linear(c):
    c = np.asarray(c, dtype="float64")
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(np.asarray(c, dtype="float64"), 0, None)
    return np.clip(np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055), 0, 1)


def lab(rgb):
    """sRGB 0..1 to CIE Lab, where a distance of about 2 is just noticeable."""
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) / np.array([[0.95047], [1.0], [1.08883]])
    x = to_linear(rgb) @ m.T
    f = np.where(x > 0.008856, np.cbrt(np.maximum(x, 1e-9)), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def hex_rgb(h, default=(0.7, 0.7, 0.7)):
    h = str(h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c + c for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) if len(h) == 6 else tuple(default)
    except ValueError:
        return tuple(default)


def rgb_hex(rgb):
    return "#" + "".join(f"{int(round(min(1, max(0, float(v))) * 255)):02x}" for v in rgb)


def shrunk(img, side):
    """A PIL image with its long side at most `side`, as an sRGB array 0..1."""
    im = img.convert("RGB"); k = min(1.0, side / max(im.size))
    if k < 1:
        im = im.resize((max(8, round(im.width * k)), max(8, round(im.height * k))), Image.LANCZOS)
    return np.asarray(im, dtype="float64") / 255


def resize_mask(mask, w, h):
    return np.asarray(Image.fromarray((np.asarray(mask) > 0.5).astype("uint8") * 255).resize((w, h), Image.BOX)) > 127


# ------------------------------------------------------------------ the object in the picture
def _blur(a, n=1):
    for _ in range(n):
        p = np.pad(a, ((1, 1), (1, 1)) + ((0, 0),) * (a.ndim - 2), mode="edge")
        a = (p[1:-1, 1:-1] * 4 + (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 2 + p[:-2, :-2] + p[2:, 2:] + p[:-2, 2:] + p[2:, :-2]) / 16
    return a


def _palette(x, k=6, seed=0):
    """k typical colours with their spread and share: a small, repeatable k-means."""
    x = np.asarray(x); rng = np.random.default_rng(seed)
    if len(x) > 4000:
        x = x[rng.choice(len(x), 4000, replace=False)]
    if not len(x):
        return np.zeros((1, 3)), np.full(1, 400.0), np.ones(1)
    c = [x[rng.integers(len(x))]]
    for _ in range(min(k, len(x)) - 1):
        c.append(x[int(np.argmax(np.min([((x - v) ** 2).sum(1) for v in c], 0) * rng.random(len(x)) ** 0.3))])
    c = np.array(c)
    for _ in range(10):
        near = ((x[:, None] - c[None]) ** 2).sum(2).argmin(1)
        c = np.array([x[near == i].mean(0) if (near == i).any() else c[i] for i in range(len(c))])
    d = ((x[:, None] - c[None]) ** 2).sum(2); near = d.argmin(1); share = np.bincount(near, minlength=len(c)) / len(x)
    var = np.array([max(12.0, d[near == i, i].mean() / 3) if (near == i).any() else 400.0 for i in range(len(c))])
    return c, var, share


def _loglike(x, pal):
    c, var, share = pal
    d = ((x[..., None, :] - c) ** 2).sum(-1)
    return np.log((share * var ** -1.5 * np.exp(-0.5 * d / var)).sum(-1) + 1e-12)


def _grow(m, n):
    for _ in range(max(0, n)):
        p = np.pad(m, 1); m = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    return m


def _biggest(m):
    """The largest connected piece of a mask, with its holes kept."""
    m = m.astype(bool); lab_ = np.where(m, np.arange(m.size).reshape(m.shape) + 1, 0)
    while True:
        p = np.pad(lab_, 1); new = np.where(m, np.max([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]], 0), 0)
        if (new == lab_).all():
            break
        lab_ = new
    if not m.any():
        return m
    ids, n = np.unique(lab_[m], return_counts=True)
    return lab_ == ids[n.argmax()]


def object_mask(rgb, box=None, outline=None):
    """Which pixels are the object. box: (left, top, right, bottom) and outline: [(x, y), ...], both as shares of the picture
    (0..1), as whoever looked at the picture gave them. They say roughly where; the picture's own colours settle the edge.
    Returns a bool array the size of rgb."""
    from PIL import ImageDraw
    big_h, big_w = rgb.shape[:2]; small = shrunk(Image.fromarray((rgb * 255).round().astype("uint8")), 220); h, w = small.shape[:2]
    x = _blur(lab(small)); side = max(w, h)
    hint = Image.new("L", (w, h), 0); d = ImageDraw.Draw(hint)
    pts = [(float(a) * w, float(b) * h) for a, b in (outline or []) if 0 <= float(a) <= 1.001 and 0 <= float(b) <= 1.001]
    good = len(pts) >= 6
    if good:
        d.polygon(pts, fill=255)
    else:
        l, t, r, b = box or (0.08, 0.08, 0.92, 0.92)
        d.rectangle([l * w, t * h, r * w, b * h], fill=255)
    hint = np.asarray(hint) > 127
    if hint.mean() < 0.002 or hint.mean() > 0.985:
        yy, xx = np.mgrid[0:h, 0:w]; hint = ((xx / w - 0.5) / 0.42) ** 2 + ((yy / h - 0.5) / 0.42) ** 2 < 1; good = False
    band = max(2, round(side * (0.03 if good else 0.02)))
    outside = ~_grow(hint, band); inside = ~_grow(~hint, band if good else round(side * 0.12))
    if not good:                                             # only a box: the middle counts as the object where it differs from the rim
        inside &= _loglike(x, _palette(x[outside] if outside.sum() > 50 else x[[0, -1]].reshape(-1, 3))) < -9
    if not outside.sum() > 30:
        outside = np.zeros_like(hint); outside[[0, -1]] = True; outside[:, [0, -1]] = True; outside &= ~inside
    if not inside.sum() > 30:
        inside = ~_grow(~hint, band)
    p = (hint if good else inside).astype(float); near = _blur(hint.astype(float), band * 2)
    for _ in range(3):                                       # a colour found nowhere outside is the object's, even one not met in the middle of it
        fg = _palette(x[inside | ((p > 0.8) & hint)]); bg = _palette(x[outside | ((p < 0.2) & ~inside)])
        z = np.clip(np.logaddexp(_loglike(x, fg), -13.0) - _loglike(x, bg), -6, 6) + np.log((near + 0.03) / (1.03 - near)) * (1.6 if good else 0.8)
        for _ in range(12):                                  # neighbours of the same colour agree with each other
            pp = np.pad(p, 1, mode="edge"); xx = np.pad(x, ((1, 1), (1, 1), (0, 0)), mode="edge"); pull = 0
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                a = pp[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]; q = xx[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]
                pull = pull + np.exp(-((x - q) ** 2).sum(-1) / 120) * (2 * a - 1)
            p = 1 / (1 + np.exp(-np.clip(z + 1.6 * pull, -30, 30))); p[outside] = 0; p[inside] = np.maximum(p[inside], 0.9 if good else 0.6)
    m = _biggest(p > 0.5)
    m = _grow(~_biggest(~np.pad(_grow(m, 1), 1))[1:-1, 1:-1], 0)      # one outline, small holes filled
    m = ~_grow(~m, 1)
    if m.mean() < 0.002:
        m = hint
    return np.asarray(Image.fromarray(_blur(m.astype("float32"), 2).astype("float32")).resize((big_w, big_h), Image.BICUBIC)) > 0.5


# ------------------------------------------------------------------ the camera
class Camera:
    """Where the picture was taken from. az: degrees round to the right from the front; el: degrees up; roll: degrees;
    scale: picture widths per millimetre at the middle of the object; persp: object size over distance (0 is a very long lens);
    cx, cy: where the middle of the object lands, as shares of the picture's long side from its centre."""
    KEYS = ("az", "el", "roll", "scale", "persp", "cx", "cy")

    def __init__(self, az=30.0, el=20.0, roll=0.0, scale=0.006, persp=0.15, cx=0.0, cy=0.0, centre=(0, 0, 0), radius=50.0):
        self.az, self.el, self.roll, self.scale, self.persp, self.cx, self.cy = map(float, (az, el, roll, scale, persp, cx, cy))
        self.centre = tuple(float(v) for v in centre); self.radius = float(radius)

    def but(self, **k):
        d = self.asdict(); d.update(k); return Camera(**d)

    def asdict(self):
        return {**{k: getattr(self, k) for k in self.KEYS}, "centre": list(self.centre), "radius": self.radius}

    def axes(self):
        a, e, r = np.radians([self.az, self.el, self.roll])
        right = np.array([math.cos(a), math.sin(a), 0.0]); fwd = -np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
        up = np.cross(right, fwd); c, s = math.cos(r), math.sin(r)
        return c * right + s * up, -s * right + c * up, fwd

    @property
    def dist(self):
        return self.radius / max(self.persp, 1e-3)

    def position(self):
        return np.array(self.centre) - self.axes()[2] * self.dist

    def project(self, pts, w, h):
        """Pixels (x right, y down) and depth (mm in front of the camera) of points."""
        r, u, f = self.axes(); q = np.asarray(pts, dtype="float64") - self.centre; side = max(w, h)
        z = self.dist + q @ f; k = self.scale * self.dist * side / np.maximum(z, 1e-6)
        return np.stack([w / 2 + self.cx * side + k * (q @ r), h / 2 + self.cy * side - k * (q @ u)], -1), z

    def blender(self):
        """The same camera in Blender's terms: a 4x4 matrix (mm), the lens on a 36 mm sensor, and the shifts."""
        r, u, f = self.axes(); m = np.eye(4); m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = r, u, -f, self.position()
        return {"matrix": m.tolist(), "lens": self.scale * self.dist * 36.0, "shift_x": -self.cx, "shift_y": self.cy}

    def framed(self, pts, box):
        """This camera with the object filling the same box in the picture: (left, top, right, bottom) in shares of the long
        side from the centre. No drawing, just the corners of the shape."""
        c = self
        for _ in range(4):
            p, _z = c.project(pts, 1000, 1000); p = p / 1000 - 0.5; lo, hi = p.min(0), p.max(0)
            k = math.sqrt(max(1e-6, (box[2] - box[0]) * (box[3] - box[1])) / max(1e-6, float(np.prod(hi - lo))))
            mid = (lo + hi) / 2
            c = c.but(scale=c.scale * k, cx=(box[0] + box[2]) / 2 - (mid[0] - c.cx) * k, cy=(box[1] + box[3]) / 2 - (mid[1] - c.cy) * k)
        return c


# ------------------------------------------------------------------ drawing triangles
def face_normals(tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]); a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-12)[:, None], a / 2


def raster(tris, cam, w, h, cull=True):
    """(triangle number at each pixel or -1, its corner weights (h, w, 3))."""
    ids = np.full(h * w, -1, dtype=np.int64); near = np.zeros(h * w); bary = np.zeros((h * w, 3), dtype="float32")
    if not len(tris):
        return ids.reshape(h, w), bary.reshape(h, w, 3)
    p, z = cam.project(tris.reshape(-1, 3), w, h); p = p.reshape(-1, 3, 2); z = z.reshape(-1, 3)
    a, b, c = p[:, 0], p[:, 1], p[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    ok = (z.min(1) > cam.dist * 0.02) & ((area < -1e-9) if cull else (np.abs(area) > 1e-9))
    x0 = np.clip(np.ceil(p[..., 0].min(1) - 0.5), 0, w).astype(int); x1 = np.clip(np.floor(p[..., 0].max(1) - 0.5), -1, w - 1).astype(int)
    y0 = np.clip(np.ceil(p[..., 1].min(1) - 0.5), 0, h).astype(int); y1 = np.clip(np.floor(p[..., 1].max(1) - 0.5), -1, h - 1).astype(int)
    bw, bh = x1 - x0 + 1, y1 - y0 + 1; ok &= (bw > 0) & (bh > 0); which = np.nonzero(ok)[0]
    if not len(which):
        return ids.reshape(h, w), bary.reshape(h, w, 3)
    size = bw[which] * bh[which]; ends = np.cumsum(size); start = 0
    while start < len(which):                                 # a few million candidate pixels at a time, whatever the size of the model
        stop = max(start + 1, int(np.searchsorted(ends, (ends[start - 1] if start else 0) + 3_000_000, "right"))); t = which[start:stop]; n = size[start:stop]
        ti = np.repeat(t, n); off = np.arange(len(ti)) - np.repeat(np.cumsum(n) - n, n)
        px = x0[ti] + off % bw[ti]; py = y0[ti] + off // bw[ti]; X, Y = px + 0.5, py + 0.5; A, B, C = a[ti], b[ti], c[ti]; ar = area[ti]
        w0 = ((B[:, 0] - X) * (C[:, 1] - Y) - (B[:, 1] - Y) * (C[:, 0] - X)) / ar
        w1 = ((C[:, 0] - X) * (A[:, 1] - Y) - (C[:, 1] - Y) * (A[:, 0] - X)) / ar; w2 = 1 - w0 - w1
        hit = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6); ti, w0, w1, w2 = ti[hit], w0[hit], w1[hit], w2[hit]; at = py[hit] * w + px[hit]
        inv = w0 / z[ti, 0] + w1 / z[ti, 1] + w2 / z[ti, 2]
        order = np.argsort(inv, kind="stable"); at, inv, ti = at[order], inv[order], ti[order]
        best = np.zeros(h * w); best[at] = inv; last = np.full(h * w, -1, dtype=np.int64); last[at] = np.arange(len(at))
        win = (last >= 0) & (best > near); j = last[win]; near[win] = best[win]; ids[win] = ti[j]
        W = np.stack([w0[order][j] / z[ti[j], 0], w1[order][j] / z[ti[j], 1], w2[order][j] / z[ti[j], 2]], -1); bary[win] = W / W.sum(1, keepdims=True)
        start = stop
    return ids.reshape(h, w), bary.reshape(h, w, 3)


def thin(tris, part, limit=5000):
    """The same shape in at most about `limit` triangles, for the fitting, which draws it thousands of times: corners that fall in the
    same small cell become one."""
    if len(tris) <= limit:
        return tris, part
    p = tris.reshape(-1, 3); lo = p.min(0); span = float((p.max(0) - lo).max()) or 1.0; cells = 200
    while True:
        q = np.floor((p - lo) / span * cells).astype(np.int64); key = ((q[:, 0] * 1024 + q[:, 1]) * 1024 + q[:, 2]) * 64 + np.repeat(part, 3) % 64; k = key.reshape(-1, 3)
        keep = (k[:, 0] != k[:, 1]) & (k[:, 1] != k[:, 2]) & (k[:, 0] != k[:, 2])
        if keep.sum() <= limit or cells < 40:
            break
        cells = int(cells * 0.8)
    _, inv, n = np.unique(key, return_inverse=True, return_counts=True); mid = np.stack([np.bincount(inv, p[:, i]) for i in range(3)], 1) / n[:, None]
    return mid[inv].reshape(-1, 3, 3)[keep], part[keep]


def smooth_normals(tris, crease=38.0):
    """A normal for each corner, averaged over the faces round it that meet at less than `crease` degrees."""
    n, area = face_normals(tris); span = float(np.ptp(tris.reshape(-1, 3), axis=0).max()) or 1.0
    key = np.round(tris.reshape(-1, 3) / span * 2e5).astype(np.int64)
    _, vid = np.unique(key, axis=0, return_inverse=True); vid = vid.reshape(-1); face = np.repeat(np.arange(len(tris)), 3)
    order = np.argsort(vid, kind="stable"); v = vid[order]; f = face[order]; count = np.bincount(v); count = count[v]
    first = np.concatenate([[True], v[1:] != v[:-1]]); start = np.maximum.accumulate(np.where(first, np.arange(len(v)), 0))
    out = np.zeros((len(v), 3)); lim = math.cos(math.radians(crease))
    for k in range(int(min(count.max(), 400))):               # the kth face at each corner's vertex, for every corner at once
        has = count > k; other = f[start[has] + k]; ok = (n[other] * n[f[has]]).sum(1) > lim
        out[np.nonzero(has)[0][ok]] += n[other[ok]] * area[other[ok]][:, None]
    res = np.zeros_like(out); res[order] = out; L = np.linalg.norm(res, axis=1, keepdims=True)
    return np.where(L > 1e-12, res / np.maximum(L, 1e-12), n[face]).reshape(-1, 3, 3)


def views(tris, part, cam, w, h, normals=None):
    """What the camera sees: {"mask", "part" (or -1), "normal", "tri"}."""
    ids, bary = raster(tris, cam, w, h); seen = ids >= 0; nm = np.zeros((h, w, 3)); pt = np.full((h, w), -1)
    if seen.any():
        i = ids[seen]; pt[seen] = part[i]
        v = (normals[i] * bary[seen][..., None]).sum(1) if normals is not None else face_normals(tris[i])[0]
        nm[seen] = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return {"mask": seen, "part": pt, "normal": nm, "tri": ids}


def seen_share(tris, cam):
    """How much of the outside of the model (by area) the picture shows at all; the rest is a guess whoever made the model took. Faces that
    cannot be seen from anywhere, buried where two parts join, are left out."""
    _, area = face_normals(tris); R = cam.radius

    def lit(c):
        ids, _b = raster(tris, c, 420, 420); n = np.bincount(ids[ids >= 0], minlength=len(tris)); p, _z = c.project(tris.reshape(-1, 3), 420, 420); p = p.reshape(-1, 3, 2)
        flat = -((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])) / 2
        return np.where(flat > 1e-6, np.clip(n / np.maximum(flat, 1e-6), 0, 1), 0) if len(tris) else n
    here = lit(cam); ever = here.copy()
    for el in (-50, -10, 25, 60, 88):
        for az in range(0, 360, 60 if el < 80 else 360):
            ever = np.maximum(ever, lit(Camera(az, el, 0, 0.4 / R, 0.15, 0, 0, cam.centre, R)))
    return float(min(1.0, (area * here).sum() / max((area * ever).sum(), 1e-9)))


# ------------------------------------------------------------------ fitting
class Target:
    """The picture as the fitting sees it, at one size."""

    def __init__(self, rgb, mask, side):
        im = shrunk(Image.fromarray((rgb * 255).round().astype("uint8")), side); self.h, self.w = im.shape[:2]
        self.lab = _blur(lab(im)); self.rgb = im; self.flat = self.lab * [0.4, 1, 1];      # shadows change how light a thing is far more than its hue
        self.mask = resize_mask(mask, self.w, self.h)
        if not self.mask.any():
            self.mask[self.h // 2, self.w // 2] = True
        x = self.flat[self.mask]; self.total = max(float(((x - x.mean(0)) ** 2).sum()), 1e-6); s = max(self.w, self.h)
        yy, xx = np.nonzero(self.mask); self.box = ((xx.min() - self.w / 2) / s, (yy.min() - self.h / 2) / s, (xx.max() + 1 - self.w / 2) / s, (yy.max() + 1 - self.h / 2) / s)
        self.n = int(self.mask.sum())
        g = np.sqrt(((np.roll(self.lab, -1, 1) - np.roll(self.lab, 1, 1)) ** 2).sum(-1) + ((np.roll(self.lab, -1, 0) - np.roll(self.lab, 1, 0)) ** 2).sum(-1)); g[[0, -1]] = 0; g[:, [0, -1]] = 0
        self.lines = np.clip(_blur(np.clip(g / max(np.percentile(g[self.mask], 88), 1e-6), 0, 1), 2) * 1.35, 0, 1)      # where the picture has an edge of its own, a pixel or two wide


def _creases(v):
    """The lines someone would draw on the model: where one part meets another, or the surface turns sharply or drops away."""
    m, p, n = v["mask"], v["part"], v["normal"]; e = np.zeros_like(m)
    for ax in (0, 1):
        a = [slice(None)] * 2; b = [slice(None)] * 2; a[ax] = slice(1, None); b[ax] = slice(None, -1); a, b = tuple(a), tuple(b)
        e[a] |= m[a] & m[b] & ((p[a] != p[b]) | ((n[a] * n[b]).sum(-1) < 0.7))
    return e


def cost(t, tris, part, cam):
    """How badly this model from this camera explains the picture: 0 is perfect. One half is the outline, the other whether each
    coloured part lies where the picture changes colour, allowing for light falling across it, and whether the model's edges lie on edges in the picture."""
    v = views(tris, part, cam, t.w, t.h); both = v["mask"] & t.mask; union = int((v["mask"] | t.mask).sum()); n = int(both.sum())
    if n < 12:
        p, _z = cam.project(tris.reshape(-1, 3), t.w, t.h)
        return 2.0 + min(3.0, float(np.abs(p.mean(0) - [t.w / 2, t.h / 2]).sum()) / max(t.w, t.h))
    x = t.flat[both]; pt = v["part"][both]; A = np.concatenate([np.ones((n, 1)), v["normal"][both]], 1); left = 0.0
    for k in np.unique(pt):
        i = pt == k; a, y = A[i], x[i]
        if len(y) < 8:
            left += float(((y - y.mean(0)) ** 2).sum()); continue
        sol = np.linalg.solve(a.T @ a + np.eye(4) * 0.5, a.T @ y); left += float(((y - a @ sol) ** 2).sum())
    e = _creases(v) & t.mask; lost = float(1 - t.lines[e].mean()) if e.sum() > 10 else 1.0      # the model's own lines should lie on lines in the picture
    return 1.5 * (1 - n / max(union, 1)) + 0.2 * lost + 0.7 * min(1.5, left / t.total * t.n / max(n, 1))


def simplex(f, x0, step, evals=200, tol=1e-4, stop=lambda: False):
    """Nelder-Mead: walks downhill without needing slopes. Returns (best x, best value)."""
    x0 = np.asarray(x0, float); pts = [x0] + [x0 + np.eye(len(x0))[i] * step[i] for i in range(len(x0))]; val = [f(p) for p in pts]; n = len(pts)
    while n < evals and not stop():
        o = np.argsort(val); pts = [pts[i] for i in o]; val = [val[i] for i in o]
        if val[-1] - val[0] < tol:
            break
        mid = np.mean(pts[:-1], 0); r = mid + (mid - pts[-1]); fr = f(r); n += 1
        if fr < val[0]:
            e = mid + 2 * (mid - pts[-1]); fe = f(e); n += 1; pts[-1], val[-1] = (e, fe) if fe < fr else (r, fr)
        elif fr < val[-2]:
            pts[-1], val[-1] = r, fr
        else:
            c = mid + 0.5 * ((r if fr < val[-1] else pts[-1]) - mid); fc = f(c); n += 1
            if fc < min(fr, val[-1]):
                pts[-1], val[-1] = c, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (p - pts[0]) for p in pts[1:]]; val = [val[0]] + [f(p) for p in pts[1:]]; n += len(pts) - 1
    i = int(np.argmin(val)); return pts[i], val[i]


_STEP = np.array([9.0, 8.0, 4.0, 0.06, 0.07, 0.025, 0.025])


def _vec(c):
    return np.array([c.az, c.el, c.roll, math.log(c.scale), c.persp, c.cx, c.cy])


def _cam(c, v):
    bad = max(0, v[1] - 89) + max(0, -25 - v[1]) + 30 * (max(0, v[4] - 0.6) + max(0, 0.02 - v[4])) + max(0, abs(v[2]) - 35)
    return c.but(az=v[0], el=min(89, max(-25, v[1])), roll=v[2], scale=math.exp(v[3]), persp=min(0.6, max(0.02, v[4])), cx=v[5], cy=v[6]), 0.02 * bad


def _lean(c, guess):
    """A small pull towards the angle whoever looked at the picture gave, and towards a level horizon. An outline alone often fits from
    several sides (a saucer looks the same all the way round), and then the guess decides. Capped, so a clear fit still beats a wrong guess."""
    if not guess:
        return 0.0
    turn = (c.az - guess["az"] + 180) % 360 - 180
    return min(0.10, 6e-5 * turn * turn) + min(0.06, 5e-5 * (c.el - guess["el"]) ** 2) + min(0.2, 6e-4 * (c.roll - guess["roll"]) ** 2)


def polish(t, tris, part, cam, evals=220, size=1.0, stop=lambda: False, guess=None):
    def f(v):
        c, bad = _cam(cam, v); return cost(t, tris, part, c) + bad + _lean(c, guess)
    v, val = simplex(f, _vec(cam), _STEP * size, evals, stop=stop); return _cam(cam, v)[0], val


def find_camera(rgb, mask, tris, part, guess=None, sure=False, stop=lambda: False):
    """The camera the picture was taken with, starting from a guess {"az", "el", "roll", "persp"}. sure=False also looks from
    all the way round. Returns (camera, cost)."""
    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0); centre = (lo + hi) / 2; radius = float(np.linalg.norm(hi - lo)) / 2 or 1.0
    g = {"az": 30.0, "el": 25.0, "roll": 0.0, "persp": 0.2, **{k: float(v) for k, v in (guess or {}).items() if k in ("az", "el", "roll", "persp") and v is not None}}
    tris, part = thin(tris, part); corners = tris.reshape(-1, 3); corners = corners[:: max(1, len(corners) // 3000)]
    lean = g if guess else None; coarse, fine, last = Target(rgb, mask, 72), Target(rgb, mask, 120), Target(rgb, mask, 190); tries = []
    turns = [0, -14, 14, -28, 28] if sure else [0, -15, 15, -30, 30, -45, 45, -60, 60, 90, -90, 120, -120, 150, -150, 180]
    for da in turns:
        for de in (0, -14, 14):
            if stop():
                break
            c = Camera(g["az"] + da, min(88, max(-10, g["el"] + de)), g["roll"], 0.5 / radius, g["persp"], 0, 0, centre, radius).framed(corners, coarse.box)
            tries.append((cost(coarse, tris, part, c) + _lean(c, lean), len(tries), c))
    tries.sort(key=lambda x: x[:2]); done = []
    for _v, _i, c in tries[:4]:
        c, v = polish(coarse, tris, part, c, 130, stop=stop, guess=lean); done.append((v, len(done), c))
    done.sort(key=lambda x: x[:2]); again = []
    for _v, _i, c in done[:2]:
        c, v = polish(fine, tris, part, c, 170, 0.5, stop, lean); again.append((v, len(again), c))
    c = min(again, key=lambda x: x[:2])[2] if again else tries[0][2]
    return polish(last, tris, part, c, 200, 0.25, stop, lean)


def fit_sliders(rgb, mask, build, sliders, tris, part, cam, guess=None, max_builds=240, seconds=75.0, stop=lambda: False, note=print):
    """Move the model's own sliders so it fits the picture better, keeping only what helps. build([values, ...]) -> [(tris, part) or None,
    ...], as many at once as it likes. Returns (values that changed, tris, part, camera, cost, how many builds)."""
    import time
    t = Target(rgb, mask, 150); end = time.monotonic() + seconds; vals = {s["name"]: float(s["value"]) for s in sliders}; first = dict(vals); builds = 0
    tris, part = thin(tris, part); use = [s for s in sliders if s["max"] > s["min"]][:24]; span = {s["name"]: s["max"] - s["min"] for s in use}
    away = lambda v: 0.5 * sum(((v[k] - first[k]) / r) ** 2 for k, r in span.items())      # sizes a picture cannot settle stay as they were
    score = lambda got, v: cost(t, got[0], got[1], cam) + _lean(cam, guess) + away(v)
    best = score((tris, part), vals); ok = lambda: builds < max_builds and time.monotonic() < end and not stop()

    def tried(trials):
        nonlocal builds
        builds += len(trials); out = []
        for v, got in zip(trials, build(trials)):
            if got is not None:
                got = thin(*got); out.append((score(got, v), len(out), v, got))
        return out
    for sweep, big in enumerate((0.16, 0.10, 0.06, 0.03)):
        for i in range(0, len(use), 2):
            if not ok():
                break
            trials = []
            for s in use[i:i + 2]:
                now = vals[s["name"]]; seen = {now}
                for sign in (1, -1):
                    new = min(s["max"], max(s["min"], now + sign * max(abs(now) * big, span[s["name"]] * big * 0.25, s["step"] or 0)))
                    if s["step"]:
                        new = min(s["max"], s["min"] + round((new - s["min"]) / s["step"]) * s["step"])
                    if new not in seen:
                        seen.add(new); trials.append(dict(vals, **{s["name"]: new}))
            all_ = tried(trials); got = [g for g in all_ if g[0] < best - 0.0006]
            if not got and all_ and big > 0.05:               # a size and the camera can hide each other's error: the nearest miss is given a small camera move
                g = min(all_, key=lambda g: g[:2])
                if g[0] < best + 0.05:
                    cam2, c = polish(t, g[3][0], g[3][1], cam, 45, 0.15, stop, guess)
                    if c + away(g[2]) < best - 0.001:
                        cam, best, vals, (tris, part) = cam2, c + away(g[2]), g[2], g[3]
            if got:
                pick = min(got, key=lambda g: g[:2]); both = dict(vals)
                for g in sorted(got, key=lambda g: -g[0]):    # each slider's better way, together, where that is better still
                    both.update({k: v for k, v in g[2].items() if v != vals[k]})
                if both != pick[2] and ok():
                    pick = min([pick] + tried([both]), key=lambda g: g[0])
                step = {k: v - vals[k] for k, v in pick[2].items() if v != vals[k]}; best, vals, (tris, part) = pick[0], pick[2], pick[3]
                for _ in range(4):                            # it helped: further the same way, while that goes on helping
                    more = dict(vals, **{k: min(k_["max"], max(k_["min"], vals[k] + step[k])) for k_ in use if (k := k_["name"]) in step})
                    nxt = tried([more]) if more != vals and ok() else []
                    if not nxt or nxt[0][0] >= best - 0.0006:
                        break
                    best, vals, (tris, part) = nxt[0][0], nxt[0][2], nxt[0][3]
        cam2, c = polish(t, tris, part, cam, 170, 0.3, stop, guess)
        if c + away(vals) < best:
            cam, best = cam2, c + away(vals)
        note(f"   (sizes, pass {sweep + 1}: misfit {best:.3f} after {builds} builds)")
        if not ok():
            break
    return {k: round(v, 4) for k, v in vals.items() if abs(v - first[k]) > 1e-9}, tris, part, cam, cost(t, tris, part, cam), builds


# ------------------------------------------------------------------ light and colours
def _nonneg(A, y, rounds=300):
    """Least squares with nothing below zero."""
    G = A.T @ A + np.eye(A.shape[1]) * 1e-3 * np.trace(A.T @ A) / A.shape[1]; b = A.T @ y; x = np.zeros(len(b))
    for _ in range(rounds):
        for i in range(len(x)):
            x[i] = max(0.0, x[i] + (b[i] - G[i] @ x) / G[i, i])
    return x


def fit_light(rgb, mask, tris, part, cam, colours, side=170):
    """Where the light comes from and each part's own colour, from how bright the picture is on faces turned each way.
    colours: a first guess for each part (sRGB 0..1), as named by whoever looked at the picture. Returns
    {"suns": [{"dir", "strength", "color"}], "ambient": rgb, "colours": [linear rgb]}. One picture cannot tell a dark thing in
    strong light from a pale thing in weak light, so the guesses settle that."""
    t = Target(rgb, mask, side); v = views(tris, part, cam, t.w, t.h, smooth_normals(tris)); ok = v["mask"] & ~_grow(~t.mask, 1); ok &= ~_grow(~v["mask"], 1)
    guess = to_linear(np.array(colours)); lin = to_linear(t.rgb)
    if ok.sum() < 40:
        return {"suns": [{"dir": [-0.4, -0.5, 0.75], "strength": 0.6, "color": [1, 1, 1]}], "ambient": [0.45] * 3, "colours": guess.tolist()}
    N, P, L = v["normal"][ok], v["part"][ok], lin[ok]; r, u, f = cam.axes()
    dirs = [np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)]) for e in np.radians([12, 38, 64]) for a in np.arange(0, 2 * math.pi, math.pi / 5)] + [np.array([0, 0, 1.0])]
    D = np.array(dirs); lum = np.array([0.2126, 0.7152, 0.0722]); S = np.concatenate([np.ones((len(N), 1)), (N[:, 2:3] + 1) / 2, np.maximum(0, N @ D.T)], 1)
    alb = np.maximum(guess @ lum, 0.02); y = L @ lum; share = np.bincount(P, minlength=len(alb)); w = np.ones(len(y))
    for _ in range(6):
        g = alb[P]; x = _nonneg(S * (g * w)[:, None], y * w); shade = np.maximum(S @ x, 1e-4); res = np.abs(y - g * shade); w = 1 / (1 + (res / (np.median(res) + 1e-3) / 3) ** 2)      # glints and shadows count for less
        for k in np.nonzero(share > 12)[0]:
            i = P == k; alb[k] = np.clip(np.median(y[i] / shade[i]), 0.01, 0.95)
        alb *= np.exp(np.sum(share * (np.log(np.maximum(guess @ lum, 0.02)) - np.log(alb))) / max(share.sum(), 1))
    ambient, sky, sun = float(x[0]), float(x[1]), x[2:]; suns = []
    ambient += sky / 2; left = sun.copy()
    for _ in range(3):                                        # neighbouring directions become one light, three lights at most
        i = int(np.argmax(left))
        if left[i] < 0.06 * max(sun.max(), 1e-6) or left[i] <= 1e-4:
            break
        near = (D @ D[i] > 0.72) & (left > 0); d = (D[near] * left[near][:, None]).sum(0); k = np.linalg.norm(d); suns.append({"dir": (d / max(k, 1e-9)).tolist(), "strength": float(k)}); left[near] = 0
    shade = np.maximum(S @ x, 1e-4); col = guess.copy(); tint = []
    for k in np.nonzero(share > 12)[0]:
        i = P == k; col[k] = np.median(L[i] / shade[i][:, None], axis=0); tint.append((col[k] / np.maximum(guess[k], 0.02), share[k] * (0.02 + (1 - np.ptp(guess[k]) / max(guess[k].max(), 0.02)) ** 3)))      # a white or grey part shows the lamp's colour; a red one hides it
    tint = np.exp(np.average(np.log(np.clip([a for a, _ in tint], 0.05, 20)), axis=0, weights=[b for _, b in tint])) if tint else np.ones(3)
    tint = np.clip(tint / max(tint @ lum, 1e-6), 0.45, 1.8)      # what every part leans towards is the lamp's colour, not theirs
    for k in np.nonzero(share > 12)[0]:
        col[k] = np.clip(col[k] / tint, 0.004, 0.95)
    for s in suns:
        s["color"] = tint.tolist()
    return {"suns": suns, "ambient": (max(ambient, 0.03) * tint).tolist(), "colours": col.tolist()}


PROBE = [[math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)] for e, n in ((0.42, 6), (0.88, 6), (1.45, 1)) for a in [2 * math.pi * k / n + (0.5 if e > 0.8 else 0) for k in range(n)]] + [None]      # None: from everywhere


def mix_lights(rgb, mask, stack, view, parts, ground=False, tint=(1, 1, 1), most=4):
    """Which of the lights in PROBE, how strong, add up to the light in the picture, from a small render under each. Shadows count, so a
    shadow in the picture finds its light. Returns {"suns", "ambient"}, or None when there is too little to go on."""
    n, h, w = stack.shape[:3]; pic = to_linear(np.asarray(Image.fromarray((np.asarray(rgb) * 255).round().astype("uint8")).resize((w, h), Image.LANCZOS)) / 255)
    m = resize_mask(mask, w, h); P = np.where(view["mask"] & ~_grow(~m, 1), view["part"], -1); near = _grow(m, max(4, round(max(w, h) * 0.16)))
    if ground:
        P = np.where(near & ~_grow(m | view["mask"], 2), parts, P)      # the table close round the object, where its shadow falls
    ok = P >= 0
    if ok.sum() < 200:
        return None
    soft = lambda a: _blur(a, 1); Y = soft(pic)[ok]; A = np.stack([soft(s.astype("float64"))[ok] * tint for s in stack], 2); p = P[ok]      # pixels, colours, lights
    size = np.bincount(p, minlength=parts + 1); gain = np.ones((parts + 1, 3)); weight = 1 / (Y + 0.05) * np.where(p == parts, 0.5, 1.0)[:, None]; rob = np.ones(len(Y)); x = np.zeros(n); keep = np.ones(n, bool)
    for turn in range(12):                                    # all three colours count, so a white glare on a red plate is not taken for a well-lit red plate
        B = A * gain[p][:, :, None]; W = weight * rob[:, None]; x[:] = 0; x[keep] = _nonneg((B * W[:, :, None]).reshape(-1, n)[:, keep], (Y * W).reshape(-1), 120); got = np.maximum(B @ x, 1e-5)
        res = (np.abs(Y - got) * weight).mean(1); rob = 1 / (1 + (res / (np.median(res) * 3 + 1e-6)) ** 2) ** 0.5
        for k in np.nonzero(size > 40)[0]:
            i = p == k; gain[k] *= np.clip(np.median(Y[i], 0) / np.maximum(np.median(got[i], 0), 1e-5), 0.5, 2)
        gain /= np.exp(np.average(np.log(gain).mean(1), weights=size + 1e-6))
        if turn == 6:                                         # the few that matter
            power = x * A.mean((0, 1)); power[-1] = 0; keep = power >= max(np.sort(power)[-most], 0.03 * power.max(), 1e-9); keep[-1] = True
    if not np.isfinite(x).all() or x.max() <= 0:
        return None
    suns = sorted(({"dir": PROBE[i], "strength": float(x[i]), "color": [float(v) for v in tint], "soft": 0.3} for i in range(n - 1) if x[i] > 1e-4), key=lambda s_: -s_["strength"])
    return {"suns": suns, "ambient": [float(max(x[-1], 0.01) * v) for v in tint], "gains": [g.tolist() if size[k] > 40 else None for k, g in enumerate(gain)]}


def glare(view, cam, d, tight=0.16):
    """How much of what shows would mirror a light from direction d straight into the camera (0 to 1): a flat plate can turn white all over."""
    m = view["mask"]
    if not m.any():
        return 0.0
    half = np.asarray(d) - cam.axes()[2]; half = half / max(np.linalg.norm(half), 1e-9)
    return float((view["normal"][m] @ half > math.cos(tight)).mean())


# ------------------------------------------------------------------ how close is it
def _edge(m):
    return m & ~(~_grow(~m, 1))


def compare(a_rgb, a_mask, b_rgb, b_mask, colour=True, side=420):
    """Two pictures of the same thing from the same place. {"shape": % of the outlines that overlap, "edge": how far apart the
    outlines are (% of the object's size), "colour": average colour difference (about 2 is just visible), "detail": how alike the light
    and dark pattern is (%), "match": one number out of 100}."""
    im = lambda a: shrunk(Image.fromarray((np.asarray(a) * 255).round().astype("uint8")), side)
    A, B = im(a_rgb), im(b_rgb)
    if A.shape != B.shape:
        B = np.asarray(Image.fromarray((B * 255).astype("uint8")).resize((A.shape[1], A.shape[0]), Image.LANCZOS)) / 255
    h, w = A.shape[:2]; ma, mb = resize_mask(a_mask, w, h), resize_mask(b_mask, w, h); both = ma & mb; union = (ma | mb).sum(); out = {}
    if not both.any():
        return {"shape": 0.0, "edge": 100.0, "colour": None, "detail": None, "match": 0.0}
    out["shape"] = round(float(100.0 * both.sum() / union), 1)
    pts = [np.argwhere(_edge(np.pad(m, 1))).astype("float32") for m in (ma, mb)]; pts = [p[:: max(1, len(p) // 900)] for p in pts]; size = math.sqrt(max(ma.sum(), 1))
    d = np.sqrt(((pts[0][:, None] - pts[1][None]) ** 2).sum(2)); out["edge"] = round(float((d.min(1).mean() + d.min(0).mean()) / 2 / size * 100), 2)
    if not colour:
        out.update(colour=None, detail=None, match=round(float(max(0.0, out["shape"] - out["edge"])), 1)); return out
    x, y = _blur(lab(A), 2), _blur(lab(B), 2); out["colour"] = round(float(np.linalg.norm(x - y, axis=-1)[both].mean()), 1)
    a, b = x[..., 0], y[..., 0]; g = lambda z: _blur(z, 6); k = _blur(both.astype(float), 6) + 1e-6; ma_, mb_ = g(a * both) / k, g(b * both) / k
    va, vb, cab = g(a * a * both) / k - ma_ ** 2, g(b * b * both) / k - mb_ ** 2, g(a * b * both) / k - ma_ * mb_
    out["detail"] = round(100 * float(np.clip((2 * cab + 9) / (np.maximum(va, 0) + np.maximum(vb, 0) + 9), 0, 1)[both].mean()), 1)
    out["match"] = round(0.45 * out["shape"] + 35 * max(0.0, 1 - out["colour"] / 40) + 0.20 * out["detail"], 1)
    return out


def part_ratios(pic_rgb, pic_mask, ren_rgb, view, parts):
    """For each part, how much brighter (each of red, green, blue) the picture is than the render, as medians in real light. None where
    too little of the part shows."""
    h, w = view["part"].shape; to = lambda a: to_linear(np.asarray(Image.fromarray((np.asarray(a) * 255).round().astype("uint8")).resize((w, h), Image.LANCZOS)) / 255)
    A, B = to(pic_rgb), to(ren_rgb); ok = ~_grow(~(resize_mask(pic_mask, w, h) & view["mask"]), 1); out = []
    for k in range(parts):
        i = ok & (view["part"] == k)
        out.append(None if i.sum() < 25 else ((np.median(A[i], 0) + 0.004) / (np.median(B[i], 0) + 0.004)).tolist())
    return out


# ------------------------------------------------------------------ textures out of the picture itself
def flat_patch(rgb, ok, least=40):
    """The biggest square of a picture lying wholly inside `ok`, evened out in brightness and mirrored so that it tiles.
    Returns (array, side of the square in pixels) or (None, 0)."""
    ok = np.asarray(ok).astype(np.int64); h, w = ok.shape; best = np.zeros((h + 1, w + 1), dtype=np.int64)
    for y in range(h):                                        # the classic largest-square table, a row at a time
        row = best[y + 1]; up = best[y]
        for x in np.nonzero(ok[y])[0]:
            row[x + 1] = 1 + min(row[x], up[x + 1], up[x])
    n = int(best.max())
    if n < least:
        return None, 0
    y, x = np.unravel_index(best.argmax(), best.shape); sq = to_linear(rgb[y - n:y, x - n:x]); small = Image.fromarray((to_srgb(sq) * 255).astype("uint8")).resize((4, 4), Image.BOX).resize((n, n), Image.BICUBIC)
    low = np.maximum(to_linear(np.asarray(small) / 255), 0.004); sq = sq / low * low.mean((0, 1)); sq = np.concatenate([sq, sq[:, ::-1]], 1)
    return to_srgb(np.concatenate([sq, sq[::-1]], 0)), n


def ground_view(rgb, mask, cam, z, reach, px=520):
    """The table or floor under the object, seen straight down, worked out from the camera. Returns (array, which pixels the picture really
    shows, millimetres a pixel)."""
    h, w = rgb.shape[:2]; mm = 2 * reach / px; g = (np.arange(px) + 0.5) * mm - reach; X, Y = np.meshgrid(g, -g)
    pts = np.stack([X + cam.centre[0], Y + cam.centre[1], np.full_like(X, z)], -1).reshape(-1, 3); p, depth = cam.project(pts, w, h)
    xi, yi = np.floor(p[:, 0]).astype(int), np.floor(p[:, 1]).astype(int); ok = (depth > 0) & (xi >= 0) & (yi >= 0) & (xi < w) & (yi < h); out = np.zeros((px * px, 3))
    out[ok] = rgb[yi[ok], xi[ok]]; hide = _grow(resize_mask(mask, w, h), max(2, round(max(w, h) * 0.02))); ok[ok] = ~hide[yi[ok], xi[ok]]
    return out.reshape(px, px, 3), ok.reshape(px, px), mm


def draw_model(tris, part, colours, cam, w, h, back=(0.93, 0.94, 0.96)):
    """The BREPcode model from the fitted camera, plainly lit in its own colours: (sRGB array, mask)."""
    v = views(tris, part, cam, w * 2, h * 2, smooth_normals(tris)); r, u, f = cam.axes(); key = -0.45 * r + 0.65 * u - 0.62 * f; key /= np.linalg.norm(key)
    n = v["normal"]; s = 0.34 + 0.62 * np.maximum(0, n @ key) + 0.16 * np.maximum(0, n @ -f); col = to_linear(np.array(colours))[np.maximum(v["part"], 0)] * s[..., None]
    img = np.where(v["mask"][..., None], col, to_linear(np.array(back))); img = img.reshape(h, 2, w, 2, 3).mean((1, 3))
    return to_srgb(img), v["mask"].reshape(h, 2, w, 2).mean((1, 3)) > 0.5
