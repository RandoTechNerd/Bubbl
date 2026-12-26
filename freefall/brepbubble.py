"""BREPcode in a bubble: a real BREPcode model, built on this PC by BREPcode's own kernel and shown turning in Bubbl's
bubble, without opening the BREPcode app.

Three ways in:
  - the catalogue: 234 tested designs ("make me a phone stand", "show me a coat hook 80 long")
  - BREPcode links: models saved at brepcode.com/m/<name> ("show me the jet engine", "brepcode.com/m/hinged-coat-hook")
  - looks: "make it rainbow glitter", "show it in brushed steel" restyle what is turning

Once it is up it can be turned by hand (drag, wheel) or by voice, changed ("20 percent wider", "add a hole", "make it red",
"add a hexagon hologram"), undone, and pulled back up later ("bring back the phone stand"). See brepedit.py (the words and
the changes), brepshelf.py (what it keeps), brepshine.py (materials), and mag/turntable.py and mag/shine.py (the lens side).

It needs a BREPcode source folder (Settings > brepcode_src, else the newest BrepScript folder beside Bubbl) and Node.
Without them, the BREPcode app or brepcode.com takes the request instead, as before.
"""
import appdir
import glob
import json
import os
from platforms import P
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(P.data_root(), "Bubbl")
CACHE = os.path.join(DIR, "brep")
LINKS_API = "https://brepcode.com/api/public/links"

# Models people share as links. The slug is what goes after brepcode.com/m/; the words are what people call them.
LINKED = [
    {"slug": "hinged-coat-hook", "title": "Hinged coat hook", "words": ["hinged coat hook", "fold out coat hook", "folding coat hook", "fold-out hook"]},
    {"slug": "jet-engine", "title": "Jet engine", "words": ["jet engine", "jet", "engine model"]},
    {"slug": "turbofan", "title": "Turbofan", "words": ["turbofan", "turbo fan", "fan engine"]},
    {"slug": "printmotor", "title": "PrintMotor (hairpin)", "words": ["printmotor", "print motor", "printed motor", "hairpin motor", "3d printed motor"]},
    {"slug": "fastmotor", "title": "PrintMotor (fast)", "words": ["fast motor", "fastmotor", "fast print motor"]},
    {"slug": "geared-wall-holder", "title": "Geared wall holder", "words": ["geared wall holder", "geared holder", "gear holder"]},
    {"slug": "top-hat", "title": "Top hat", "words": ["top hat"]},
    {"slug": "glasses-case", "title": "Glasses case", "words": ["glasses case", "spectacles case"]},
    {"slug": "gaggia", "title": "Gaggia back pack", "words": ["gaggia", "gaggia pack", "espresso machine pack"]},
    {"slug": "fun-chair", "title": "Teardrop chair", "words": ["fun chair", "teardrop chair", "statement chair"]},
    {"slug": "cat", "title": "Cat", "words": ["cat model", "the cat"]},
]

# The looks BREPcode can put on a model (Material > Filament and the Shine lab). Shown here as a colour and a finish.
LOOKS = {
    # Shine lab
    "plain": ((125, 211, 252), "matte"), "iridescent film": ((170, 200, 255), "irid"), "clear coat": ((120, 190, 255), "gloss"),
    "silk layers": ((230, 120, 200), "silk"), "deep flake": ((90, 110, 220), "glitter"), "holo facets": ((200, 200, 230), "holo"),
    "inner glow": ((255, 170, 90), "glow"), "silk film": ((220, 160, 240), "silk"),
    "clear sparkle": ((210, 230, 255), "glitter"), "rainbow glitter": ((200, 160, 255), "rainbow"), "fine shimmer": ((150, 220, 220), "glitter"),
    "chunky hex": ((180, 180, 220), "glitter"), "gold dust": ((230, 190, 90), "glitter"), "galaxy": ((60, 50, 120), "glitter"), "satin frost": ((220, 230, 240), "matte"),
    "rainbow foil": ((220, 200, 255), "holo"), "hex mosaic": ((180, 210, 255), "holo"), "shattered": ((200, 220, 255), "holo"), "starburst": ((255, 220, 180), "holo"),
    "guilloche": ((200, 200, 220), "holo"), "inner hex mosaic": ((150, 190, 255), "holo"), "inner shards": ((170, 200, 255), "holo"), "inner rainbow": ((220, 180, 255), "rainbow"),
    "holo shimmer": ((210, 200, 255), "holo"), "holo hex flake": ((190, 210, 255), "holo"), "opal depth": ((230, 220, 240), "irid"),
    # filament spools
    "ruby red": ((200, 30, 50), "gloss"), "pink blue gradient": ((220, 120, 220), "gradient"), "violet flake": ((140, 80, 220), "glitter"),
    "teal violet glitter": ((70, 170, 190), "glitter"), "midnight gold flake": ((30, 30, 70), "glitter"), "ocean gradient": ((40, 140, 200), "gradient"),
    "smoky violet": ((90, 70, 120), "glitter"), "pastel glitter": ((240, 190, 220), "glitter"), "gold flake": ((220, 180, 80), "glitter"), "pink ombre": ((240, 140, 180), "gradient"),
    "crystal clear": ((225, 235, 245), "clear"), "ice blue": ((170, 215, 245), "clear"), "sapphire blue": ((40, 80, 200), "clear"), "aqua teal": ((40, 190, 190), "clear"),
    "emerald green": ((30, 170, 90), "clear"), "lemon yellow": ((245, 220, 60), "clear"), "amber orange": ((240, 150, 40), "clear"), "rose pink": ((240, 130, 160), "clear"),
    "amethyst purple": ((150, 90, 200), "clear"), "smoke grey": ((110, 115, 125), "clear"),
    # materials
    "pla": ((125, 211, 252), "matte"), "petg": ((120, 200, 240), "gloss"), "abs": ((220, 220, 220), "matte"), "nylon": ((235, 232, 220), "matte"), "resin": ((200, 205, 215), "gloss"),
    "tpu": ((60, 60, 70), "matte"), "carbon fiber": ((40, 42, 46), "matte"), "titanium": ((150, 150, 160), "metal"), "aluminum": ((190, 195, 205), "metal"), "aluminium": ((190, 195, 205), "metal"),
    "steel": ((160, 165, 175), "metal"), "brushed steel": ((170, 175, 185), "metal"), "brass": ((200, 165, 80), "metal"), "copper": ((200, 110, 70), "metal"), "gold": ((230, 185, 70), "metal"),
    "chrome": ((215, 220, 230), "metal"), "oak": ((175, 130, 80), "matte"), "wood": ((175, 130, 80), "matte"), "stone": ((140, 138, 130), "matte"), "concrete": ((160, 160, 155), "matte"),
    "ceramic": ((240, 238, 230), "gloss"), "glass": ((200, 225, 240), "clear"), "acrylic": ((210, 230, 245), "clear"), "glow in the dark": ((150, 255, 170), "glow"),
}
LOOK_ALIASES = {"rainbow": "rainbow glitter", "glitter": "clear sparkle", "sparkly": "clear sparkle", "holographic": "rainbow foil", "holo": "rainbow foil",
                "metal": "brushed steel", "metallic": "brushed steel", "clear": "crystal clear", "see through": "crystal clear", "translucent": "crystal clear",
                "glow": "glow in the dark", "silk": "silk layers", "opal": "opal depth", "shiny": "clear coat", "iridescent": "iridescent film",
                "red": "ruby red", "blue": "sapphire blue", "green": "emerald green", "yellow": "lemon yellow", "orange": "amber orange", "pink": "rose pink",
                "purple": "amethyst purple", "grey": "smoke grey", "gray": "smoke grey", "black": "carbon fiber", "white": "ceramic", "silver": "aluminum"}


# ------------------------------------------------------------------ where BREPcode's source is
def _settings():
    try:
        with open(os.path.join(DIR, "settings.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def source_root():
    """A BREPcode source folder that can build headlessly, or None. Settings first, then the newest BrepScript folder near Bubbl."""
    want = ("src/runcode.js", "src/catalog/index.js", "index.js")
    ok = lambda d: d and all(os.path.exists(os.path.join(d, w)) for w in want) and os.path.isdir(os.path.join(d, "node_modules"))
    s = (_settings().get("brepcode_src") or os.environ.get("BREPCODE_SRC") or "").strip()
    if ok(s):
        return s
    up = os.path.dirname(os.path.dirname(HERE))                    # the folder Bubbl's repository sits in
    ups = [up]
    if getattr(sys, "frozen", False):                              # the installed app has no repository beside it: the usual places for one
        ups = [os.path.expanduser(p) for p in ("~", "~/code", "~/Code", "~/Developer", "~/Projects", "~/src", "~/GitHub")]
    found = [d for up in ups for pat in ("BrepScript", "BrepScript-wt/*", "BREPcode", "brepcode") for d in glob.glob(os.path.join(up, pat)) if ok(d)]
    return max(found, key=lambda d: os.path.getmtime(os.path.join(d, "src", "catalog", "index.js"))) if found else None


def node():
    """Node, from the PATH or where its installers put it (an app started from the Dock or the Start menu has a short PATH)."""
    spots = [r"C:\Program Files\nodejs\node.exe", "/opt/homebrew/bin/node", "/usr/local/bin/node", os.path.expanduser("~/.volta/bin/node")]
    spots += sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/node")), key=lambda d: [int(x) for x in re.findall(r"\d+", d.split("node")[-2])] or [0], reverse=True)[:1]
    return shutil.which("node") or next((d for d in spots if os.path.exists(d)), None)


def available():
    return bool(source_root() and node())


def missing():
    """What a build here still needs, in words, or ""."""
    if not node(): return "Node, a free program from nodejs.org"
    return "" if source_root() else "BREPcode's source folder beside Bubbl's, with its packages installed"


_fence = {}


def _fenced(root):
    """Node flags that keep a model's code to the BREPcode folder and Bubbl's own model folder. A shared link or an AI wrote
    that code: it draws a shape, and has no business reading or changing anything else on this computer. [] on a Node too old for it."""
    if "flags" not in _fence:
        try: v = [int(x) for x in re.findall(r"\d+", subprocess.run([node(), "--version"], capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW).stdout)[:2]]
        except Exception: v = [0, 0]
        _fence["flags"] = "--permission" if v >= [23, 5] or (v[0] == 22 and v >= [22, 13]) else "--experimental-permission" if v[0] in (20, 21, 22) else ""
    if not _fence["flags"]: return []
    may = {os.path.realpath(root), root, HERE, os.path.realpath(HERE), os.path.dirname(os.path.realpath(BUILD)), CACHE, os.path.realpath(CACHE)} | {os.path.realpath(os.path.join(root, "node_modules", d)) for d in ("three", "manifold-3d", "brep-io-kernel")}
    # a link to a folder that holds another link (a Windows junction to a shared node_modules): Node looks at the step between, too
    may |= {os.path.join(os.path.realpath(os.path.join(root, "node_modules")), d) for d in ("three", "manifold-3d", "brep-io-kernel")}
    return [_fence["flags"], *[f"--allow-fs-read={d}" for d in sorted(may)], f"--allow-fs-write={CACHE}", f"--allow-fs-write={os.path.realpath(CACHE)}"]


BUILD = os.path.join(HERE, "brepbuild.mjs")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)              # Windows: no console window
STOPPED = "stopped"


def _run(*args, timeout=90, stop=None, tick=None):
    """One build in Node. Never waits past `timeout` seconds; `stop` (an event) ends it at once; tick(seconds) is told every
    few seconds that it is still going. Always answers {"ok": ...}."""
    root, exe = source_root(), node()
    if not root or not exe: return {"ok": False, "error": f"I need {missing()}"}
    os.makedirs(CACHE, exist_ok=True); fence = _fenced(root) if args and args[0] == "code" else []
    try: job = subprocess.Popen([exe, *fence, BUILD, root, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=CACHE, creationflags=NO_WINDOW)
    except OSError as e: return {"ok": False, "error": f"Node did not start ({type(e).__name__})"}
    t0 = time.monotonic(); told = 0; out = err = ""; why = ""
    while True:
        try: out, err = job.communicate(timeout=0.2); break
        except subprocess.TimeoutExpired: pass
        took = time.monotonic() - t0; why = STOPPED if stop is not None and stop.is_set() else f"it was still not done after {timeout} seconds" if took > timeout else ""
        if why:
            job.kill()
            try: job.communicate(timeout=3)
            except subprocess.TimeoutExpired: pass
            return {"ok": False, "error": why, "stopped": why == STOPPED}
        if tick and int(took // 5) > told: told = int(took // 5); tick(took)
    for line in reversed((out or "").strip().splitlines()):
        try: got = json.loads(line)
        except ValueError: continue
        if isinstance(got, dict): return got
    return {"ok": False, "error": (err or out or "no answer").strip().splitlines()[-1][:300] if (err or out or "").strip() else "no answer"}


# ------------------------------------------------------------------ the catalogue
_cat = None


def catalog():
    """[{id, category, title, names, examples, summary}], cached for a day."""
    global _cat
    if _cat is not None:
        return _cat
    path = os.path.join(CACHE, "catalog.json")
    try:
        if time.time() - os.path.getmtime(path) < 86400:
            with open(path, encoding="utf-8") as f:
                got = json.load(f)
            if isinstance(got, list) and got:
                _cat = got; return _cat
    except (OSError, ValueError):
        pass
    if not available():
        _cat = []; return _cat
    got = _run("catalog", timeout=60)
    _cat = got.get("families") or []
    if _cat:
        os.makedirs(CACHE, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(_cat, f)
        appdir.swap_in(path + ".tmp", path)
    else:
        got, _cat = _cat, None; return got                          # it did not answer this time: ask again next time
    return _cat


def _words(s):
    return [w for w in re.findall(r"[a-z0-9]+", str(s).lower()) if w not in ("a", "an", "the", "me", "my", "for", "of", "some", "model", "please", "brepcode", "in", "bubble")]


def find(spoken):
    """The best match for what was asked: ("link", entry) or ("family", entry) or None."""
    said = " ".join(_words(spoken))
    if not said:
        return None
    m = re.search(r"brepcode\.com/m/([A-Za-z0-9._-]{1,64})|(?:#s=)([A-Za-z0-9._-]{1,64})", spoken)
    if m:
        slug = m.group(1) or m.group(2)
        return ("link", next((l for l in LINKED if l["slug"] == slug), {"slug": slug, "title": slug.replace("-", " ").title(), "words": []}))
    for l in LINKED:
        if any(re.search(r"\b" + re.escape(w) + r"\b", said) for w in l["words"]) or said == l["slug"].replace("-", " "):
            return ("link", l)
    best, top, best_name = None, 0.0, ""
    sw = set(said.split())
    for f in catalog():
        for name in [f["title"]] + list(f.get("names") or []) + [f["id"].replace("-", " ")]:
            nw = set(_words(name))
            if not nw:
                continue
            if " ".join(_words(name)) in said:
                score = 2.0 + len(nw)                               # the whole name is in what was said
            else:
                score = len(nw & sw) / len(nw)
            if score > top:
                best, top, best_name = f, score, name
    if best and top >= 0.99:
        best = dict(best); best["_whole"] = top >= 2.0; best["_said_is_name"] = " ".join(_words(best_name)) == said; best["_name_words"] = len(_words(best_name))
        return ("family", best)
    return None


# ------------------------------------------------------------------ building, and a light mesh for the bubble
def _fetch_link(slug):
    with urllib.request.urlopen(f"{LINKS_API}?slug={urllib.parse.quote(slug)}", timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    return str(data.get("payload") or ""), str(data.get("name") or slug)


def _cached(stl, days=None):
    """A build from before, when both its files are whole; else None."""
    try:
        if days and time.time() - os.path.getmtime(stl) > days * 86400: return None
        with open(stl + ".json", encoding="utf-8") as f: got = json.load(f)
        return got if got.get("ok") and "dials" in got and os.path.getsize(stl) > 100 and os.path.exists(got.get("code", "")) else None
    except (OSError, ValueError, AttributeError):
        return None


def build(kind, entry, params=None, stop=None, tick=None):
    """Build it. Returns {"ok", "stl", "title", "size", "triangles", "ms", "code"} or {"ok": False, "error"}."""
    import urllib.parse  # noqa: F401  (used by _fetch_link)
    os.makedirs(CACHE, exist_ok=True)
    if kind == "family":
        key = entry["id"] + ("-" + "-".join(f"{k}{v}" for k, v in sorted((params or {}).items())) if params else "")
        stl = os.path.join(CACHE, re.sub(r"[^\w.-]+", "_", key) + ".stl")
        was = None if params else _cached(stl)
        if was: return was
        got = _run("family", entry["id"], stl, *[f"{k}={v}" for k, v in (params or {}).items()], stop=stop, tick=tick)
        title = entry["title"]
    else:
        stl = os.path.join(CACHE, "link-" + re.sub(r"[^\w.-]+", "_", entry["slug"]) + ".stl")
        was = _cached(stl, days=7)
        if was: return was
        try:
            import urllib.parse
            code, name = _fetch_link(entry["slug"])
        except Exception as e:
            return {"ok": False, "error": f"brepcode.com did not answer ({type(e).__name__})"}
        if not code.strip():
            return {"ok": False, "error": f"there is no model at brepcode.com/m/{entry['slug']}"}
        src = stl[:-4] + ".js"
        with open(src, "w", encoding="utf-8") as f:
            f.write(code)
        got = _run("code", src, stl, timeout=180, stop=stop, tick=tick)
        title = entry.get("title") or name
    if not got.get("ok"):
        return {"ok": False, "error": str(got.get("error", "it did not build"))[:200], "stopped": bool(got.get("stopped"))}
    out = {"ok": True, "stl": stl, "title": title, "size": got.get("size"), "triangles": got.get("triangles"), "ms": got.get("ms"),
           "params": got.get("params") or [], "dials": got.get("dials") or [], "code": stl[:-4] + ".js", "kind": kind, "id": entry.get("id") or entry.get("slug")}
    with open(stl + ".json", "w", encoding="utf-8") as f:
        json.dump(out, f)
    return out


def build_code(code, title, stop=None, tick=None):
    """Build code someone (or a model) wrote. Same answer as build()."""
    os.makedirs(CACHE, exist_ok=True)
    stl = os.path.join(CACHE, "written-" + re.sub(r"[^\w.-]+", "_", title.lower())[:40] + ".stl")
    with open(stl[:-4] + ".js", "w", encoding="utf-8") as f:
        f.write(code)
    got = _run("code", stl[:-4] + ".js", stl, timeout=120, stop=stop, tick=tick)
    if not got.get("ok"):
        return {"ok": False, "error": str(got.get("error", "it did not build"))[:300], "stopped": bool(got.get("stopped"))}
    return {"ok": True, "stl": stl, "title": title, "size": got.get("size"), "triangles": got.get("triangles"), "ms": got.get("ms"),
            "params": [], "code": stl[:-4] + ".js", "kind": "written", "id": title}


def read_stl(path):
    """Triangles of an STL (text or binary) as a numpy array (n, 3, 3)."""
    import numpy as np
    with open(path, "rb") as f:
        head = f.read(84); rest = f.read()
    if head[:5] == b"solid" and b"facet" in rest[:2000] + head:
        txt = (head + rest).decode("utf-8", "ignore")
        v = np.array(re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", txt), dtype="float32")
        return v[: len(v) // 3 * 3].reshape(-1, 3, 3)
    n = int.from_bytes(head[80:84], "little")
    rec = np.frombuffer(rest[: n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return rec["v"].astype("float32")


def light_mesh(tris, target=2200):
    """The same shape with about `target` triangles, by merging corners that fall in the same small cell (vertex clustering),
    centred and scaled to fit a unit ball, z up. Good enough to turn in a bubble; the real model is untouched."""
    import numpy as np
    t = np.asarray(tris, dtype="float64")
    if len(t) == 0:
        return t
    lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0); span = float((hi - lo).max()) or 1.0
    cells = 220
    while True:
        q = np.floor((t - lo) / span * cells).astype(np.int64)
        key = (q[..., 0] * cells + q[..., 1]) * cells + q[..., 2]
        keep = (key[:, 0] != key[:, 1]) & (key[:, 1] != key[:, 2]) & (key[:, 0] != key[:, 2])
        k = key[keep]
        uniq, first = np.unique(np.sort(k, axis=1), axis=0, return_index=True)
        if len(first) <= target or cells <= 12:
            break
        cells = int(cells * 0.8)
    flat = key[keep].reshape(-1); pts = t[keep].reshape(-1, 3)
    ids, inv = np.unique(flat, return_inverse=True)
    sums = np.zeros((len(ids), 3)); np.add.at(sums, inv, pts); cnt = np.bincount(inv, minlength=len(ids))[:, None]
    centre = sums / np.maximum(cnt, 1)
    out = centre[inv].reshape(-1, 3, 3)[np.sort(first)]
    mid = (out.reshape(-1, 3).max(0) + out.reshape(-1, 3).min(0)) / 2
    out = out - mid
    r = float(np.sqrt((out.reshape(-1, 3) ** 2).sum(1)).max()) or 1.0
    return (out / r).astype("float32")


def bubble_mesh(stl, target=2200):
    """Write the light mesh beside the STL (.npy) for the bubble to load. Returns its path."""
    import numpy as np
    path = stl[:-4] + f".bubble{target}.npy"
    if not os.path.exists(path) or os.path.getmtime(path) < os.path.getmtime(stl):
        np.save(path, light_mesh(read_stl(stl), target))
    return path


def look_named(spoken):
    s = " ".join(_words(spoken.replace("-", " ")))
    for name in sorted(LOOKS, key=len, reverse=True):
        if re.search(r"\b" + re.escape(name) + r"\b", s):
            return name
    for alias, name in sorted(LOOK_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if re.search(r"\b" + re.escape(alias) + r"\b", s):
            return name
    return None


# ------------------------------------------------------------------ spoken requests
OUR_BUBBLE_MODEL = re.compile(r"^(?:make|show|build|give|get|pull up|bring up|load|open|find|design|create|model|let me see|i want(?: to see)?)(?: me| us)? (?:a |an |the |some |that )?(?:3d |brepcode )?(?:model (?:of )?(?:a |an |the )?)?(?P<what>.+?)"
                              r"(?: (?:in|as|inside) (?:a |the )?(?:bubble|preview|freefall))?(?: (?:from|on|in) (?:the )?brepcode(?: catalog(?:ue)?)?)?$", re.I)
OUR_LINK = re.compile(r"(?:brepcode\.com/m/|#s=)[A-Za-z0-9._-]{1,64}", re.I)
OUR_LOOK = re.compile(r"^(?:make|show|turn|paint|colou?r|render|do|try|put|give)(?: it| that| this| the model| the part)?(?: in| as| into| with)?(?: a| an| some)? (?P<look>.+?)(?: (?:look|finish|filament|material|colou?r|shine))?$"
                      r"|^(?:use|apply|switch to|change (?:it |the look )?to)(?: the| a)? (?P<look2>.+?)(?: (?:look|finish|filament|material|colou?r|shine))?$", re.I)
OUR_OPEN_FULL = re.compile(r"^(?:open|edit|take|send|put)(?: it| that| this| the model)?(?: (?:in|into|to))? (?:the )?(?:brepcode|full brepcode|brepcode app|the app)(?: to edit| so i can edit(?: it)?)?$", re.I)
OUR_SAVE_STL = re.compile(r"^(?:save|export|download|give me)(?: it| that| this| the model)?(?: (?:as|to))? (?:an? )?(?:stl|3d print file|file for printing|print file)$|^(?:send|open) (?:it|that|this)(?: (?:to|in))? (?:the )?(?:slicer|bambu(?: studio)?|orca(?: slicer)?|prusa(?: slicer)?)$", re.I)
OUR_LINKED_LIST = re.compile(r"^(?:what|which)(?: brepcode)? (?:models|links|designs)(?: (?:can you show|do you have|are there))?(?: (?:as|in) (?:a )?bubbles?)?$|^(?:list|show me)(?: the)? (?:brepcode )?(?:linked|shared|featured) models$", re.I)


def handle(st, plain, command, zoomer, app_first=False, write=None):
    """True when it was one of these. `st` is Bubbl's Steerer; models need the BREPcode source and Node here.
    app_first: the BREPcode app is in front (or was named and is open), so model requests are its job. write: a function
    (wanted, error, previous) -> code from a model, for things in no catalogue; None without AI."""
    p = plain.strip(" .?!")
    if app_first and not re.search(r"\bbubble\b", p, re.I):
        return False
    import brepedit, brepshelf, brepshine                          # noqa: F401
    last = getattr(st, "last_brep", None)
    if last is not None and not os.path.exists(last.get("stl", "")): last = None      # an old one, or one made on the website: nothing here to restyle or save
    if last is None:                                               # Bubbl restarted (or reloaded its source) since: the last one shown
        try:
            path = os.path.join(CACHE, "last.json")
            if time.time() - os.path.getmtime(path) < 1800:
                with open(path, encoding="utf-8") as f:
                    last = json.load(f)
                if not os.path.exists(last.get("stl", "")): last = None
        except (OSError, ValueError):
            last = None
    if last is None and OUR_OPEN_FULL.match(p):                    # longer ago: the newest one kept on the shelf
        m = next(iter(brepshelf.everything()), None)
        if m and time.time() - m["used"] < 86400: last = as_built(m)
    if OUR_LINKED_LIST.match(p):
        print(f"\n> {command}   (BREPcode linked models)")
        st.say("I can show: " + ", ".join(l["title"] for l in LINKED[:8]) + ", or any of the 234 catalogue designs. Say: show me the jet engine.", "heard")
        return True
    if last and OUR_SAVE_STL.match(p):
        to = os.path.join(os.path.expanduser("~"), "Documents", "Bubbl", "Models"); os.makedirs(to, exist_ok=True)
        dest = os.path.join(to, re.sub(r'[\\/:*?"<>|]+', " ", last["title"]).strip() + ".stl")
        print(f"\n> {command}   (save STL: {dest})")
        if not st.args.dry_run:
            shutil.copyfile(last["stl"], dest)
            if re.search(r"slicer|bambu|orca|prusa", p, re.I): os.startfile(dest)
            else: os.startfile(to)
        st.acted = True; st.say(f"Saved {last['title']} as an STL in Documents, Bubbl, Models.", "happy")
        return True
    if last and OUR_OPEN_FULL.match(p):
        print(f"\n> {command}   (open {last['title']} in BREPcode)")
        if not st.args.dry_run:
            import webbrowser, brepcode
            code = open(last["code"], encoding="utf-8").read() if os.path.exists(last.get("code", "")) else ""
            if code and (brepcode.alive() or brepcode.start()):
                brepcode.call("set_code", code=code, name=last["title"]); brepcode.call("fit", timeout=10)
            elif last["kind"] == "link":
                webbrowser.open(f"https://brepcode.com/m/{last['id']}")
            else:
                webbrowser.open("https://brepcode.com/?ask=" + urllib.parse.quote(last["title"]))
        st.acted = True; st.say(f"Opening {last['title']} in BREPcode.", "happy")
        return True
    if last and restyle(st, p, command, zoomer, last):
        return True
    link = OUR_LINK.search(command)
    m = OUR_BUBBLE_MODEL.match(p)
    if not (link or m):
        return False
    if not link and not re.search(r"\b(?:model|bubble|brepcode|3d|design|print)\b", p, re.I):
        # "show me the jet engine" is ours only when it names something we can build; "open Chrome" is not
        hit = find(m.group("what"))
        if not hit or (hit[0] == "family" and not (re.match(r"^(?:make|build|design|create|give)\b", p, re.I) and (hit[1]["_said_is_name"] or (hit[1]["_whole"] and hit[1]["_name_words"] >= 2 and len(_words(m.group("what"))) <= 5)))):
            return False                                           # "make the text bigger" is not the bubble-letters design
    else:
        hit = find(link.group(0) if link else m.group("what"))
    if not hit and write and m and available() and re.search(r"\b(?:3d|model|bubble|print(?:able)?)\b", p, re.I) and re.match(r"^(?:make|build|design|create|model|give)\b", p, re.I):
        wanted = re.sub(r"^(?:a |an |the )?(?:3d )?(?:model (?:of )?)?(?:a |an )?", "", m.group("what"), flags=re.I).strip()
        print(f"\n> {command}   (BREPcode bubble: written by a model: {wanted})")
        if st.args.dry_run:
            return True
        zoomer.bubble(f"Designing {wanted}...", "thinking", ttl=90)
        code, got = write(wanted, None, None), {"ok": False, "error": "no code came back"}
        for attempt in range(2):
            if not code:
                break
            got = build_code(code, wanted[:40].title(), stop=_stop(st), tick=_still(zoomer, wanted))
            if got.get("ok") or got.get("stopped") or attempt:
                break
            code = write(wanted, got.get("error", ""), code)
        if not got.get("ok"):
            st.say("Stopped." if got.get("stopped") else f"I couldn't get {wanted} to build: {got.get('error', '')[:100]}", "heard" if got.get("stopped") else "sad"); return True
        if not keep_and_show(st, got, zoomer, command): return True
        st.acted = True; st.say(f"Here is {wanted}, designed just now. Drag it to turn it, or tell me what to change.", "happy")
        return True
    if not hit:
        return False
    if not available():
        if re.search(r"\bin (?:the |a )?bubb(?:le|l)\b", p, re.I) and not st.args.dry_run:
            print(f"\n> {command}   (BREPcode in the bubble: missing {missing()})"); st.say(f"To build it here in the bubble I need {missing()}.", "heard"); return True
        return False                                               # no BREPcode source here: the app or the website takes it, as before
    kind, entry = hit
    what = entry.get("title") or entry.get("id")
    print(f"\n> {command}   (BREPcode bubble: {kind} {entry.get('id') or entry.get('slug')})")
    if st.args.dry_run:
        return True
    zoomer.bubble(f"Building {what}...", "working", ttl=60)
    t0 = time.time(); got = build(kind, entry, stop=_stop(st), tick=_still(zoomer, what))
    if not got.get("ok"):
        st.say("Stopped." if got.get("stopped") else f"{what} didn't build: {got.get('error', '')[:120]}", "heard" if got.get("stopped") else "sad"); return True
    print(f"   built in {time.time() - t0:.1f} s: {got.get('triangles')} triangles, {got.get('size')} mm")
    if not keep_and_show(st, got, zoomer, command): return True
    sz = got.get("size") or []
    st.acted = True
    st.say(f"{got['title']}" + (f", {sz[0]:g} by {sz[1]:g} by {sz[2]:g} millimetres" if len(sz) == 3 else "") + ". Drag it to turn it, or tell me what to change.", "happy")
    return True


def _stop(st):
    """The event "stop" sets while Bubbl is busy, so a build ends when the person says so."""
    return getattr(getattr(st, "listener", None), "stop", None)


def _still(zoomer, what):
    return lambda t: zoomer.bubble(f"Still building {what}... {int(t)} s. Say stop to stop.", "working", ttl=30)


def keep_and_show(st, got, zoomer, asked=""):
    """A model just built: onto the shelf, and up on screen. False (having said why) when it cannot be shown."""
    import brepshelf, brepshine
    look = getattr(st, "brep_look", None) or "plain"
    try: m = brepshelf.new(got, asked=asked, mat=brepshine.mat_for(look), look=look)
    except OSError as e:
        print(f"   (could not keep the model: {e})"); st.last_brep = got; show(st, got, zoomer); return True       # a full disk: still show it
    return show_kept(st, m, zoomer)


def as_built(m):
    """A kept model the way the rest of this file knows one (last_brep)."""
    import brepshelf
    return {"ok": True, "stl": brepshelf.stl_path(m), "code": brepshelf.code_path(m), "title": m["title"], "size": m.get("size") or [], "triangles": m.get("triangles"), "kind": m.get("kind"), "id": m.get("source") or m["id"], "shelf": m["id"], "look": m.get("look")}


def show_kept(st, m, zoomer):
    """Put a kept model on screen. A missing or broken shape is built again from its code. False, having said why, when neither works."""
    import brepshelf, brepshine
    stl = brepshelf.stl_path(m)
    try: brepshine.bubble_file(stl)
    except Exception as e:
        print(f"   (its shape can't be read: {type(e).__name__}: {e}; building it again)")
        try:
            with open(brepshelf.code_path(m), encoding="utf-8") as f: code = f.read()
        except OSError: code = ""
        zoomer.bubble(f"Building {m['title']} again...", "working", ttl=60); got = build_code(code, m["title"], stop=_stop(st), tick=_still(zoomer, m["title"])) if code.strip() else {"ok": False, "error": "its code is gone too"}
        try:
            if got.get("ok"): shutil.copyfile(got["stl"], stl); brepshine.bubble_file(stl)
        except Exception as e2: got = {"ok": False, "error": str(e2)}
        if not got.get("ok"): st.say("Stopped." if got.get("stopped") else f"I found {m['title']}, but it can't be shown: {got.get('error', '')[:100]}", "sad"); return False
    st.brep_model = m; st.last_brep = as_built(m); show(st, st.last_brep, zoomer, look=m.get("look"), mat=m.get("mat")); return True


def restyle(st, p, command, zoomer, last):
    """Said something about how it looks: its colour, its material, how shiny, the hologram. True when it was that."""
    import brepedit, brepshelf, brepshine
    m = brepshelf.load(last.get("shelf")); mat = (m or {}).get("mat") or last.get("mat") or brepshine.mat_for((m or last).get("look") or "plain"); look = (m or last).get("look")
    got = OUR_LOOK.match(p); words = (got.group("look") or got.group("look2") or "") if got else ""; named = look_named(words); new = brepshine.change(p, mat)
    if brepedit._NEW.match(p): return False                         # "make me a gold ring" is a new thing, not this one in gold
    if named:                                                       # the look has to be all of it: "make the base gold" is about a part, "put it by the glass door" about nothing here
        said = {named, *(a for a, n in LOOK_ALIASES.items() if n == named)}; rest = min((re.sub(r"\b" + re.escape(a) + r"\b", " ", " ".join(_words(words.replace("-", " ")))) for a in said if re.search(r"\b" + re.escape(a) + r"\b", " ".join(_words(words.replace("-", " "))))), key=len, default="x")
        if [w for w in rest.split() if w not in ("look", "like", "it", "that", "this", "made", "out", "all", "with", "finish", "material", "color", "colour", "effect", "coat", "filament", "nice", "real", "to", "be")]: named = None
    if not named and p.lower() in LOOKS and p.lower() != "chrome": named = p.lower()               # just its name, with one on screen (Chrome is the browser)
    if named and (new is None or re.search(r"\b" + re.escape(named) + r"\b", p, re.I)):                # a look by its own name beats a word in it: "ruby red" is the look, "red" is the colour
        col, finish = LOOKS[named]; print(f"\n> {command}   (look: {named}, {finish})"); mat, words, look = brepshine.mat_for(named), named.capitalize(), named
    elif new: mat, words, _ = new; print(f"\n> {command}   (look: {words.lower()})")
    else: return False
    if not st.args.dry_run:
        if m: brepshelf.styled(m, mat, look); st.brep_model = m
        show(st, last, zoomer, look=look, mat=mat)
    st.say(f"{words}.", "happy"); return True


def show(st, got, zoomer, look=None, mat=None):
    """Puts a built model in the bubble. got: from build(), build_code() or as_built(). mat: its material (brepshine), or the named look's own."""
    import brepshine
    look = look or getattr(st, "brep_look", None) or "plain"; mat = mat or brepshine.mat_for(look)
    st.brep_look = look if look in LOOKS else "plain"; st.last_brep = {**got, "look": look, "mat": mat}
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(os.path.join(CACHE, "last.json.tmp"), "w", encoding="utf-8") as f:
            json.dump(st.last_brep, f)
        appdir.swap_in(os.path.join(CACHE, "last.json.tmp"), os.path.join(CACHE, "last.json"))
    except (OSError, TypeError):
        pass
    finish = LOOKS.get(look, LOOKS["plain"])[1]; sz = got.get("size") or []
    label = got["title"] + (f": {sz[0]:g} x {sz[1]:g} x {sz[2]:g} mm" if len(sz) == 3 else ""); style = os.path.join(os.path.dirname(got["stl"]), "style.json") if got.get("shelf") else ""
    return zoomer._send({"cmd": "model", "kind": "mesh", "mesh": brepshine.bubble_file(got["stl"]), "label": label, "colour": list(mat.get("color") or (125, 211, 252)), "finish": finish, "id": got.get("shelf") or os.path.basename(got["stl"]),
                         "look": look, "mat": mat, "style": style, "hint": "Drag to turn, scroll to zoom, double-click to spin. Say: open the shine lab", "ttl": 300}, timeout=1.0)


# ------------------------------------------------------------------ a model already made: turn it, change it, pull one back up
def quick(st, plain, command, zoomer, write=None):
    """Asked before anything else in Bubbl gets a look, because "turn it left", "undo" and "make it wider" mean the model
    while one is on screen, and other things when none is. Costs nothing unless the words fit. True when it was ours.
    write: a function that answers cad_writer()'s function, or None without AI."""
    import brepedit as E, brepshelf as shelf
    p = re.sub(r"^(?:(?:ok(?:ay)?|now|then|and|so|please|can you|could you|will you|would you|let'?s|i want you to|bubbl),? )+", "", plain.strip(" .?!"), flags=re.I); p = re.sub(r",? (?:please|now|for me)$", "", p, flags=re.I)
    if not p or len(p) > 240: return False
    # ---- the shelf, with or without one on screen
    if E.OUR_LIST.match(p):
        print(f"\n> {command}   (BREPcode models kept)"); all_ = shelf.everything()
        if not all_: st.say("I haven't made any models yet. Say: make me a phone stand.", "heard"); return True
        st.brep_list = [m["id"] for m in all_[:10]]; line = lambda n, m: f"{n}. {m['title']}, {shelf.when(m['used'])}" + (f", {len(m['changes'])} change{'s' if len(m['changes']) != 1 else ''}" if m["changes"] else "")
        st.say(f"{len(all_)} model{'s' if len(all_) != 1 else ''}. " + ". ".join(line(n, m) for n, m in enumerate(all_[:6], 1)) + ". Say: show me number 2.", "heard"); return True
    m = E.OUR_NTH.match(p)
    if m and getattr(st, "brep_list", None):
        n = int(E._num(m.group("n")) or 0); got = shelf.load(st.brep_list[n - 1]) if 1 <= n <= len(st.brep_list) else None
        if got: return _recall(st, got, command, zoomer)
    m = E.OUR_FORGET.match(p)
    if m and (m.group("w") or m.group("w2")):
        hits = shelf.find(m.group("w") or m.group("w2"))
        if hits:
            print(f"\n> {command}   (BREPcode model off the shelf: {hits[0]['title']})")
            if not st.args.dry_run:
                info = (zoomer.ping() or {}).get("model") or {}; shelf.remove(hits[0]); st.last_brep = None; st.brep_model = None
                if info.get("id") == hits[0]["id"]: zoomer.spot_clear()
            st.say(f"{hits[0]['title']} is off the shelf. Its files are in the removed folder if you want them back.", "heard"); return True
    m = E.OUR_RECALL.match(p)
    if m and E._MINE.search(p) and not re.search(r"\b(?:window|tab|page|email|mail|file|folder|app|song|video|chrome|browser|desktop)\b", p, re.I):
        what = next(w for w in m.group("w1", "w2", "w3", "w4", ) if w) if any(m.group("w1", "w2", "w3", "w4")) else ""; words = shelf._words(re.sub(r"\b(?:up|back|again|on (?:the )?screen)\b", " ", what)); hits = shelf.find(what)
        if hits and (words or re.search(r"\bmodel|one\b", what, re.I) or what.lower() in ("it", "that")) and not (what.lower() in ("it", "that") and time.time() - hits[0]["used"] > 1800):
            if re.search(r"\b(?:previous|other) (?:3d )?model\b", p, re.I) and len(hits) > 1: hits = hits[1:]
            return _recall(st, hits[0], command, zoomer)
        if re.search(r"\bmodel\b", p, re.I) and words and not st.args.dry_run:
            print(f"\n> {command}   (BREPcode models kept: none like that)"); st.say(f"I have no kept model like that. Say: show my models, to hear what there is.", "heard"); return True
    # ---- the one on screen
    turn = E.turn_said(p); looks = E.OUR_LAB.match(p) or E.OUR_LAB_OFF.match(p)
    if not (turn or looks or E.OUR_CLOSE.match(p) or E.OUR_UNDO.match(p) or E.OUR_ORIGINAL.match(p) or E.OUR_ASK_SIZE.match(p) or E.OUR_ASK_DIALS.match(p) or E.needs_ai(p) or E.OUR_BY.match(p) or E.OUR_TO.match(p) or E.OUR_TIMES.match(p) or E.OUR_HOLE.match(p) or E.OUR_BASE.match(p) or E.OUR_RENAME.match(p) or _about_looks(p)):
        return False
    info = zoomer.ping() if not st.args.dry_run else None; info = info if isinstance(info, dict) else {}; up = info.get("model") if info.get("showing") == "model" else None
    if not up:
        return False
    if not st.args.dry_run and not re.search(r"\bbubble\b", p, re.I):          # BREPcode itself is in front, with a model of its own: that is the one meant
        import screen, brepcode
        if screen.window_title(screen.foreground_window() or 0).lower().startswith("brepcode") and brepcode.alive(): return False
    m = shelf.load(up.get("id"))
    if turn:
        print(f"\n> {command}   (the model: {', '.join(f'{k} {v}' for k, v in turn.items())})"); zoomer._send({"cmd": "model", "turn": True, **turn}); zoomer.bubble("", "happy", ttl=10); st.acted = True; return True
    if looks:
        off = bool(E.OUR_LAB_OFF.match(p)); print(f"\n> {command}   (the Shine panel{' away' if off else ''})"); zoomer._send({"cmd": "model", "turn": True, "lab": not off}, timeout=1.5); st.acted = True
        zoomer.bubble("", "happy", ttl=10) if off else st.say("Here's the shine lab. Pick one, or say any look.", "happy"); return True
    if E.OUR_CLOSE.match(p):
        print(f"\n> {command}   (the model put away)"); zoomer.spot_clear(); zoomer.bubble("", "happy", ttl=10); return True
    if m is None: return False
    last = as_built(m); size = m.get("size") or []
    if E.OUR_ASK_SIZE.match(p) and len(size) == 3:
        print(f"\n> {command}   (the model's size)"); st.say(f"{size[0]:g} wide, {size[1]:g} deep and {size[2]:g} tall, in millimeters.", "happy"); return True
    try:
        with open(shelf.code_path(m), encoding="utf-8") as f: code = f.read()
    except OSError: code = ""
    if E.OUR_ASK_DIALS.match(p):
        ds = [d for d in E.dials(code, m.get("dials") or []) if d["note"]][:7]; print(f"\n> {command}   (what can be changed: {len(ds)})")
        st.say("You can change: " + "; ".join(re.sub(r",\s*(?:mm|degrees?)\b.*$|\s*\([^)]*\)", "", d["note"]) for d in ds) + "; or the whole size." if ds else "The whole size, its color and material, or ask me to add something.", "heard"); return True
    if E.OUR_UNDO.match(p) or E.OUR_ORIGINAL.match(p): return _undo(st, m, command, zoomer, everything=bool(E.OUR_ORIGINAL.match(p)))
    r = E.OUR_RENAME.match(p)
    if r and re.match(r"^(?:call|name|rename)\b", p, re.I):
        print(f"\n> {command}   (the model's name: {r.group('t')})"); shelf.rename(m, r.group("t").strip()[:1].upper() + r.group("t").strip()[1:]); show_kept(st, m, zoomer); st.say(f"It's called {m['title']} now.", "happy"); return True
    done = E.size_change(p, code, m.get("dials") or [], size) if code else None
    if done is None and restyle(st, p, command, zoomer, last): return True
    if done is None and code and (E.OUR_HOLE.match(p) or E.OUR_BASE.match(p)):
        try:
            t = read_stl(shelf.stl_path(m)).reshape(-1, 3); done = E.simple_add(p, code, (t.min(0).tolist(), t.max(0).tolist()))
        except Exception as e: print(f"   (its shape can't be measured: {e})")
    if done and done.get("say"): print(f"\n> {command}   (the model: as far as it goes)"); st.say(done["say"], "heard"); return True
    if done: print(f"\n> {command}   (the model: {done['words']})"); return _rebuild(st, m, done["code"], p, done["words"], zoomer)
    if not code or not E.needs_ai(p): return False
    writer = write() if write else None
    if writer is None: print(f"\n> {command}   (the model: needs an AI)"); st.say("That one needs an AI connected. Without one I can change its sizes, add a hole or a base, and change its look.", "heard"); return True
    print(f"\n> {command}   (the model: changed by the connected AI)"); zoomer.bubble("Working out the change...", "thinking", ttl=90); stop = _stop(st)
    want = (f"this change to an existing model called \"{m['title']}\": {p}. Keep everything else about it as it is: the same sizes, the same names and the same slider lines, plus a new slider line for any new size. "
            f"Send the whole new code.\n\nThe model's code now:\n{code}"); new = writer(want, None, None); err = "no code came back"
    for again in (False, True):
        if stop is not None and stop.is_set(): st.say("Stopped. It's as it was.", "heard"); return True
        if not new: break
        got = build_code(new, f"{m['title']} change", stop=stop, tick=_still(zoomer, m["title"]))
        if got.get("ok") or got.get("stopped"): return _settle(st, m, got, new, p, "Done", zoomer)
        err = got.get("error", ""); new = None if again else writer(want, err, new)
    st.say(f"I couldn't get that change to build, so it's as it was: {err[:90]}", "sad"); return True


def _about_looks(p):
    """Could this be about how it looks? A cheap first sift; restyle() decides."""
    import brepshine as S
    return bool(S.OUR_OFF.match(p) or S.OUR_SET.match(p) or S.OUR_ADD.match(p) or S.OUR_MORE.match(p) or S.OUR_COLOUR.match(p) or OUR_LOOK.match(p) or p.lower() in LOOKS or re.search(r"\b(?:pattern|hologram)\b", p, re.I))


def _recall(st, m, command, zoomer):
    import brepshelf as shelf
    print(f"\n> {command}   (BREPcode model kept: {m['title']})")
    if st.args.dry_run: return True
    shelf.used(m)
    if show_kept(st, m, zoomer): st.acted = True; n = len(m["changes"]); st.say(f"Here's {m['title']}, from {shelf.when(m['made'])}" + (f", with your {n} change{'s' if n != 1 else ''}" if n else "") + ".", "happy")
    return True


def _rebuild(st, m, code, asked, words, zoomer):
    zoomer.bubble(f"{words[:1].upper()}{words[1:]}...", "working", ttl=60); return _settle(st, m, build_code(code, f"{m['title']} change", stop=_stop(st), tick=_still(zoomer, m["title"])), code, asked, words, zoomer)


def _settle(st, m, got, code, asked, words, zoomer):
    """A change has been built, or not: keep it and show it, or leave the model as it was and say so."""
    import brepshelf as shelf, brepshine
    if got.get("ok"):
        try: brepshine.bubble_file(got["stl"])                       # it has a surface that can be shown, before the old one is replaced
        except Exception as e: got = {"ok": False, "error": str(e)}
    if not got.get("ok"): st.say("Stopped. It's as it was." if got.get("stopped") else f"That didn't build, so it's as it was: {got.get('error', '')[:100]}", "heard" if got.get("stopped") else "sad"); return True
    try: shelf.changed(m, got, code, asked)
    except OSError as e: st.say(f"I couldn't save that change ({type(e).__name__}), so it's as it was.", "sad"); return True
    if show_kept(st, m, zoomer): st.acted = True; sz = m.get("size") or []; st.say(f"{words[:1].upper()}{words[1:]}." + (f" It's {sz[0]:g} by {sz[1]:g} by {sz[2]:g} now." if len(sz) == 3 else "") + " Say undo to go back.", "happy")
    return True


def _undo(st, m, command, zoomer, everything=False):
    import brepshelf as shelf
    print(f"\n> {command}   (the model: {'back to the start' if everything else 'undo'})")
    if not m["changes"]: st.say("This is how it was first made. There's nothing to undo.", "heard"); return True
    if everything:
        while len(m["changes"]) > 1:                                 # the steps between go; the first one is what is built
            try: os.remove(os.path.join(shelf.folder(m), f"v{len(m['changes'])}.js"))
            except OSError: pass
            m["changes"].pop()
    code = shelf.before(m)
    if not code: st.say("I can't find how it was before that change.", "sad"); return True
    zoomer.bubble("Putting it back...", "working", ttl=60); got = build_code(code, f"{m['title']} change", stop=_stop(st), tick=_still(zoomer, m["title"]))
    if not got.get("ok"): st.say("Stopped." if got.get("stopped") else f"I couldn't put it back: {got.get('error', '')[:100]}", "sad"); return True
    last = shelf.undone(m, got, code)
    if show_kept(st, m, zoomer): st.acted = True; st.say("Back to how it was first made." if everything else f"Undone: {last.get('what', 'the last change')}.", "happy")
    return True
