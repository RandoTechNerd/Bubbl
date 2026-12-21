"""BREPcode in a bubble: a real BREPcode model, built on this PC by BREPcode's own kernel and shown turning in Bubbl's
bubble, without opening the BREPcode app.

Three ways in:
  - the catalogue: 234 tested designs ("make me a phone stand", "show me a coat hook 80 long")
  - BREPcode links: models saved at brepcode.com/m/<name> ("show me the jet engine", "brepcode.com/m/hinged-coat-hook")
  - looks: "make it rainbow glitter", "show it in brushed steel" restyle what is turning

It needs a BREPcode source folder (Settings > brepcode_src, else the newest BrepScript folder beside Bubbl) and Node.
Without them, the BREPcode app or brepcode.com takes the request instead, as before.
"""
import glob
import json
import os
from platforms import P
import re
import shutil
import subprocess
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
    found = [d for pat in ("BrepScript", "BrepScript-wt/*", "BREPcode", "brepcode") for d in glob.glob(os.path.join(up, pat)) if ok(d)]
    return max(found, key=lambda d: os.path.getmtime(os.path.join(d, "src", "catalog", "index.js"))) if found else None


def node():
    return shutil.which("node") or (r"C:\Program Files\nodejs\node.exe" if os.path.exists(r"C:\Program Files\nodejs\node.exe") else None)


def available():
    return bool(source_root() and node())


def _run(*args, timeout=90):
    root = source_root()
    out = subprocess.run([node(), os.path.join(HERE, "brepbuild.mjs"), root, *args], capture_output=True, text=True, timeout=timeout,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))   # Windows: no console window
    line = (out.stdout or "").strip().splitlines()[-1:] or ['{"ok": false, "error": "no answer"}']
    try:
        return json.loads(line[0])
    except ValueError:
        return {"ok": False, "error": (out.stderr or out.stdout or "")[-300:]}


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
                _cat = json.load(f); return _cat
    except OSError:
        pass
    if not available():
        _cat = []; return _cat
    got = _run("catalog", timeout=60)
    _cat = got.get("families") or []
    if _cat:
        os.makedirs(CACHE, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_cat, f)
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


def build(kind, entry, params=None):
    """Build it. Returns {"ok", "stl", "title", "size", "triangles", "ms", "code"} or {"ok": False, "error"}."""
    import urllib.parse  # noqa: F401  (used by _fetch_link)
    os.makedirs(CACHE, exist_ok=True)
    if kind == "family":
        key = entry["id"] + ("-" + "-".join(f"{k}{v}" for k, v in sorted((params or {}).items())) if params else "")
        stl = os.path.join(CACHE, re.sub(r"[^\w.-]+", "_", key) + ".stl")
        if os.path.exists(stl) and os.path.exists(stl + ".json") and not params:
            with open(stl + ".json", encoding="utf-8") as f:
                return json.load(f)
        got = _run("family", entry["id"], stl, *[f"{k}={v}" for k, v in (params or {}).items()])
        title = entry["title"]
    else:
        stl = os.path.join(CACHE, "link-" + re.sub(r"[^\w.-]+", "_", entry["slug"]) + ".stl")
        if os.path.exists(stl) and os.path.exists(stl + ".json") and time.time() - os.path.getmtime(stl) < 7 * 86400:
            with open(stl + ".json", encoding="utf-8") as f:
                return json.load(f)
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
        got = _run("code", src, stl, timeout=180)
        title = entry.get("title") or name
    if not got.get("ok"):
        return {"ok": False, "error": str(got.get("error", "it did not build"))[:200]}
    out = {"ok": True, "stl": stl, "title": title, "size": got.get("size"), "triangles": got.get("triangles"), "ms": got.get("ms"),
           "params": got.get("params") or [], "code": stl[:-4] + ".js", "kind": kind, "id": entry.get("id") or entry.get("slug")}
    with open(stl + ".json", "w", encoding="utf-8") as f:
        json.dump(out, f)
    return out


def build_code(code, title):
    """Build code someone (or a model) wrote. Same answer as build()."""
    os.makedirs(CACHE, exist_ok=True)
    stl = os.path.join(CACHE, "written-" + re.sub(r"[^\w.-]+", "_", title.lower())[:40] + ".stl")
    with open(stl[:-4] + ".js", "w", encoding="utf-8") as f:
        f.write(code)
    got = _run("code", stl[:-4] + ".js", stl, timeout=120)
    if not got.get("ok"):
        return {"ok": False, "error": str(got.get("error", "it did not build"))[:300]}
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
    last = getattr(st, "last_brep", None)
    if last is None:                                               # Bubbl restarted (or reloaded its source) since: the last one shown
        try:
            path = os.path.join(CACHE, "last.json")
            if time.time() - os.path.getmtime(path) < 1800:
                with open(path, encoding="utf-8") as f:
                    last = json.load(f)
                if not os.path.exists(last.get("stl", "")): last = None
        except (OSError, ValueError):
            last = None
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
            if brepcode.alive() and code:
                brepcode.call("set_code", code=code, name=last["title"]); brepcode.call("fit", timeout=10)
            elif last["kind"] == "link":
                webbrowser.open(f"https://brepcode.com/m/{last['id']}")
            else:
                webbrowser.open("https://brepcode.com/?ask=" + urllib.parse.quote(last["title"]))
        st.acted = True; st.say(f"Opening {last['title']} in BREPcode.", "happy")
        return True
    m = OUR_LOOK.match(p)
    if last and m:
        look = look_named(m.group("look") or m.group("look2") or "")
        if look:
            col, finish = LOOKS[look]
            print(f"\n> {command}   (look: {look}, {finish})")
            if not st.args.dry_run:
                show(st, last, zoomer, look=look)
            st.say(f"{look.capitalize()}.", "happy")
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
            got = build_code(code, wanted[:40].title())
            if got.get("ok") or attempt:
                break
            code = write(wanted, got.get("error", ""), code)
        if not got.get("ok"):
            st.say(f"I couldn't get {wanted} to build: {got.get('error', '')[:100]}", "sad"); return True
        st.last_brep = got; show(st, got, zoomer); st.acted = True
        st.say(f"Here is {wanted}, designed just now. Say a look, save it as an STL, or open it in BREPcode.", "happy")
        return True
    if not hit:
        return False
    if not available():
        return False                                               # no BREPcode source here: the app or the website takes it, as before
    kind, entry = hit
    what = entry.get("title") or entry.get("id")
    print(f"\n> {command}   (BREPcode bubble: {kind} {entry.get('id') or entry.get('slug')})")
    if st.args.dry_run:
        return True
    zoomer.bubble(f"Building {what}...", "working", ttl=60)
    t0 = time.time(); got = build(kind, entry)
    if not got.get("ok"):
        st.say(f"{what} didn't build: {got.get('error', '')[:120]}", "sad"); return True
    print(f"   built in {time.time() - t0:.1f} s: {got.get('triangles')} triangles, {got.get('size')} mm")
    st.last_brep = got
    show(st, got, zoomer)
    sz = got.get("size") or []
    st.acted = True
    st.say(f"{got['title']}" + (f", {sz[0]:g} by {sz[1]:g} by {sz[2]:g} millimetres" if len(sz) == 3 else "") + ". Say a look like rainbow glitter, save it as an STL, or open it in BREPcode.", "happy")
    return True


def show(st, got, zoomer, look=None):
    look = look or getattr(st, "brep_look", None) or "plain"
    st.brep_look = look; st.last_brep = got
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(os.path.join(CACHE, "last.json"), "w", encoding="utf-8") as f:
            json.dump({**got, "look": look}, f)
    except OSError:
        pass
    col, finish = LOOKS.get(look, LOOKS["plain"])
    sz = got.get("size") or []
    label = got["title"] + (f": {sz[0]:g} x {sz[1]:g} x {sz[2]:g} mm" if len(sz) == 3 else "")
    zoomer._send({"cmd": "model", "kind": "mesh", "mesh": bubble_mesh(got["stl"]), "label": label, "colour": list(col), "finish": finish,
                  "hint": f"{look.title()} look. Say: save it as an STL, or open it in BREPcode", "ttl": 180}, timeout=1.0)
