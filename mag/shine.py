"""The Shine materials, drawn without a graphics card: a small software renderer for the model turning in the bubble.

Numbers in, picture out (numpy only, no Qt), so it looks the same on Windows and on a Mac and can be tested anywhere.
Every pixel gets its own light: real depth, smooth curves, a studio to reflect, thin film, hologram foil in several
patterns, glitter flake at two depths that fires as the model turns, silk, metal, clear plastic and glow.

A material is a plain dict. Everything is optional; amounts run 0 to 1:
  color [r, g, b] 0-255     metal, rough, coat (a glossy layer on top)     clear (see through)     glow
  irid (thin film)          holo and pattern: foil, hex, shards, star, guilloche, flake             silk
  grad [[r, g, b], ...] bottom to top      flake {"d" per mm, "s" coverage, "k" strength, "color", "rainbow"}
  tex: brushed, wood, stone, weave
"""
import math
import os
from concurrent.futures import ThreadPoolExecutor
import numpy as np

F = np.float32
_POOL = ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1)), thread_name_prefix="shine")
PATTERNS = ("foil", "hex", "shards", "star", "guilloche", "flake")
# What the older one-word finishes mean, for a message that carries only a colour and a finish
FINISH = {"matte": {"rough": 0.6}, "gloss": {"rough": 0.18, "coat": 0.8}, "metal": {"metal": 1.0, "rough": 0.28},
          "clear": {"clear": 0.7, "rough": 0.12, "coat": 0.8}, "glow": {"glow": 0.8, "rough": 0.6}, "silk": {"silk": 1.0, "rough": 0.3},
          "irid": {"irid": 0.8, "rough": 0.2, "coat": 0.6}, "holo": {"holo": 0.8, "pattern": "foil", "rough": 0.2, "metal": 0.5},
          "gradient": {"rough": 0.35, "coat": 0.3}, "glitter": {"rough": 0.35, "coat": 0.4, "flake": {"d": 3.4, "s": 0.17, "k": 2.0}},
          "rainbow": {"rough": 0.3, "coat": 0.5, "flake": {"d": 3.4, "s": 0.19, "k": 2.4, "rainbow": True}}}


def material(spec):
    """The material in a "model" message: its own "mat" when it has one, else its colour and one-word finish."""
    mat = spec.get("mat") if isinstance(spec.get("mat"), dict) else None
    m = {"rough": 0.45, **(mat if mat else FINISH.get(str(spec.get("finish", "matte")), {}))}
    m.setdefault("color", spec.get("colour") or [125, 211, 252])
    if spec.get("finish") == "gradient" and not m.get("grad"):
        c = m["color"]; m["grad"] = [c, [255 - int(v * 0.6) for v in c]]
    return m


# ------------------------------------------------------------------ the mesh
def load(path):
    """A bubble mesh: .npz (corners, normals, millimetres) or the older .npy of bare triangles. {"v", "n", "mm"}."""
    got = np.load(path, allow_pickle=False)
    if isinstance(got, np.ndarray):
        v, n, mm, solid = got.astype(F), None, 50.0, False
    else:
        v, n, mm, solid = got["v"].astype(F), got["n"].astype(F), float(got["mm"]), bool(got["solid"])
    if n is None or n.shape != v.shape:
        n = np.repeat(face_normals(v)[:, None], 3, 1)
    return {"v": v, "n": n, "mm": mm, "solid": solid}


def face_normals(v):
    c = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); ln = np.linalg.norm(c, axis=1, keepdims=True); ln[ln == 0] = 1
    return (c / ln).astype(F)


# ------------------------------------------------------------------ the studio: what shiny things reflect
_ENV = None


def _studio():
    """A dark room with a big soft light overhead, a window at the left and a strip at the right, at five blurs from
    mirror to matte. Looked up by direction, so a reflection costs one index per pixel."""
    global _ENV
    if _ENV is not None:
        return _ENV
    h, w = 72, 144; el = (np.arange(h) + 0.5) / h * math.pi - math.pi / 2; az = (np.arange(w) + 0.5) / w * 2 * math.pi - math.pi
    E, A = np.meshgrid(el, az, indexing="ij")
    soft = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
    img = np.zeros((h, w, 3))
    img += (0.10 + 0.30 * soft(E, -0.4, 1.3))[..., None] * np.array([0.82, 0.92, 1.12])          # the room, bluer up high
    img += (0.10 * soft(-E, 0.1, 1.2))[..., None] * np.array([1.1, 0.95, 0.8])                   # a warm floor
    img += (1.5 * soft(-np.abs(np.abs(A) - 0.5), -0.62, -0.40) * soft(-np.abs(E - 0.92), -0.20, -0.10))[..., None]       # two soft lights overhead, clear of straight up
    img += (2.6 * soft(-np.abs(A + 1.0), -0.42, -0.30) * soft(-np.abs(E - 0.28), -0.42, -0.32))[..., None] * np.array([1.0, 0.98, 0.94])   # the window, front left
    img += (1.7 * soft(-np.abs(A - 1.35), -0.16, -0.08) * soft(-np.abs(E - 0.1), -0.8, -0.6))[..., None] * np.array([0.8, 0.93, 1.15])    # the strip, right
    out = [img]; cos = np.maximum(np.cos(E), 0.05)[..., None]
    for sig in (2.5, 5, 10, 22):
        k = np.exp(-0.5 * (np.arange(-32, 33) / sig) ** 2); k /= k.sum(); b = img * cos; wgt = np.repeat(cos, 3, 2)
        roll = lambda a: sum(kk * np.roll(a, s, 1) for s, kk in zip(range(-32, 33), k))
        pad = lambda a: np.concatenate([np.roll(a[:32][::-1], w // 2, 1), a, np.roll(a[-32:][::-1], w // 2, 1)])      # over the poles
        down = lambda a: np.stack([np.tensordot(k, pad(a)[y:y + 65], (0, 0)) for y in range(h)])
        out.append(down(roll(b)) / down(roll(wgt)))
    _ENV = np.stack(out).astype(F).reshape(5, h * w, 3)
    return _ENV


def _reflect_env(rx, ry, rz, rough):
    """The studio seen along (rx, ry, rz): y up, z toward the viewer."""
    env = _studio(); h, w = 72, 144
    el = np.arcsin(np.clip(ry, -1, 1)); az = np.arctan2(rx, rz)
    i = np.minimum(((el / math.pi + 0.5) * h).astype(np.int32), h - 1) * w + np.minimum(((az / (2 * math.pi) + 0.5) * w).astype(np.int32), w - 1)
    lv = min(3.999, max(0.0, rough) * 4.0); a = int(lv); f = F(lv - a)
    return env[a][i] * (1 - f) + env[a + 1][i] * f


# ------------------------------------------------------------------ triangles to pixels
def _raster(xy, z, size, back=False, solid=False):
    """Which triangle shows at each pixel. xy (n, 3, 2) in pixels, z (n, 3) nearer is larger. Each triangle is walked row
    by row, so a long thin one costs its own area and no more. Returns (pixel index, triangle, weights b0, b1, b2)."""
    x, y = xy[..., 0], xy[..., 1]
    y0 = np.maximum(np.ceil(y.min(1) - 0.5), 0).astype(np.int64); y1 = np.minimum(np.floor(y.max(1) - 0.5), size - 1).astype(np.int64)
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    rows = np.where(area < -1e-6 if solid else np.abs(area) > 1e-6, np.maximum(y1 - y0 + 1, 0), 0); total = int(rows.sum())
    none = (np.zeros(0, np.int64),) * 2 + (np.zeros(0, F),) * 3
    if not total: return none
    t = np.repeat(np.arange(len(rows)), rows); start = np.cumsum(rows) - rows
    yy = y0[t] + np.arange(total) - start[t]; yc = yy + 0.5
    lo = np.full(total, -1e9); hi = np.full(total, 1e9); ok = np.ones(total, bool); sg = np.sign(area); lin = []
    for i in range(3):                                              # each edge cuts the row on one side
        j, k = (i + 1) % 3, (i + 2) % 3
        a = -(y[:, k] - y[:, j]) * sg; b = (x[:, k] - x[:, j]) * sg; c = -(a * x[:, j] + b * y[:, j])
        at, rest = a[t], b[t] * yc + c[t]; lin.append((at, rest))
        with np.errstate(divide="ignore", invalid="ignore"): cut = -rest / at
        lo = np.where(at > 1e-9, np.maximum(lo, cut), lo); hi = np.where(at < -1e-9, np.minimum(hi, cut), hi)
        ok &= (np.abs(at) > 1e-9) | (rest >= 0)
    xa = np.maximum(np.ceil(lo - 0.5), 0); xb = np.minimum(np.floor(hi - 0.5), size - 1)
    n = np.where(ok, np.maximum(xb - xa + 1, 0), 0).astype(np.int64); total = int(n.sum())
    if not total: return none
    r = np.repeat(np.arange(len(n)), n); first = np.cumsum(n) - n
    px = xa[r].astype(np.int64) + np.arange(total) - first[r]; xc = px + 0.5; tri = t[r]; inv = 1.0 / np.abs(area[tri])
    b0 = (lin[0][0][r] * xc + lin[0][1][r]) * inv; b1 = (lin[1][0][r] * xc + lin[1][1][r]) * inv; b2 = 1.0 - b0 - b1
    depth = (b0 * z[tri, 0] + b1 * z[tri, 1] + b2 * z[tri, 2]).astype(F)
    if back: depth = -depth
    pix = yy[r] * size + px; buf = np.full(size * size, -1e9, F); np.maximum.at(buf, pix, depth)
    win = np.flatnonzero(depth == buf[pix]); one = np.full(size * size, -1, np.int64); one[pix[win]] = win; pw = np.flatnonzero(one >= 0); win = one[pw]
    return pw, tri[win], b0[win].astype(F), b1[win].astype(F), b2[win].astype(F)


# ------------------------------------------------------------------ little helpers for the surface
def _hash(ix, iy, iz, s=0):
    """A steady random number 0-1 for a whole-number cell."""
    U = np.uint32; u = lambda a, k: a.astype(U) * U(k)             # wraps round, which is the point
    h = u(ix, 73856093); h ^= u(iy, 19349663); h ^= u(iz, 83492791); h ^= U((s * 2654435761 + 97) & 0xFFFFFFFF)
    h ^= h >> U(15); h *= U(2246822519); h ^= h >> U(13); h *= U(3266489917); h ^= h >> U(16)
    return (h >> U(8)).astype(F) * F(1 / 0xFFFFFF)


def _spectrum(t, hard=0.0):
    """Every colour once round as t goes 0 to 1."""
    c = 0.5 + 0.5 * np.cos(6.28318 * (t[:, None] + np.array([0.0, 0.33, 0.67], F)))
    return np.clip((c - hard) / (1 - hard), 0, 1) if hard else c


def _plane(p, n):
    """Flat coordinates (mm) on whichever side of the box a point's surface faces, with the two directions they run in."""
    k = np.argmax(np.abs(n), 1); i = np.arange(len(p)); a, b = np.array([1, 0, 0])[k], np.array([2, 2, 1])[k]
    return p[i, a], p[i, b], a, b, k


def _cells(u, v, pattern):
    """Which piece of foil a point is on: (cell x, cell y, how near its edge 0-1)."""
    if pattern == "hex":
        s = 4.2; x, y = u / s, v / s; r3 = math.sqrt(3.0)
        ax, ay = x - np.floor(x + 0.5), y / r3 - np.floor(y / r3 + 0.5); bx, by = x - np.floor(x) - 0.5, y / r3 - np.floor(y / r3) - 0.5
        near = ax * ax + 3 * ay * ay < bx * bx + 3 * by * by
        ix = np.where(near, 2 * np.floor(x + 0.5), 2 * np.floor(x) + 1).astype(np.int64); iy = np.where(near, 2 * np.floor(y / r3 + 0.5), 2 * np.floor(y / r3) + 1).astype(np.int64)
        gx, gy = np.abs(np.where(near, ax, bx)), np.abs(np.where(near, ay, by)) * r3
        return ix, iy, np.maximum(gx, gx * 0.5 + gy * (r3 / 2)) * 2
    s = 5.5; x, y = u / s, v / s; cx, cy = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)      # shards: the nearest of scattered points
    d1 = np.full(len(u), 9.0, F); d2 = d1.copy(); bx, by = cx.copy(), cy.copy()
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            qx, qy = cx + ox, cy + oy; d = np.hypot(qx + _hash(qx, qy, qx * 0, 5) - x, (qy + _hash(qx, qy, qx * 0, 6) - y) * 0.7).astype(F)
            first = d < d1; d2 = np.where(first, d1, np.minimum(d2, d)); bx = np.where(first, qx, bx); by = np.where(first, qy, by); d1 = np.where(first, d, d1)
    return bx, by, 1 - np.clip((d2 - d1) * 3.0, 0, 1)


def _hologram(mat, p, on, nv, hx, hy, R):
    """Hologram foil: fine lines that split light into colours. Each piece has its lines running its own way, so the
    colours jump from piece to piece and all run as the model turns. Returns (rgb, how bright)."""
    pat = mat.get("pattern", "foil"); u, v, a, b, k = _plane(p, on)
    if pat in ("hex", "shards", "flake"):
        if pat == "flake": u, v = u * 3.2, v * 3.2
        cx, cy, edge = _cells(u, v, "hex" if pat == "hex" else "shards"); r = _hash(cx, cy, k, 11); ang = r * 6.28318; ph = _hash(cx, cy, k, 12); line = np.clip((edge - 0.93) * 14, 0, 1) * 0.5
        freq = 2.6
    elif pat == "star":                                            # rays from repeating centres
        s = 26.0; uu, vv = u - np.floor(u / s + 0.5) * s, v - np.floor(v / s + 0.5) * s; th = np.arctan2(vv, uu); rays = np.floor(th / (2 * math.pi) * 28)
        ang = rays * (2 * math.pi / 28) + 0.7; ph = np.hypot(uu, vv) * 0.05; line = np.zeros(len(u), F); freq = 2.8
    elif pat == "guilloche":                                       # the woven curves on banknotes
        w1 = np.sin(u * 0.55 + 2.2 * np.sin(v * 0.21)) + np.sin(v * 0.6 + 2.2 * np.sin(u * 0.19)); ang = w1 * 0.9; ph = w1 * 0.35
        line = np.clip(1 - np.abs(np.sin(w1 * 5.5)) * 3.2, 0, 1) * 0.45; freq = 2.0
    else:                                                          # plain rainbow foil: long smooth sweeps
        ang = 0.6 + 0.25 * np.sin(u * 0.07 + v * 0.04); ph = (u + v) * 0.006; line = np.zeros(len(u), F); freq = 2.2
    i = np.arange(len(p)); g = np.zeros((len(p), 3), F); g[i, a] = np.cos(ang); g[i, b] = np.sin(ang)
    gx, gy = g @ R[0].astype(F), g @ R[1].astype(F); s = gx * hx + gy * hy                       # along the lines, as the eye and the light see them
    hue = s * freq + ph; amt = 0.35 + 0.65 * (0.5 + 0.5 * np.cos(s * 7.0 + ph * 6.28)) ** 1.5
    return _spectrum(hue.astype(F), 0.18) * (1 - line[:, None]), amt.astype(F)


def _flakes(fl, p, view, light, body, seed, depth, freq):
    """One depth of glitter: scattered specks fixed inside the model, each one flashing at its own angles as it turns."""
    Q = p * F(freq * 1.35) + F(seed * 1.7); c = np.floor(Q).astype(np.int64); x, y, z = c[:, 0], c[:, 1], c[:, 2]
    i = np.flatnonzero(_hash(x, y, z, 1) < float(fl.get("s", 0.16)) * 1.9)
    if not len(i): return i, None
    x, y, z = x[i], y[i], z[i]; k = _hash(x, y, z, 2); size = 0.20 + 0.26 * k * k
    spot = np.stack([_hash(x, y, z, 3), _hash(x, y, z, 4), _hash(x, y, z, 5)], 1) * (1 - 2 * size[:, None]) + size[:, None]
    d = np.abs(Q[i] - c[i] - spot).sum(1) * 0.62; on = np.flatnonzero(d < size)
    if not len(on): return on, None
    i = i[on]; x, y, z, k = x[on], y[on], z[on], k[on]
    ax = np.stack([_hash(x, y, z, 6), _hash(x, y, z, 7), _hash(x, y, z, 8)], 1) - 0.5
    wave = 0.5 + 0.5 * np.sin((ax @ view) * 34.0 + _hash(x, y, z, 9) * 6.28318); fire = wave ** 10; bright = 0.6 + 2.6 * _hash(x, y, z, 10) ** 4
    if fl.get("rainbow"): tint = 0.1 + 0.9 * _spectrum((_hash(x, y, z, 2) + wave * 0.6).astype(F), 0.35)
    else: tint = np.broadcast_to(np.array(fl.get("color") or [255, 255, 255], F) / 255, (len(i), 3))
    lit = light[i][:, None]; flash = lit * (fire * bright * 7.0)[:, None] * (tint * 0.82 + 0.18); rest = tint * (0.4 + lit) * (0.12 + 0.2 * wave * wave)[:, None]
    through = 1.0 if depth < 0.1 else (0.62 + 0.38 * body[i]) * 0.72
    out = (rest + flash) * through * F(fl.get("k", 2.0)); return i, out * (2.2 / (2.2 + out.max(1, keepdims=True)))


# ------------------------------------------------------------------ the picture
def render(mesh, R, zoom=1.0, mat=None, size=420, fill=0.40):
    """The model as an RGBA picture (size, size, 4), premultiplied, 8 bits. R turns the model to the viewer (x right, y
    up, z out of the screen). fill: the unit ball's radius as a part of the picture at zoom 1."""
    mat = mat or {"color": [125, 211, 252]}; v, vn = mesh["v"], mesh["n"]; R = np.asarray(R, F); out = np.zeros((size * size, 4), F)
    if not len(v): return np.zeros((size, size, 4), np.uint8)
    cam = v @ R.T; persp = 5.2 / (5.2 - cam[..., 2]); S = size * fill * zoom
    xy = np.stack([size / 2 + cam[..., 0] * persp * S, size / 2 - cam[..., 1] * persp * S], -1).astype(np.float64)
    keep = np.isfinite(xy).all((1, 2)); clear = float(mat.get("clear", 0) or 0)
    if not keep.all(): v, vn, cam, xy = v[keep], vn[keep], cam[keep], xy[keep]
    layers = ([True, False] if clear >= 0.4 else [False])                                       # clear enough that its far walls show through
    for back in layers:
        pix, tri, b0, b1, b2 = _raster(xy, cam[..., 2], size, back=back, solid=bool(mesh.get("solid")) and not layers[0])
        if not len(pix): continue
        # In pieces small enough to stay in the processor's own memory, a few at a time (numpy lets go of Python while it works)
        mesh.setdefault("lo", float(v[..., 2].min())); mesh.setdefault("hi", float(v[..., 2].max())); step = 12000; rgb, alpha = np.empty((len(pix), 3), F), np.empty(len(pix), F)
        def piece(i): j = slice(i, i + step); rgb[j], alpha[j] = _shade(mesh, v, vn, tri[j], b0[j, None], b1[j, None], b2[j, None], R, mat, back, clear)
        starts = range(0, len(pix), step); list(_POOL.map(piece, starts)) if len(starts) > 1 else piece(0)
        under = out[pix]; out[pix, :3] = rgb * alpha[:, None] + under[:, :3] * (1 - alpha[:, None]); out[pix, 3] = alpha + under[:, 3] * (1 - alpha)
    img = out.reshape(size, size, 4); img = _soft_edge(img)
    if float(mat.get("glow", 0) or 0) > 0.02: img = _halo(img, float(mat["glow"]))
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


def _shade(mesh, v, vn, tri, b0, b1, b2, R, mat, back, clear):
    p = v[tri, 0] * b0 + v[tri, 1] * b1 + v[tri, 2] * b2; on = vn[tri, 0] * b0 + vn[tri, 1] * b1 + vn[tri, 2] * b2
    on /= np.maximum(np.linalg.norm(on, axis=1, keepdims=True), 1e-6); n = on @ R.T; flip = n[:, 2] < 0
    n[flip] *= -1; on = np.where(flip[:, None], -on, on)                                      # light every face as the viewer meets it
    nx, ny, nz = n[:, 0], n[:, 1], n[:, 2]; mm = p * F(mesh["mm"]); up = (p[:, 2] - mesh["lo"]) / max(1e-6, mesh["hi"] - mesh["lo"])
    rough = float(mat.get("rough", 0.45)); metal = float(mat.get("metal", 0) or 0); coat = float(mat.get("coat", 0) or 0)
    base = np.broadcast_to((np.array(mat["color"][:3], F) / 255) ** F(2.0), p.shape)
    if mat.get("grad"):
        g = (np.array(mat["grad"], F)[:, :3] / 255) ** F(2.0); t = np.clip(up, 0, 1) * (len(g) - 1); i = np.minimum(t.astype(np.int32), len(g) - 2); f = (t - i)[:, None]; base = g[i] * (1 - f) + g[i + 1] * f
    tex = mat.get("tex"); sx, sy = nx, ny
    if tex: base, nx, ny = _texture(tex, base, mm, on, nx, ny)
    key = np.array([-0.52, 0.50, 0.69], F); key /= np.linalg.norm(key); hv = key + np.array([0, 0, 1], F); hv /= np.linalg.norm(hv)
    kd = np.clip(nx * key[0] + ny * key[1] + nz * key[2], 0, 1); hs = np.clip(nx * hv[0] + ny * hv[1] + nz * hv[2], 0, 1)
    fil = np.clip(nx * 0.80 + ny * 0.05 + nz * 0.42, 0, 1); fres = (1 - np.clip(nz, 0, 1)) ** 3; hemi = 0.5 + 0.5 * ny
    # A flat face would mirror one single spot of the room and go all white or all dark. The room is close by, so where on
    # the model a point sits shifts what it reflects: a flat top shows a sweep of light across it, as a real one does.
    at = p @ R.T; rx, ry, rz = 2 * nz * nx + 0.42 * at[:, 0], 2 * nz * ny + 0.42 * at[:, 1], 2 * nz * nz - 1 + 0.2 * at[:, 2]
    ln = 1 / np.sqrt(rx * rx + ry * ry + rz * rz + 1e-6); rx, ry, rz = rx * ln, ry * ln, rz * ln
    lit = (0.74 * kd + 0.22 * fil)[:, None] * np.array([1.0, 0.98, 0.95], F) + (0.10 + 0.20 * hemi)[:, None] * np.array([0.85, 0.95, 1.12], F)
    dif = base * lit
    if clear and not metal: dif = dif * 0.75 + base * 0.22                                     # light carried inside the plastic
    env = _reflect_env(rx, ry, rz, rough); spec = (hs ** (4 + 90 * (1 - rough) ** 2))[:, None] * F(0.55 * (1 - rough) + 0.05)
    col = dif * (1 - metal) + metal * base * (env * 1.55 + spec * 1.6 + 0.06)
    col = col + (1 - metal) * ((0.04 + 0.5 * fres[:, None]) * env * (1 - rough) + spec * 0.6)
    silk = float(mat.get("silk", 0) or 0)
    if silk:                                                       # printed silk: layers that shine in bands and shift colour as they face away
        band = np.sin(mm[:, 2] * 7.5) * 0.10; sheen = np.clip(hs + band, 0, 1) ** 5; hue = np.stack([base[:, 0], base[:, 1], base[:, 2]], 1) * (1 - fres[:, None]) + base[:, [1, 2, 0]] * fres[:, None]
        col = col * (1 - silk * 0.55) + silk * (hue * (0.25 + 0.55 * lit) + sheen[:, None] * (0.35 + 0.65 * hue) * 0.75)
    irid = float(mat.get("irid", 0) or 0)
    if irid:                                                       # a soap-thin film: its colour goes by how steeply you look at it
        film = _spectrum((1.7 * (1 - nz) + 0.10 * up + 0.12 * nx + 0.52).astype(F), 0.08)
        col = col * (1 - irid * 0.5) + irid * film * (0.20 + 0.75 * env + 0.35 * fres[:, None]) * 0.72
    holo = float(mat.get("holo", 0) or 0)
    if holo:
        c, amt = _hologram(mat, mm, on, nz, nx + hv[0] * 0.8 - 0.15, ny + hv[1] * 0.8 - 0.35, R); shine = 0.42 + 0.95 * env + 1.1 * hs[:, None] ** 8
        col = col * (1 - holo * 0.55) + holo * c * amt[:, None] * shine
    fl = mat.get("flake")
    if isinstance(fl, dict) and not back:
        view = R[2].astype(F); near = (0.24 + 0.14 * kd + 0.75 * hs ** 6 + 0.35 * fres).astype(F); body = np.clip(base ** F(0.5), 0, 1); col = np.array(col)
        for depth, seed, gain in ((0.02, 0, 1.0), (0.7, 37, 0.8)):
            q = mm if depth < 0.1 else mm - (view * (depth / 1.5) + on * depth * 0.5)            # the deeper ones slide against the surface as it turns
            i, g = _flakes(fl, q, view, near, body, seed, depth, float(fl.get("d", 3.4)))
            if g is not None: col[i] += g * gain
    if coat and tex: rx, ry = 2 * nz * sx + 0.42 * at[:, 0], 2 * nz * sy + 0.42 * at[:, 1]; hs = np.clip(sx * hv[0] + sy * hv[1] + nz * hv[2], 0, 1)      # lacquer lies smooth over the weave
    if coat: cenv = _reflect_env(rx, ry, rz, 0.06); col = col + coat * ((0.05 + 0.75 * fres[:, None]) * cenv + (hs ** 160)[:, None] * 0.9)
    glow = float(mat.get("glow", 0) or 0)
    if glow: col = col * (1 - 0.4 * glow) + glow * np.sqrt(base) * (0.62 + 0.38 * nz[:, None])
    col = col / (1 + np.maximum(col - 0.75, 0) * 0.75)                       # bright things ease into white instead of clipping
    rgb = np.sqrt(np.clip(col, 0, 1)).astype(F)
    if not clear: return rgb, np.ones(len(rgb), F)
    a = (1 - clear) + clear * (0.22 + 0.62 * fres) + 0.5 * np.clip(rgb.max(1) - 0.85, 0, 1) * 3
    return rgb, np.clip(a * (0.8 if back else 1.0), 0, 1).astype(F)


def _texture(tex, base, mm, on, nx, ny):
    u, v, _, _, _ = _plane(mm, on)
    if tex == "brushed":                                           # fine lines all one way
        r = _hash(np.floor(v * 9).astype(np.int64), np.floor(u * 0.12).astype(np.int64), np.zeros(len(u), np.int64), 3) - 0.5
        return base * (1 + 0.16 * r[:, None]), nx + 0.05 * r, ny + 0.10 * r
    if tex == "wood":
        w = np.hypot(mm[:, 0] * 0.9 + 14 + 1.3 * np.sin(mm[:, 2] * 0.07), mm[:, 1] * 0.9 + 1.1 * np.sin(mm[:, 2] * 0.09 + 1)); ring = (w * 0.42) % 1.0
        g = 0.72 + 0.34 * ring ** 1.6 + 0.10 * (_hash(np.floor(mm[:, 0] * 5).astype(np.int64), np.floor(mm[:, 1] * 5).astype(np.int64), np.floor(mm[:, 2] * 0.35).astype(np.int64), 4) - 0.5)
        return base * g[:, None], nx, ny
    if tex == "stone":
        g = np.zeros(len(u), F)
        for f, k in ((0.35, 0.5), (0.9, 0.3), (3.5, 0.25)): c = np.floor(mm * f + 100).astype(np.int64); g += k * (_smooth(mm * f + 100) - 0.5)
        return base * (1 + 0.55 * g[:, None]), nx, ny
    if tex == "weave":                                             # carbon fibre: over two, under two
        s = 1.6; a, b = np.floor(u / s), np.floor(v / s); over = ((a + b) % 4) < 2; f = np.where(over, (u / s) % 1.0, (v / s) % 1.0) - 0.5
        return base * (0.7 + 0.9 * over)[:, None], nx + np.where(over, f, 0) * 0.5, ny + np.where(over, 0, f) * 0.5
    return base, nx, ny


def _smooth(q):
    """Smooth noise 0-1 at points q."""
    c = np.floor(q).astype(np.int64); f = (q - c).astype(F); f = f * f * (3 - 2 * f); out = np.zeros(len(q), F)
    for ix in (0, 1):
        for iy in (0, 1):
            for iz in (0, 1):
                w = (f[:, 0] if ix else 1 - f[:, 0]) * (f[:, 1] if iy else 1 - f[:, 1]) * (f[:, 2] if iz else 1 - f[:, 2]); out += w * _hash(c[:, 0] + ix, c[:, 1] + iy, c[:, 2] + iz, 21)
    return out


def _soft_edge(img):
    """Takes the stairs off the outline: a pixel on the rim becomes the average of itself and its neighbours, inside and out."""
    a = img[..., 3]; solid = a > 0; q = np.pad(solid, 1); near = q[:-2, 1:-1].astype(np.int8) + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]
    rim = np.flatnonzero((near > 0) & (near < 4))
    if not len(rim): return img
    P = np.pad(img, ((1, 1), (1, 1), (0, 0))); w = P.shape[1]; at = (rim // a.shape[1] + 1) * w + rim % a.shape[1] + 1; f = P.reshape(-1, 4)
    out = img.reshape(-1, 4).copy(); out[rim] = f[at] * 0.4 + (f[at - 1] + f[at + 1] + f[at - w] + f[at + w]) * 0.15; return out.reshape(img.shape)


def _halo(img, glow):
    """Light spilling round a glowing model."""
    k = 8; h, w = img.shape[0] // k * k, img.shape[1] // k * k; s = img[:h, :w].reshape(h // k, k, w // k, k, 4).mean((1, 3))
    for _ in range(3):
        for ax in (0, 1): s = (np.roll(s, 1, ax) + np.roll(s, -1, ax) + s + np.roll(s, 2, ax) + np.roll(s, -2, ax)) / 5
    n = len(s); t = (np.arange(img.shape[0]) + 0.5) / k - 0.5; i = np.clip(np.floor(t).astype(int), 0, n - 1); j = np.minimum(i + 1, n - 1); f = np.clip(t - i, 0, 1)[:, None, None].astype(F)
    s = s[i] * (1 - f) + s[j] * f; g = f.reshape(1, -1, 1); s = s[:, i] * (1 - g) + s[:, j] * g
    u = np.abs(np.linspace(-1, 1, img.shape[0], dtype=F)); fade = np.clip((1 - u) * 6, 0, 1); s = s * (fade[:, None] * fade[None, :])[..., None]      # gone before the picture's edge
    return img + s * F(0.75 * glow) * (1 - img[..., 3:4])
