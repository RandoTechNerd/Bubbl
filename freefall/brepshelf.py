"""The models Bubbl has made, kept so it can pull one back up, change it, and go back to how it was.

One folder a model, under Bubbl's own data folder:   brep/models/<id>/
    model.json   what it is (see new() below): title, what was asked, sizes, look, the changes so far
    model.js     its BREPcode code now, and v1.js, v2.js ... as it was before each change
    model.stl    the shape now, and model.shine.npz, the light mesh the bubble draws
    style.json   the last pick in the Shine panel (written by the lens; newer than model.json's own look wins)

Each folder stands alone and every file is written whole and then swapped in, so a crash or a power cut can spoil one
change at most. A folder that cannot be read is skipped, never fatal. Nothing here leaves the computer.
"""
import appdir
import json
import os
import re
import shutil
import time

KEEP = 300                                                        # past this many, the longest unused go to brep/models/removed


def root():
    import brepbubble
    return os.path.join(brepbubble.CACHE, "models")


def _write(path, text):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f: f.write(text)
    appdir.swap_in(tmp, path)


def _read(path):
    with open(path, encoding="utf-8") as f: return f.read()


def folder(m): return os.path.join(root(), m["id"])
def code_path(m): return os.path.join(folder(m), "model.js")
def stl_path(m): return os.path.join(folder(m), "model.stl")
def style_path(m): return os.path.join(folder(m), "style.json")


def save(m):
    os.makedirs(folder(m), exist_ok=True); _write(os.path.join(folder(m), "model.json"), json.dumps(m, indent=1)); return m


def load(mid):
    """One model by id, or None when it is not there or cannot be read."""
    if not re.fullmatch(r"[\w-]{1,80}", str(mid or "")): return None
    try:
        m = json.loads(_read(os.path.join(root(), mid, "model.json")))
        if not isinstance(m, dict) or not str(m.get("title") or "").strip(): return None
        m["id"] = mid; m.setdefault("changes", []); m.setdefault("size", []); m.setdefault("asked", []); m["used"] = float(m.get("used") or 0); m["made"] = float(m.get("made") or 0)
        if not os.path.exists(code_path(m)) and not os.path.exists(stl_path(m)): return None
    except (OSError, ValueError, TypeError):
        return None
    try:                                                           # something picked in the Shine panel since
        s = json.loads(_read(style_path(m)))
        if isinstance(s.get("mat"), dict) and float(s.get("at", 0)) > float(m.get("styled") or 0): m["mat"], m["look"], m["styled"] = s["mat"], s.get("look"), float(s["at"])
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return m


def everything():
    """Every model that can be read, the last used first."""
    try: ids = [d for d in os.listdir(root()) if d != "removed"]
    except OSError: return []
    return sorted((m for m in map(load, ids) if m), key=lambda m: -m["used"])


def new(got, asked="", mat=None, look="plain"):
    """Keep a model that was just built. got: what brepbubble.build() or build_code() answered. The same catalogue design or
    link, still as it was first made, is the same entry; anything changed since is left alone and a fresh one is made."""
    code = _read(got["code"]) if os.path.exists(got.get("code", "")) else ""; now = time.time()
    for m in everything():
        if m.get("kind") == got.get("kind") and m.get("source") == got.get("id") and not m["changes"] and got.get("kind") != "written":
            try: same = _read(code_path(m)) == code and os.path.exists(stl_path(m))
            except OSError: same = False
            if same:
                m["used"] = now; m["asked"] = ([a for a in m["asked"] if a != asked] + [asked])[-8:] if asked else m["asked"]; return save(m)
    slug = re.sub(r"[^a-z0-9]+", "-", got["title"].lower()).strip("-")[:40] or "model"; stamp = time.strftime("%y%m%d-%H%M%S", time.localtime(now)); mid = f"{slug}-{stamp}"; n = 2
    while os.path.exists(os.path.join(root(), mid)): mid = f"{slug}-{stamp}-{n}"; n += 1
    m = {"id": mid, "title": got["title"], "kind": got.get("kind"), "source": got.get("id"), "asked": [asked] if asked else [], "made": now, "used": now, "size": got.get("size") or [], "triangles": got.get("triangles"),
         "dials": got.get("dials") or [], "look": look, "mat": mat, "styled": now, "changes": []}
    os.makedirs(folder(m), exist_ok=True); shutil.copyfile(got["stl"], stl_path(m)); _write(code_path(m), code); save(m); _tidy(); return m


def changed(m, got, code, what):
    """A change that built: the code before it is kept as the next v<n>.js, and the new shape takes its place."""
    n = len(m["changes"]) + 1; old = _read(code_path(m)); _write(os.path.join(folder(m), f"v{n}.js"), old)
    tmp = stl_path(m) + ".tmp"; shutil.copyfile(got["stl"], tmp); appdir.swap_in(tmp, stl_path(m)); _write(code_path(m), code)
    m["changes"].append({"what": what[:160], "at": time.time(), "size": m.get("size") or []}); m["size"] = got.get("size") or m["size"]; m["triangles"] = got.get("triangles"); m["used"] = time.time(); return save(m)


def before(m):
    """The code as it was before the last change, or None at the start."""
    if not m["changes"]: return None
    try: return _read(os.path.join(folder(m), f"v{len(m['changes'])}.js"))
    except OSError: return None


def undone(m, got, code):
    tmp = stl_path(m) + ".tmp"; shutil.copyfile(got["stl"], tmp); appdir.swap_in(tmp, stl_path(m)); _write(code_path(m), code); last = m["changes"].pop()
    try: os.remove(os.path.join(folder(m), f"v{len(m['changes']) + 1}.js"))
    except OSError: pass
    m["size"] = got.get("size") or m["size"]; m["triangles"] = got.get("triangles"); m["used"] = time.time(); save(m); return last


def styled(m, mat, look):
    m["mat"], m["look"], m["styled"], m["used"] = mat, look, time.time(), time.time(); return save(m)


def used(m): m["used"] = time.time(); return save(m)
def rename(m, title): m["title"] = title.strip()[:60]; return save(m)


def remove(m):
    """Off the shelf, into brep/models/removed, where it can still be found by hand."""
    to = os.path.join(root(), "removed"); os.makedirs(to, exist_ok=True); dest = os.path.join(to, m["id"])
    if os.path.exists(dest): dest += f"-{int(time.time())}"
    shutil.move(folder(m), dest); return dest


def _tidy():
    for m in everything()[KEEP:]:
        try: remove(m)
        except OSError: pass


_SMALL = {"a", "an", "the", "my", "me", "of", "for", "model", "that", "you", "we", "i", "made", "make", "one", "with", "it", "last", "first", "from", "yesterday", "today", "earlier", "again", "3d", "bubble", "bubbl", "in"}


def _words(s): return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in re.findall(r"[a-z0-9]+", str(s).lower()) if w not in _SMALL]


def find(said, models=None):
    """The kept models that fit what was said, best first: by name, by what was asked, by a change ("the one with the hole"), by look and by day."""
    models = everything() if models is None else models; s = said.lower(); want = _words(said); day = None; now = time.localtime(); midnight = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))
    if "yesterday" in s: day = (midnight - 86400, midnight)
    elif re.search(r"\btoday|this morning|this afternoon\b", s): day = (midnight, midnight + 86400)
    elif "last week" in s: day = (midnight - 14 * 86400, midnight - 86400)
    hits = []
    for m in models:
        if day and not (day[0] <= m["made"] < day[1] or day[0] <= m["used"] < day[1]): continue
        if not want: hits.append((1.0, m["used"], m)); continue
        title = _words(m["title"]); rest = _words(" ".join(m["asked"])) + _words(" ".join(c.get("what", "") for c in m["changes"])) + _words(m.get("look") or ""); score = sum(1.0 if w in title else 0.6 if w in rest else 0.0 for w in want) / len(want)
        if score >= 0.6: hits.append((score, m["used"], m))
    hits.sort(key=lambda h: (-h[0], -h[1])); return [h[2] for h in hits]


def when(t):
    """A day as people say it."""
    a, b = time.localtime(t), time.localtime(); days = round((time.mktime((b.tm_year, b.tm_mon, b.tm_mday, 12, 0, 0, 0, 0, -1)) - time.mktime((a.tm_year, a.tm_mon, a.tm_mday, 12, 0, 0, 0, 0, -1))) / 86400)
    return "today" if days <= 0 else "yesterday" if days == 1 else time.strftime("%A", a) if days < 7 else time.strftime("%B ", a) + str(a.tm_mday)
