"""A picture, its BREPcode model and a Blender version of it, matched to each other and shown side by side.

    "show me a picture of a red espresso cup"        (images.py makes it with Gemini, as before)
    "make that picture in Blender"                   or "make what's on my screen in Blender", "turn this screenshot into a
                                                     Blender model", "make a picture of a red mug and build it in Blender"
    "compare them", "open it in Blender", "make the Blender version brushed steel", "update the Blender version", "stop the Blender build"

How a match is made, in order:
  1. The connected AI looks at the picture: what the object is, where in the picture, its parts, colours and rough camera angle.
  2. It writes the BREPcode code, one colour to a part, with a slider for every size. BREPcode's own kernel builds it (brepparts.mjs).
  3. picmatch_fit.py finds the camera, then moves the sliders until the outline and the colour edges sit on the picture. No AI.
     Where that leaves a clear misfit, the AI sees the two side by side and corrects its code, once.
  4. Textures: Gemini makes a flat swatch of up to two materials it can see in the picture; with no Gemini key, a clean patch
     of the picture itself is used where there is one.
  5. Blender, in the background, builds the scene from the BREPcode mesh (picmatch_blender.py) with the same camera. A fixed number of
     quick test renders correct its light and colours against the picture, then one full render is made.
  6. The three go side by side with how close each pair is, measured, not judged by the AI that made them.

Everything is kept in one folder in Documents/Bubbl/Matches: picture, model.js (the BREPcode code), model.stl, scene.blend, textures,
renders, comparison.png and match.json. Changing model.js or the look and asking again redoes only what is needed.

Nothing here waits for ever: every AI call, build and render has a time limit, a stop is noticed within half a second, and a program
that hangs is closed with everything it started.
"""
import appdir
import atexit
import glob
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.expanduser("~"), "Documents", "Bubbl", "Matches")
ON = False                                       # the match is held back for now. True brings it all back: the requests, and its line in "what can you do"
ROUNDS = 3                                       # quick test renders before the full one: a fixed number, so a run always ends
TEXTURES = 2                                     # Gemini pictures at most, for materials, in one run
LIMITS = {"look": 120, "code": 200, "texture": 150, "start": 60, "build": 60, "sizes": 75, "draft": 240, "final": 900, "all": 2700}      # seconds
SIDE = 1100                                      # the long side of the finished render

NO_BLENDER = "Blender isn't on this computer, or I can't find it. It's free at blender.org. Install it, then ask me again."
NO_SOURCE = "This needs the BREPcode source folder on this computer, to build the model without opening the app. Put it beside Bubbl's own folder, or set brepcode_src in Bubbl's settings file."
NO_NODE = "This needs Node to build the BREPcode model. It's free at nodejs.org. Install it, then ask me again."
NO_EYES = "This needs an AI that can look at pictures. Connect Claude, or another model that sees pictures, in Settings under AI and API keys."
NO_PICTURE = "There's no picture yet. Say: show me a picture of a red espresso cup. Or: make what's on my screen in Blender."


class Stopped(Exception):
    """The person said stop."""


class Failed(Exception):
    """Something this needs did not work; the words are fit to say out loud."""


# ------------------------------------------------------------------ nothing waits for ever
def within(fn, secs, stop=lambda: False, what="that"):
    """fn() on a thread of its own, given up on after secs or when told to stop, even when it never comes back."""
    box = queue.Queue()

    def go():
        try:
            box.put((True, fn()))
        except BaseException as e:
            box.put((False, e))
    threading.Thread(target=go, daemon=True).start(); end = time.monotonic() + secs
    while True:
        try:
            ok, got = box.get(timeout=0.2)
            if ok:
                return got
            raise got
        except queue.Empty:
            if stop():
                raise Stopped()
            if time.monotonic() > end:
                raise Failed(f"{what} took longer than {_mins(secs)}, so I gave up on it")


def _mins(secs):
    return f"{int(secs)} seconds" if secs < 90 else f"{round(secs / 60)} minutes"


def _quiet():
    """How a helper program is started: no console window, and in a group of its own so that all of it can be closed."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    return {"start_new_session": True}


_live = set()                                    # helper programs running now: closed with Bubbl, so none is left going by itself


def _start(cmd, **k):
    p = subprocess.Popen(cmd, **_quiet(), **k); _live.add(p); return p


@atexit.register
def _close_all():
    for p in list(_live):
        _kill(p)


def _kill(p):
    """Close a program and whatever it started."""
    _live.discard(p)
    if p.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=15, **_quiet())
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def run(cmd, secs, stop=lambda: False, log=None):
    """A program run to its end: (exit code, last of what it said). It is closed on stop (Stopped) or when its time is up (Failed)."""
    with (open(log, "w+b") if log else tempfile.TemporaryFile()) as f:      # a file, never a pipe: a full pipe is a way to hang
        try:
            p = _start(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
        except OSError as e:
            raise Failed(f"{os.path.basename(str(cmd[0]))} wouldn't start ({type(e).__name__})")
        end = time.monotonic() + secs
        try:
            while p.poll() is None:
                if stop():
                    raise Stopped()
                if time.monotonic() > end:
                    raise Failed(f"{os.path.basename(str(cmd[0]))} took longer than {_mins(secs)}, so I closed it")
                time.sleep(0.15)
        finally:
            _kill(p)
        f.seek(0, 2); f.seek(max(0, f.tell() - 4000)); return p.returncode, f.read().decode("utf-8", "replace")


# ------------------------------------------------------------------ the programs it needs
def _settings():
    import images
    return images._settings()


def blender():
    """The Blender program: Settings (blender_path), then the usual places, the newest first. None when there is none."""
    want = (_settings().get("blender_path") or os.environ.get("BLENDER") or "").strip()
    if want and os.path.isdir(want):
        want = os.path.join(want, "Contents", "MacOS", "Blender") if want.rstrip("/\\").endswith(".app") else os.path.join(want, "blender.exe" if os.name == "nt" else "blender")
    if want and os.path.isfile(want):
        return want
    ver = lambda p: [int(n) for n in re.findall(r"\d+", re.sub(r".*Blender Foundation", "", p))][:3]
    found = []
    if os.name == "nt":
        for base in {os.environ.get("ProgramFiles", ""), os.environ.get("ProgramW6432", ""), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")} - {""}:
            found += glob.glob(os.path.join(base, "Blender Foundation", "Blender*", "blender.exe"))
        found = sorted(found, key=ver, reverse=True) + [p for p in (os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Steam", "steamapps", "common", "Blender", "blender.exe"),) if os.path.isfile(p)]
    elif sys.platform == "darwin":
        for base in ("/Applications", os.path.expanduser("~/Applications")):
            found += sorted(glob.glob(os.path.join(base, "Blender*.app", "Contents", "MacOS", "Blender")), key=ver, reverse=True)
    return found[0] if found else shutil.which("blender")


def commands(exe, script=None):
    """How a program is called: here so that the tests can put a pretend one in its place."""
    return [exe] + ([script] if script else [])


def node():
    import brepbubble
    return brepbubble.node() or next((p for p in ("/opt/homebrew/bin/node", "/usr/local/bin/node") if os.path.isfile(p)), None)      # an app started from the Dock has a short PATH


_flag = {}


def fence(exe, root, folder):
    """Node flags that keep the model's code to reading BREPcode's folder and writing this match's own. An AI wrote that code: it draws a shape
    and has no business anywhere else on this computer. [] where Node is too old to know them."""
    if exe not in _flag:
        try:
            v = [int(x) for x in re.findall(r"\d+", subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout)[:2]]
        except (OSError, subprocess.SubprocessError):
            v = [0, 0]
        _flag[exe] = "--permission" if v >= [23, 5] or (v[:1] == [22] and v >= [22, 13]) else "--experimental-permission" if v[:1] in ([20], [21], [22]) else ""
    if not _flag[exe]:
        return []
    real = os.path.realpath; read = {root, real(root), HERE, real(HERE), os.path.dirname(real(os.path.join(HERE, "brepparts.mjs")))} | {real(os.path.join(root, "node_modules", d)) for d in ("three", "manifold-3d", "brep-io-kernel")}
    return [_flag[exe], *[f"--allow-fs-read={d}" for d in sorted(read)], *[f"--allow-fs-write={d}" for d in sorted({folder, real(folder)})]]


def missing():
    """What stops a match on this computer, in words to say, or ''."""
    import brepbubble
    return NO_SOURCE if not brepbubble.source_root() else NO_NODE if not node() else NO_BLENDER if not blender() else ""


class Builder:
    """BREPcode's kernel, kept running so that a hundred versions of a model can be tried in a minute."""

    def __init__(self, stop=lambda: False, folder=None):
        self.stop, self.folder, self.p, self.n = stop, folder, None, 0

    def _start(self):
        import brepbubble
        root, exe = brepbubble.source_root(), node()
        if not root:
            raise Failed(NO_SOURCE)
        if not exe:
            raise Failed(NO_NODE)
        self.err = tempfile.TemporaryFile(); self.said = queue.Queue()
        try:
            cmd = commands(exe, os.path.join(HERE, "brepparts.mjs")); self.p = _start(cmd[:1] + (fence(exe, root, self.folder) if self.folder and len(cmd) == 2 and cmd[0] == exe else []) + cmd[1:] + [root], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, encoding="utf-8", errors="replace")
        except OSError as e:
            raise Failed(f"Node wouldn't start ({type(e).__name__})")

        def listen(p=self.p, said=self.said):
            for line in p.stdout:
                if line.startswith("@@"):
                    try:
                        said.put(json.loads(line[2:]))
                    except ValueError:
                        pass
            said.put(None)
        threading.Thread(target=listen, daemon=True).start(); self._hear(LIMITS["start"], lambda a: a.get("ready"))

    def _hear(self, secs, right):
        end = time.monotonic() + secs
        while True:
            try:
                a = self.said.get(timeout=0.2)
            except queue.Empty:
                if self.stop():
                    self.close(); raise Stopped()
                if time.monotonic() > end:
                    self.close(); raise Failed(f"BREPcode took longer than {_mins(secs)} to build that")
                continue
            if a is None:
                self.err.seek(0); why = self.err.read().decode("utf-8", "replace").strip().splitlines(); self.close()
                raise Failed("BREPcode's builder stopped" + (f": {next((l for l in why if 'Error' in l), why[-1])[:140]}" if why else ""))
            if right(a):
                return a

    def build(self, code, params=None, out=None, secs=None, rough=False):
        """The answer of brepparts.mjs: {"ok", "parts", "params", "size", ...} or {"ok": False, "error"}."""
        if self.p is None or self.p.poll() is not None:
            self._start()
        self.n += 1; mine = self.n
        try:
            self.p.stdin.write(json.dumps({"id": mine, "code": code, "params": params or {}, "out": out, "rough": rough}) + "\n"); self.p.stdin.flush()
        except OSError:
            self.close(); raise Failed("BREPcode's builder stopped")
        return self._hear(secs or LIMITS["build"], lambda a: a.get("id") == mine)

    def close(self):
        if self.p is not None:
            _kill(self.p)
            for f in (self.p.stdin, self.p.stdout):
                try:
                    f.close()
                except (OSError, ValueError):
                    pass
            self.p = None


# ------------------------------------------------------------------ the AI's part: looking, and writing the code
LOOK = """Look at the attached picture. Someone wants the main object in it rebuilt as a 3D model that matches this picture as closely as possible. Reply with one JSON object and nothing else:
{"name": "a short name for the object, with 'a' or 'an'",
 "shape": "two or three plain sentences: its solid shapes, how they join, and the believable real size of each in millimetres",
 "box": [left, top, right, bottom], "outline": [[x, y], ...],
 "camera": {"az": degrees, "el": degrees, "roll": degrees, "lens": "wide" or "normal" or "long"},
 "parts": [{"name": "cup outside", "color": "#rrggbb", "finish": "matte" or "satin" or "gloss" or "metal" or "glass", "texture": "", "texture_mm": 100}],
 "ground": {"seen": true, "name": "wooden table", "color": "#rrggbb", "texture": "", "texture_mm": 300}, "background": "#rrggbb",
 "unseen": "one short sentence: what this picture does not show, so has to be guessed"}
box and outline are shares of the picture's width and height, 0 to 1. outline is 24 to 40 points round the whole object, in order, everything that belongs to it and nothing else (not its shadow, not the table).
camera: az 0 looks straight at the front, plus is from the object's right-hand side (your right); el 0 is level with it, 90 is straight down; roll is how far the picture is turned, usually 0.
parts: every differently coloured or differently finished piece, at most 8. color is the material's own colour in white light, not brightened or darkened by the light in the picture, and no two parts have the same color. texture: a few words only when a visible pattern matters (wood grain, woven cloth, speckled glaze), else "". texture_mm is how wide a square swatch of it would be in real life."""

BUILD = """Make: {name}. {shape}
Model the object in the attached picture, to be laid over the picture and compared. This is a lookalike, not a print: match its proportions and every shape that shows, printability does not matter.
- The object stands on z = 0, centred on x = 0, y = 0. Its front, the side facing the viewer when the camera is at az 0, faces -y; the viewer's right is +x. The camera is at about az {az}, el {el}.
- Colour each part with colorize("#rrggbb", shape), using exactly these, one part each: {parts}
- Make coloured parts separate shapes joined at the end with union(...), never one colour cut out of another. Put details that show (rims, handles, feet, hollows) in as real shapes.
- Give every size that matters, and every position that is not zero, its own slider line, so that sizes and positions can be fitted to the picture afterwards."""

FIX = """The attached picture has the original on the left and your BREPcode model, from the same camera, on the right. The white line on the left is your model's outline. Correct the code so that the model's shape, proportions and part positions match the original better. Keep the same colours, the same camera side (front faces -y) and the sliders. Send the corrected code, whole.

Your code:
{code}"""


def eyes(st=None, used=None):
    """A function(prompt, pictures, system="", tokens=...) -> text on whichever connected AI can look at pictures, or None. used: a dict the
    tokens are added to. Claude, or any model plugged in through the OpenAI-style address."""
    import brain
    import brainlink
    import freefall as ff
    args = getattr(st, "args", None); cfg = ff.load_settings()
    if getattr(args, "no_llm", False) or not cfg.get("ai", True):
        return None
    used = used if used is not None else {}
    plugged = brainlink.other_brain(cfg, args)

    def count(a, b, model):
        used["in"] = used.get("in", 0) + int(a or 0); used["out"] = used.get("out", 0) + int(b or 0); used["model"] = model; used["calls"] = used.get("calls", 0) + 1
    if plugged:
        url, model, key = plugged

        def ask(prompt, pics, system="", tokens=6000):
            blocks = [brain._image_block(p) for p in pics]
            content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b["source"]["data"]}} for b in blocks if b] + [{"type": "text", "text": prompt}]
            reply, err = brain._post(url, key, {"model": model, "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]}, timeout=LIMITS["code"])
            if not reply:
                raise Failed(f"the connected AI didn't answer ({str(err)[:80]})")
            u = reply.get("usage") or {}; count(u.get("prompt_tokens"), u.get("completion_tokens"), model)
            try:
                return reply["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError):
                return ""
        return ask
    if not (os.environ.get("ANTHROPIC_API_KEY") or (cfg.get("claude_key") and cfg.get("key_ok") is not False)):
        return None
    model = getattr(args, "model", None) or cfg.get("model") or brain.DEFAULT_MODEL

    def ask(prompt, pics, system="", tokens=6000):
        if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"])
        content = [b for b in (brain._image_block(p) for p in pics) if b] + [{"type": "text", "text": prompt}]
        try:
            r = brain.claude(float(LIMITS["code"]), 1).messages.create(model=model, max_tokens=tokens, output_config={"effort": brain.effort()}, messages=[{"role": "user", "content": content}], **({"system": system} if system else {}))
        except Exception as e:
            raise Failed(f"Claude didn't answer ({type(e).__name__})")
        u = getattr(r, "usage", None); count(getattr(u, "input_tokens", 0), getattr(u, "output_tokens", 0), model)
        return "".join(b.text for b in r.content if b.type == "text")
    return ask


def _num(v, d, lo, hi):
    try:
        v = float(v); return min(hi, max(lo, v)) if math.isfinite(v) else d
    except (TypeError, ValueError):
        return d


def read_brief(text):
    """The AI's answer about the picture, made safe: anything missing or odd becomes a sensible default. None when it isn't JSON at all."""
    m = re.search(r"\{.*\}", str(text or ""), re.S)
    try:
        b = json.loads(m.group(0)) if m else None
    except ValueError:
        b = None
    if not isinstance(b, dict):
        return None
    d = lambda k: b[k] if isinstance(b.get(k), dict) else {}
    s = lambda v, n: re.sub(r"\s+", " ", str(v or "")).strip()[:n]
    colour = lambda v, dflt: v.lower() if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else dflt
    pts = [(_num(p[0], 0, 0, 1), _num(p[1], 0, 0, 1)) for p in (b.get("outline") if isinstance(b.get("outline"), list) else []) if isinstance(p, (list, tuple)) and len(p) == 2]
    box = b.get("box") if isinstance(b.get("box"), list) and len(b["box"]) == 4 else None
    if box:
        box = [_num(v, 0, 0, 1) for v in box]; box = box if box[2] - box[0] > 0.02 and box[3] - box[1] > 0.02 else None
    if not box and len(pts) >= 6:
        box = [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
    c = d("camera"); g = d("ground"); parts, seen = [], set()
    for p in (b.get("parts") if isinstance(b.get("parts"), list) else [])[:8]:
        if isinstance(p, dict):
            col = colour(p.get("color"), "#b0b0b0")
            while col in seen:                               # parts are told apart by colour, so no two may share one
                col = f"#{(int(col[1:], 16) ^ 0x000101 * (len(seen) + 1)) & 0xffffff:06x}"
            seen.add(col); parts.append({"name": s(p.get("name"), 40) or f"part {len(parts) + 1}", "color": col, "finish": p.get("finish") if p.get("finish") in FINISH else "satin",
                                         "texture": s(p.get("texture"), 80), "texture_mm": _num(p.get("texture_mm"), 100, 5, 5000)})
    return {"name": s(b.get("name"), 60) or "the object", "shape": s(b.get("shape"), 900), "box": box, "outline": pts if len(pts) >= 6 else [],
            "camera": {"az": _num(c.get("az"), 25, -180, 180), "el": _num(c.get("el"), 20, -20, 90), "roll": _num(c.get("roll"), 0, -45, 45), "persp": {"wide": 0.35, "long": 0.07}.get(c.get("lens"), 0.18)},
            "parts": parts or [{"name": "body", "color": "#b0b0b0", "finish": "satin", "texture": "", "texture_mm": 100}],
            "ground": {"seen": bool(g.get("seen", True)), "name": s(g.get("name"), 40), "color": colour(g.get("color"), "#c8c8c8"), "texture": s(g.get("texture"), 80), "texture_mm": _num(g.get("texture_mm"), 300, 10, 5000)},
            "background": colour(b.get("background"), "#d0d0d0"), "unseen": s(b.get("unseen"), 160)}


def _rules():
    """BREPcode's own rules for an AI, without the part about printing well: a lookalike only has to look right."""
    import brain
    r = brain.CAD_RULES
    return r.split("Keep it simple and solid")[0] + r[r.find("Build exact:"):] if "Keep it simple and solid" in r and "Build exact:" in r else r


def clean_code(text):
    t = str(text or "").strip(); m = re.search(r"```[a-z]*\s*\n(.*?)```", t, re.S); t = (m.group(1) if m else t).strip()
    return t if "return" in t else None


# ------------------------------------------------------------------ looks
FINISH = {"matte": {"rough": 0.75}, "satin": {"rough": 0.42}, "gloss": {"rough": 0.16, "coat": 0.5}, "metal": {"rough": 0.24, "metal": 1.0}, "glass": {"rough": 0.03, "clear": 1.0, "ior": 1.5}}
# BREPcode's Shine looks (brepbubble.LOOKS: a colour and one of these words), said again in Blender's terms
SHINE = {"matte": {"rough": 0.65}, "gloss": {"rough": 0.12, "coat": 0.8}, "metal": {"rough": 0.25, "metal": 1.0}, "clear": {"rough": 0.04, "clear": 0.95, "ior": 1.5}, "silk": {"rough": 0.3, "metal": 0.35},
         "irid": {"rough": 0.15, "metal": 0.6, "film": True, "coat": 0.5}, "holo": {"rough": 0.12, "metal": 0.9, "film": True, "flake": 0.35, "flake_mm": 2.5, "rainbow": True},
         "glitter": {"rough": 0.22, "metal": 0.5, "flake": 0.55, "flake_mm": 0.8, "coat": 0.6}, "rainbow": {"rough": 0.2, "metal": 0.7, "flake": 0.55, "flake_mm": 0.8, "rainbow": True, "coat": 0.6},
         "glow": {"rough": 0.5, "glow": 1.5}, "gradient": {"rough": 0.3, "coat": 0.4}}


def shine(name):
    """A BREPcode look by name as Blender settings, with its colour: ({...}, sRGB or None). ({}, None) for a name nobody knows."""
    import brepbubble
    k = brepbubble.look_named(str(name or "").replace("-", " ")) if name else None
    if not k:
        return {}, None
    rgb, kind = brepbubble.LOOKS[k]
    return dict(SHINE.get(kind, SHINE["matte"])), tuple(v / 255 for v in rgb)


def from_mat(mat):
    """A material from the bubble's Shine panel (the "mat" kept with a model, 0 to 1 each, colour 0 to 255) as Blender settings and a colour."""
    n = lambda k: _num(mat.get(k), 0.0, 0, 1); m = {"rough": _num(mat.get("rough"), 0.5, 0, 1), "metal": n("metal"), "coat": n("coat"), "clear": n("clear"), "glow": 2 * n("glow")}
    if n("silk"):
        m["metal"] = max(m["metal"], 0.35 * n("silk"))
    if n("irid") > 0.2 or n("holo") > 0.2:
        m["film"] = True
    if n("holo") > 0.2:
        m.update(flake=0.35, flake_mm=2.5, rainbow=True)
    f = mat.get("flake")
    if isinstance(f, dict):
        m.update(flake=0.55, flake_mm=1 / _num(f.get("d"), 1.4, 0.2, 10), rainbow=bool(f.get("rainbow")))
    c = mat.get("color"); g = mat.get("grad")
    if isinstance(g, list) and g and not (isinstance(c, (list, tuple)) and len(c) == 3):
        c = g[len(g) // 2]                                   # one colour stands for a gradient: its middle
    rgb = tuple(_num(v, 180, 0, 255) / 255 for v in c) if isinstance(c, (list, tuple)) and len(c) == 3 else None
    return m, rgb


# ------------------------------------------------------------------ one match, start to finish
class Match:
    """One picture being turned into a BREPcode model and a Blender version. note(words) hears each stage; stop() is asked often."""

    def __init__(self, folder, ask=None, stop=lambda: False, note=lambda s: None, gemini=None, look=None, log=print, mat=None):
        self.dir, self.ask, self.note, self.gemini, self.look, self.log, self.mat = folder, ask, note, gemini, look, log, mat
        self.began = time.monotonic(); self._stop = stop; self.calls = {"ai": 0, "gemini": 0, "builds": 0, "renders": 0}; self.warn = []; self.d = {}
        os.makedirs(folder, exist_ok=True); self.b = Builder(self.stop, folder)

    def stop(self):
        if time.monotonic() - self.began > LIMITS["all"]:
            raise Failed(f"the whole job took longer than {_mins(LIMITS['all'])}, so I stopped it")
        return self._stop()

    def at(self, *p):
        return os.path.join(self.dir, *p)

    def check(self):
        if self.stop():
            raise Stopped()

    def _ai(self, *a, secs, what, **k):
        self.check(); self.calls["ai"] += 1
        return within(lambda: self.ask(*a, **k), secs, self.stop, what)

    # ---- 1. the picture
    def take(self, picture):
        from PIL import Image, ImageOps
        try:
            with Image.open(picture) as im:
                im = ImageOps.exif_transpose(im); im.load(); im = im.convert("RGB")
        except (OSError, ValueError):
            raise Failed("that file isn't a picture I can read")
        im.thumbnail((2400, 2400)); im.save(self.at("picture.png")); return self.at("picture.png")

    def see(self, brief=None):
        """What is in the picture, and the picture cut down to it where it is a small thing on a big screen."""
        from PIL import Image
        if brief is None:
            self.note("Looking at the picture")
            brief = read_brief(self._ai(LOOK, [self.at("picture.png")], secs=LIMITS["look"], what="Looking at the picture", tokens=4000))
            if brief is None:                                # words instead of the form: asked once more, then it is a failure
                brief = read_brief(self._ai(LOOK + "\nJSON only.", [self.at("picture.png")], secs=LIMITS["look"], what="Looking at the picture", tokens=4000))
            if brief is None:
                raise Failed("the AI couldn't say what the picture shows")
        with Image.open(self.at("picture.png")) as im:
            im = im.convert("RGB"); w, h = im.size; box = brief["box"]
            if box and (box[2] - box[0]) * (box[3] - box[1]) < 0.22:
                pad = 0.35 * max((box[2] - box[0]) * w, (box[3] - box[1]) * h); l, t, r, b = max(0, box[0] * w - pad), max(0, box[1] * h - pad), min(w, box[2] * w + pad), min(h, box[3] * h + pad)
                if self.d.get("source") != "screen":
                    im.save(self.at("whole picture.png"))      # of a screen, only the object is kept: the rest is the person's own business
                im = im.crop((round(l), round(t), round(r), round(b))); fx = lambda x: min(1, max(0, (x * w - l) / (r - l))); fy = lambda y: min(1, max(0, (y * h - t) / (b - t)))
                if max(im.size) < 700:                       # a small window on the screen: enlarged, so that later steps have something to work with
                    k = 700 / max(im.size); im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
                brief = dict(brief, box=[fx(box[0]), fy(box[1]), fx(box[2]), fy(box[3])], outline=[(fx(x), fy(y)) for x, y in brief["outline"]]); im.save(self.at("picture.png"))
        self.d["brief"] = brief; self.log(f"   (the picture shows: {brief['name']}; {len(brief['parts'])} parts)"); self._picture(); return brief

    def _picture(self):
        import numpy as np
        from PIL import Image
        import picmatch_fit as fit
        with Image.open(self.at("picture.png")) as im:
            self.rgb = np.asarray(im.convert("RGB"), dtype="float64") / 255
        b = self.d["brief"]; self.mask = fit.object_mask(self.rgb, b["box"], b["outline"])
        Image.fromarray(self.mask.astype("uint8") * 255).save(self.at("outline.png"))

    # ---- 2. the BREPcode model
    def _mesh(self, code, params=None, out="mesh.bin", rough=False, by=None):
        import numpy as np
        self.calls["builds"] += 1; a = (by or self.b).build(code, params, self.at(out), rough=rough)
        if not a.get("ok"):
            return a, None, None
        t = np.fromfile(self.at(out), "<f4").reshape(-1, 3, 3).astype("float64")
        return a, t, np.repeat(np.arange(len(a["parts"])), [p["count"] for p in a["parts"]])

    def write(self, code=None):
        """The model's code, from the AI unless it is handed in, and built. A failed build gets one repair."""
        b = self.d["brief"]
        words = BUILD.format(name=b["name"], shape=b["shape"], az=round(b["camera"]["az"]), el=round(b["camera"]["el"]), parts="; ".join(f"{p['name']} {p['color']}" for p in b["parts"]))
        rules = _rules() if self.ask else ""
        if code is None:
            self.note("Writing the BREPcode model"); code = clean_code(self._ai(words, [self.at("picture.png")], secs=LIMITS["code"], what="Writing the model", system=rules))
        self.note("Building the BREPcode model")
        for again in (False, True):
            a, t, p = self._mesh(code) if code else ({"ok": False, "error": "no code came back"}, None, None)
            if a.get("ok"):
                break
            if again or self.ask is None:
                raise Failed(f"the BREPcode model wouldn't build: {str(a.get('error'))[:120]}")
            self.log(f"   (did not build: {str(a.get('error'))[:90]}; one repair)")
            code = clean_code(self._ai(f"{words}\n\nYour last attempt did not build. The kernel said: {str(a.get('error'))[:400]}\n\nThat attempt:\n{code}\n\nSend the corrected code, whole.", [self.at("picture.png")], secs=LIMITS["code"], what="Writing the model", system=rules))
        self.code, self.info, self.tris, self.part = a["code"], a, t, p; self._save_code()

    def _save_code(self):
        with open(self.at("model.js"), "w", encoding="utf-8") as f:
            f.write(self.code)

    # ---- 3. the camera and the sizes
    def line_up(self, correct=True, sliders=True):
        import picmatch_fit as fit
        self.note("Finding the camera angle"); g = self.d["brief"]["camera"]
        self.cam, self.fit = fit.find_camera(self.rgb, self.mask, self.tris, self.part, g, stop=self.stop); self.check(); self.log(f"   (camera: {self.cam.az:.0f} degrees round, {self.cam.el:.0f} up; misfit {self.fit:.3f})")
        if sliders:
            self._sizes()
        if correct and self.ask is not None and self.fit > 0.2:
            self.note("Checking the model against the picture")
            try:
                code = clean_code(self._ai(FIX.format(code=self.code), [self._pair()], secs=LIMITS["code"], what="Correcting the model", system=_rules()))
                a, t, p = self._mesh(code, out="try.bin", rough=True) if code else ({"ok": False}, None, None)
                if a.get("ok"):
                    cam, c = fit.find_camera(self.rgb, self.mask, t, p, {"az": self.cam.az, "el": self.cam.el, "roll": self.cam.roll, "persp": self.cam.persp}, sure=True, stop=self.stop)
                    if c < self.fit * 1.12:                    # near enough to be worth fitting; kept only if it ends up better
                        old = (self.code, self.info, self.tris, self.part, self.cam, self.fit); self.code, self.info, self.tris, self.part, self.cam, self.fit = a["code"], a, t, p, cam, c; self._sizes()
                        if self.fit >= old[5]:
                            self.code, self.info, self.tris, self.part, self.cam, self.fit = old
                        else:
                            self.log(f"   (the AI's correction was kept: misfit {old[5]:.3f} to {self.fit:.3f})")
            except Failed as e:
                self.warn.append(f"the AI's second look didn't work ({e})")      # the first model still stands
        self.check(); a, t, p = self._mesh(self.code)
        if a.get("ok"):
            self.info, self.tris, self.part = a, t, p
        self._save_code(); self.d["unseen_share"] = round(1 - fit.seen_share(self.tris, self.cam), 2)

    def _sizes(self):
        import picmatch_fit as fit
        s = self.info.get("params") or []
        if not s:
            return
        self.note("Fitting the sizes to the picture")

        from concurrent.futures import ThreadPoolExecutor
        team = [self.b] + [Builder(self.stop, self.dir) for _ in range(min(3, max(0, (os.cpu_count() or 2) // 2)))]; free = queue.Queue()
        for b in team:
            free.put(b)

        def one(vals):
            b = free.get()
            try:
                a, t, p = self._mesh(self.code, vals, f"try{team.index(b)}.bin", rough=True, by=b)
            except Failed:
                return None                                  # a size that hangs or breaks the kernel is one that doesn't fit
            finally:
                free.put(b)
            return (t, p) if a.get("ok") and len(a["parts"]) == len(self.info["parts"]) else None
        try:
            with ThreadPoolExecutor(len(team)) as pool:
                new, self.tris, self.part, self.cam, self.fit, _n = fit.fit_sliders(self.rgb, self.mask, lambda many: list(pool.map(one, many)), s, self.tris, self.part, self.cam, self.d["brief"]["camera"], seconds=LIMITS["sizes"], stop=self.stop, note=self.log)
        finally:
            for b in team[1:]:
                b.close()
        self.check()
        if new:
            a = self.b.build(self.code, new); self.code = a.get("code") or self.code; self.log("   (sizes from the picture: " + ", ".join(f"{k} = {v:g}" for k, v in new.items()) + ")")

    def _pair(self):
        """The picture with the model's outline on it beside the model, for the AI's second look."""
        import numpy as np
        from PIL import Image
        import picmatch_fit as fit
        h, w = self.rgb.shape[:2]; k = min(1, 700 / max(w, h)); w, h = round(w * k), round(h * k); img, m = fit.draw_model(self.tris, self.part, self._own_colours(), self.cam, w, h)
        a = np.asarray(Image.fromarray((self.rgb * 255).astype("uint8")).resize((w, h), Image.LANCZOS)).copy(); a[fit._grow(fit._edge(m), 1)] = 255
        Image.fromarray(np.concatenate([a, (img * 255).astype("uint8")], 1)).save(self.at("second look.png")); return self.at("second look.png")

    def _own_colours(self):
        import picmatch_fit as fit
        return [fit.hex_rgb(p.get("color")) for p in self.info["parts"]]

    # ---- 4. materials and textures
    def materials(self):
        """Each part of the mesh as Blender settings: the AI's names and finishes, matched by colour, then any BREPcode look on top."""
        import numpy as np
        import picmatch_fit as fit
        brief = self.d.get("brief") or {"parts": []}; out = []; over, over_rgb = from_mat(self.mat) if self.mat else shine(self.look)
        for p, rgb in zip(self.info["parts"], self._own_colours()):
            near = min(brief["parts"], key=lambda q: float(np.linalg.norm(fit.lab(np.array(fit.hex_rgb(q["color"]))) - fit.lab(np.array(rgb)))), default=None)
            m = {"name": near["name"] if near else p["name"], "start": p["start"], "count": p["count"], "rough": 0.45, **(FINISH[near["finish"]] if near else {}), "srgb": rgb, "words": near["texture"] if near else "", "texture_mm": near["texture_mm"] if near else 100, "fixed": False}
            if p.get("opacity") is not None:
                m.update(FINISH["glass"], clear=1 - p["opacity"])
            if p.get("glow"):
                m["glow"] = 1.5
            own, own_rgb = shine(p.get("finish")); own, own_rgb = (over, over_rgb) if over else (own, own_rgb)
            if own:                                          # a look someone chose in BREPcode wins over what the picture shows, colour and all
                m = {**{k: m[k] for k in ("name", "start", "count", "texture_mm")}, "rough": 0.45, **own, "srgb": (own_rgb or rgb) if (over or p.get("color") is None) else rgb, "words": "", "fixed": True}
            m["color"] = [float(v) for v in fit.to_linear(np.array(m["srgb"]))]; out.append(m)
        return out

    def textures(self, mats, ground):
        """Swatches for the materials that have a pattern: Gemini's, for the ones that show most, else a clean patch of the picture."""
        import numpy as np
        from PIL import Image
        import picmatch_fit as fit
        h, w = self.rgb.shape[:2]; k = min(1, 640 / max(w, h)); vw, vh = round(w * k), round(h * k); small = np.asarray(Image.fromarray((self.rgb * 255).astype("uint8")).resize((vw, vh), Image.LANCZOS)) / 255
        v = fit.views(self.tris, self.part, self.cam, vw, vh); inside = fit.resize_mask(self.mask, vw, vh) & v["mask"]; share = [float((inside & (v["part"] == i)).mean()) for i in range(len(mats))]
        jobs = [(share[i], i, m, m["words"], m["name"]) for i, m in enumerate(mats) if m["words"] and share[i] > 0.004]
        if ground and ground.get("words"):
            jobs.append((float(1 - inside.mean()) * 0.6, -1, ground, ground["words"], ground["name"]))
        jobs.sort(key=lambda j: -j[0]); os.makedirs(self.at("textures"), exist_ok=True)
        for n, (_s, i, m, words, name) in enumerate(jobs):
            self.check(); path, how, mm = None, "", m["texture_mm"]; slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or f"part-{i}"
            if self.gemini and n < TEXTURES:
                self.note(f"Making a {words[:24]} texture"); self.calls["gemini"] += 1
                try:
                    got, why = within(lambda: self.gemini(f"Make a seamless, tileable, flat texture swatch of the {words} of the {name} in the attached picture: same colours, same scale of pattern. Seen straight on, evenly lit, filling the whole "
                                                          "square. No object, no edges, no shadows, no glare, no text.", self.at("picture.png")), LIMITS["texture"], self.stop, "Gemini")
                except Failed as e:
                    got, why = None, str(e)
                if got:
                    path, how = self.at("textures", slug + os.path.splitext(got)[1]), "gemini"; shutil.move(got, path)
                else:
                    self.warn.append(f"no Gemini texture for the {name}: {why}")
            if not path:
                if i < 0:
                    flat, ok, px = fit.ground_view(self.rgb, self.mask, self.cam, m["z"], self.cam.radius * 3.2); sq, side = fit.flat_patch(flat, ok, 50); mm = side * px * 2
                else:
                    face = np.abs(v["normal"] @ self.cam.axes()[2]) > 0.55; sq, side = fit.flat_patch(small, ~fit._grow(~(inside & (v["part"] == i) & face), 2), 36); mm = side * 2 / (self.cam.scale * max(vw, vh))
                if sq is not None:
                    path, how = self.at("textures", slug + ".png"), "picture"; Image.fromarray((sq * 255).astype("uint8")).save(path)
            if path:
                with Image.open(path) as im:
                    im = im.convert("RGB"); im.load(); mean = fit.to_linear(np.asarray(im.resize((64, 64), Image.BOX)) / 255).mean((0, 1))
                m["texture"] = {"path": path, "size_mm": float(mm), "mean": [float(x) for x in mean], "bump": 0.15 if m.get("rough", 0.5) > 0.3 else 0.0, "from": how}

    # ---- 5. Blender
    def _job(self, s, name, size, samples, **more):
        """What picmatch_blender.py is told."""
        keep = lambda m: {x: y for x, y in m.items() if x not in ("srgb", "words", "fixed", "texture_mm")}
        return {"mesh": self.at("mesh.bin"), "parts": [keep(m) for m in s["parts"]], "ground": keep(s["ground"]) if s["ground"] else None, "suns": s["suns"], "ambient": s["ambient"], "background": s["background"],
                "camera": self.cam.blender(), "size": list(size), "samples": samples, "out": self.at(name + ".png"), "mask": self.at(name + " mask.png"), "done": self.at(name + ".done.json"), "gpu": _settings().get("blender_gpu", True),
                "reference": self.at("picture.png") if self.d.get("picture") else None, **more}

    def _blender(self, job, secs):
        """One run of Blender in the background. Its own word that it finished is what counts."""
        exe = blender()
        if not exe:
            raise Failed(NO_BLENDER)
        for f in (job["out"], job.get("mask"), job["done"]):
            if f and os.path.exists(f):
                os.remove(f)
        with open(self.at("job.json"), "w", encoding="utf-8") as f:
            json.dump(job, f, default=float)
        self.check(); self.calls["renders"] += 1
        code, said = run(commands(exe) + ["-b", "--factory-startup", "--python-exit-code", "3", "--python", os.path.join(HERE, "picmatch_blender.py"), "--", self.at("job.json")], secs, self.stop, self.at("blender.log"))
        try:
            with open(job["done"], encoding="utf-8") as f:
                self.d["blender"] = json.load(f)
        except (OSError, ValueError):
            why = next((l.strip() for l in reversed(said.splitlines()) if re.search(r"error|exception", l, re.I)), "")
            raise Failed(f"Blender stopped before it finished (code {code})" + (f": {why[:120]}" if why else ""))

    def _render(self, s, name, side, samples, secs, blend=False):
        import numpy as np
        from PIL import Image
        h, w = self.rgb.shape[:2]; k = side / max(w, h); w, h = max(16, round(w * k)), max(16, round(h * k)); job = self._job(s, name, (w, h), samples, blend=self.at("scene.blend") if blend else None); self._blender(job, secs)
        try:
            with Image.open(job["out"]) as im:
                img = np.asarray(im.convert("RGB"), dtype="float64") / 255
            with Image.open(job["mask"]) as im:
                m = np.asarray(im.convert("RGBA"))[..., 3] > 127
        except OSError:
            raise Failed("Blender's picture couldn't be read")
        return img, m

    def lights(self, s):
        """The light in the picture, shadows and all, from small renders with one light at a time. Left as it was when that doesn't work out."""
        import numpy as np
        import picmatch_fit as fit
        self.note("Finding where the light comes from"); h, w = self.rgb.shape[:2]; k = 230 / max(w, h); w, h = max(16, round(w * k)), max(16, round(h * k)); npy = self.at("lights.npy")
        try:
            plain = lambda m: {**{x: m[x] for x in m if x not in ("coat", "metal", "clear", "film", "flake", "rainbow", "glow")}, "rough": 1.0, "mirror": 0.0}      # chalk: only how the light falls, no reflections
            self._blender(self._job(dict(s, parts=[plain(m) for m in s["parts"]], ground=plain(s["ground"]) if s["ground"] else None), "lights", (w, h), 12, probe=fit.PROBE, lights=npy, out=self.at("lights.exr"), mask=None, blend=None), LIMITS["draft"])
            stack = np.load(npy); v = fit.views(self.tris, self.part, self.cam, w, h); t = np.array(s["suns"][0]["color"]) if s["suns"] else np.ones(3)
            got = fit.mix_lights(self.rgb, self.mask, stack, v, len(s["parts"]), bool(s["ground"]), t)
            if got:
                for m, g in zip(s["parts"] + ([s["ground"]] if s["ground"] else []), got.pop("gains")):
                    if g and not m.get("fixed") and not m.get("metal"):
                        m["color"] = [min(0.92, max(0.003, c * v)) for c, v in zip(m["color"], g)]
                for d in got["suns"]:
                    d["shows"] = fit.glare(v, self.cam, d["dir"]) < 0.05
                s.update(got); self.log(f"   (light: {len(got['suns'])} from " + ", ".join(f"{d['strength']:.2f}" for d in got["suns"]) + f", all round {got['ambient'][1]:.2f})")
        except (Failed, OSError, ValueError) as e:
            self.log(f"   (kept the first guess at the light: {e})")
        finally:
            for f in (npy, self.at("lights.exr")):
                if os.path.exists(f):
                    os.remove(f)
        return s

    def scene(self):
        """The first guess at light, colours and ground."""
        import numpy as np
        import picmatch_fit as fit
        b, mats = self.d["brief"], self.materials(); L = fit.fit_light(self.rgb, self.mask, self.tris, self.part, self.cam, [m["srgb"] for m in mats])
        for m, c in zip(mats, L["colours"]):
            if not m["fixed"] and not m.get("metal"):
                m["color"] = [float(v) for v in c]
        g = None; low = float(self.tris[..., 2].min())
        if b["ground"]["seen"]:
            g = {"name": b["ground"]["name"] or "ground", "color": [float(v) for v in fit.to_linear(np.array(fit.hex_rgb(b["ground"]["color"])))], "rough": 0.55, "z": low, "reach": self.cam.radius * 40, "centre": list(self.cam.centre[:2]), "words": b["ground"]["texture"], "texture_mm": b["ground"]["texture_mm"]}
        for s in L["suns"]:
            s["soft"] = 0.3
        return {"parts": mats, "ground": g, "suns": L["suns"], "ambient": L["ambient"], "background": [float(v) for v in fit.to_linear(np.array(fit.hex_rgb(b["background"])))]}

    def paint(self, scene=None, rounds=ROUNDS):
        """Test renders that correct the light and colours, then the full one. A test render that hangs or fails is tried smaller, once."""
        import copy
        import numpy as np
        from PIL import Image
        import picmatch_fit as fit
        s = scene or self.scene()
        if scene is None:
            self.textures(s["parts"], s["ground"]); s = self.lights(s)
        best, best_s, side, lum = None, s, 480, np.array([0.2126, 0.7152, 0.0722]); hist = []
        for r in range(rounds):
            self.note(f"Blender test {r + 1} of {rounds}")
            try:
                img, m = self._render(s, "test", side, 24 if side > 300 else 8, LIMITS["draft"])
            except Failed:
                if side <= 300 or not blender():
                    raise
                side = 260; img, m = self._render(s, "test", side, 8, LIMITS["draft"])
            c = fit.compare(self.rgb, self.mask, img, m); hist.append(c); self.log(f"   (test {r + 1}: {c['match']} of 100; shape {c['shape']}%, colour off by {c['colour']})")
            if best is None or c["match"] > best["match"]:
                best, best_s = c, copy.deepcopy(s)
            if r == rounds - 1:
                break
            v = fit.views(self.tris, self.part, self.cam, img.shape[1], img.shape[0]); ratio = fit.part_ratios(self.rgb, self.mask, img, v, len(s["parts"])); s = copy.deepcopy(s); size = [int((v["part"] == i).sum()) for i in range(len(ratio))]
            use = [i for i, q in enumerate(ratio) if q and not s["parts"][i]["fixed"] and not s["parts"][i].get("metal")] or [i for i, q in enumerate(ratio) if q]
            g = float(np.exp(np.average([math.log(max(1e-3, float(np.array(ratio[i]) @ lum))) for i in use], weights=[size[i] for i in use]))) if use else 1.0; g = min(2.5, max(0.4, g)) ** 0.85
            for q in s["suns"]:
                q["strength"] *= g
            s["ambient"] = [min(4.0, a * g) for a in s["ambient"]]
            for i, q in enumerate(ratio):                     # what is left once the light is right is the part's own colour
                p = s["parts"][i]
                if q and not p["fixed"]:
                    k = 0.35 if p.get("metal") else 0.75; p["color"] = [min(0.92, max(0.003, a * min(2.2, max(0.45, b / g)) ** k)) for a, b in zip(p["color"], q)]
            if s["ground"]:
                small = lambda a: fit.to_linear(np.asarray(Image.fromarray((a * 255).astype("uint8")).resize((img.shape[1], img.shape[0]), Image.LANCZOS)) / 255); out = ~fit._grow(m | fit.resize_mask(self.mask, img.shape[1], img.shape[0]), 6)
                if out.sum() > 200:
                    q = (np.median(small(self.rgb)[out], 0) + 0.004) / (np.median(small(img)[out], 0) + 0.004); s["ground"]["color"] = [min(0.92, max(0.003, a * min(2.5, max(0.4, b / g)) ** 0.8)) for a, b in zip(s["ground"]["color"], q)]
        self.note("Rendering in Blender"); draft = side; side = min(SIDE, max(self.rgb.shape[:2]) if max(self.rgb.shape[:2]) > 700 else SIDE)
        try:
            img, m = self._render(best_s, "blender", side, 128, LIMITS["final"], blend=True)
        except Failed as e:                                  # the full one failed but the tests worked: a smaller one is better than none
            self.warn.append(f"the full-size render didn't finish ({e}), so this one is smaller"); img, m = self._render(best_s, "blender", draft, 24, LIMITS["draft"], blend=True)
        self.d["scene"] = best_s; self.d["rounds"] = hist; self.img, self.img_mask = img, m
        for f in glob.glob(self.at("test*")) + glob.glob(self.at("*.done.json")) + glob.glob(self.at("try*.bin")):
            if os.path.exists(f):
                os.remove(f)

    # ---- 6. side by side
    def sheet(self, blender_ok=True):
        import numpy as np
        from PIL import Image
        import picmatch_fit as fit
        h, w = self.rgb.shape[:2]; k = 640 / max(w, h); W, H = round(w * k), round(h * k); model, mm = fit.draw_model(self.tris, self.part, self._own_colours(), self.cam, W, H); Image.fromarray((model * 255).astype("uint8")).save(self.at("brepcode.png"))
        pic = np.asarray(Image.fromarray((self.rgb * 255).astype("uint8")).resize((W, H), Image.LANCZOS)) / 255; pm = fit.resize_mask(self.mask, W, H); sc = {"picture and BREPcode": fit.compare(pic, pm, model, mm, colour=False)}; panels = [("The picture", pic, ""), ("BREPcode model", model, "")]
        if blender_ok:
            r = np.asarray(Image.fromarray((self.img * 255).astype("uint8")).resize((W, H), Image.LANCZOS)) / 255; rm = fit.resize_mask(self.img_mask, W, H)
            sc["picture and Blender"] = fit.compare(pic, pm, r, rm); sc["BREPcode and Blender"] = fit.compare(model, mm, r, rm, colour=False); panels.append(("Blender version", r, ""))
        self.d["scores"] = sc; draw_sheet(self.at("comparison.png"), panels, sc, self.d.get("unseen_share"), (self.d.get("brief") or {}).get("unseen", "")); return self.at("comparison.png")

    def save(self, **more):
        self.d.update(more); b = self.d.get("brief") or {}
        d = {"version": 1, "title": more.get("title") or self.d.get("title") or re.sub(r"^(?:an?|the) ", "", b.get("name", "model")).strip().capitalize(), "made": self.d.get("made") or time.strftime("%Y-%m-%d %H:%M:%S"),
             "files": {k: f for k, f in (("picture", "picture.png"), ("code", "model.js"), ("stl", "model.stl"), ("mesh", "mesh.bin"), ("blend", "scene.blend"), ("brepcode_render", "brepcode.png"), ("blender_render", "blender.png"), ("comparison", "comparison.png")) if os.path.exists(self.at(f))},
             "parts": [{k: p.get(k) for k in ("color", "finish", "opacity", "glow", "start", "count")} for p in self.info["parts"]], "sliders": self.info.get("params"), "size_mm": self.info.get("size"), "camera": self.cam.asdict() if getattr(self, "cam", None) else None,
             "look": self.look, "mat": self.mat, "calls": self.calls, "notes": self.warn, **{k: self.d[k] for k in ("brief", "scene", "scores", "rounds", "unseen_share", "blender", "source", "seconds", "shelf") if k in self.d}}
        tmp = self.at("match.json.part")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, default=float)
        appdir.swap_in(tmp, self.at("match.json")); return d

    def stl(self):
        import numpy as np
        import picmatch_fit as fit
        n, _ = fit.face_normals(self.tris); rec = np.zeros(len(self.tris), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])); rec["n"], rec["v"] = n, self.tris
        with open(self.at("model.stl"), "wb") as f:
            f.write(b"BREPcode model, through Bubbl".ljust(80, b" ") + len(rec).to_bytes(4, "little") + rec.tobytes())


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size)
    except TypeError:                                         # an older Pillow: its one small font
        return ImageFont.load_default()


def draw_sheet(path, panels, scores, unseen=None, unseen_words=""):
    """The side-by-side picture: each version under its name, then how close each pair is."""
    import textwrap
    from PIL import Image, ImageDraw
    g = 18; H, W = panels[0][1].shape[:2]; n = len(panels); lines = []
    for pair, c in scores.items():
        t = f"{pair[0].upper()}{pair[1:]}: outlines overlap {c['shape']:.0f}%"
        lines.append(t + (f", colours differ by {c['colour']:.0f} (under 5 is hard to see), overall {c['match']:.0f} out of 100" if c.get("colour") is not None else ""))
    if unseen is not None:
        lines.append(f"The picture shows about {100 - unseen * 100:.0f}% of the model's surface. The rest is a guess." + (f" {unseen_words}" if unseen_words else ""))
    full = n * W + (n + 1) * g; f, big = _font(19), _font(24); lines = [x for l in lines for x in textwrap.wrap(l, max(30, int(full / 9.6)))]
    im = Image.new("RGB", (full, H + 52 + g + 28 * len(lines) + g), (24, 26, 32)); d = ImageDraw.Draw(im)
    for i, (name, a, _s) in enumerate(panels):
        x = g + i * (W + g); d.text((x, 13), name, font=big, fill=(240, 243, 250)); im.paste(Image.fromarray((a * 255).round().astype("uint8")), (x, 52))
    for i, l in enumerate(lines):
        d.text((g, 52 + H + g + 28 * i), l, font=f, fill=(196, 204, 220))
    im.save(path)


def make(picture, ask=None, brief=None, code=None, stop=lambda: False, note=lambda s: None, gemini=None, look=None, folder=None, log=print, source="picture", rounds=ROUNDS):
    """The whole run. brief and code stand in for the AI when given (someone wrote them, or a test). Returns match.json's contents with
    "folder", "sheet" and "ok"; raises Stopped or Failed. When only Blender fails, the picture and the BREPcode model are still compared and
    saved, "ok" is False and "why" says what happened."""
    name = time.strftime("%Y-%m-%d %H.%M.%S"); folder = folder or os.path.join(OUT, name); t0 = time.monotonic(); m = Match(folder, ask, stop, note, gemini, look, log); m.d["source"] = source; keep = False
    try:
        m.take(picture); m.d["picture"] = True
        m.see(read_brief(json.dumps(brief)) if brief else None); m.write(code); m.line_up(correct=code is None); keep = True; m.stl(); why = ""
        try:
            m.paint(rounds=rounds)
        except Failed as e:
            why = str(e)
        sheet = m.sheet(blender_ok=not why); m.d["seconds"] = round(time.monotonic() - t0)
        return {**m.save(), "folder": folder, "sheet": sheet, "ok": not why, "why": why}
    except Stopped:
        if keep and getattr(m, "cam", None):
            m.save()                                          # stopped while rendering: the fitted model is kept, "update the Blender version" goes on from it
        raise
    finally:
        m.b.close()
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)         # nothing worth keeping yet


def _from_shelf(folder, d):
    """Where Bubbl keeps the models it made (brepshelf), this one may have been changed there since, in the bubble: its new code is
    brought over, and a material picked since is the answer. None when there is nothing newer."""
    try:
        import brepshelf
        k = brepshelf.load(d.get("shelf"))
        if not k:
            return None
        with open(brepshelf.code_path(k), encoding="utf-8") as f:
            code = f.read()
        here = os.path.join(folder, "model.js")
        if k.get("changes") and os.path.getmtime(brepshelf.code_path(k)) > os.path.getmtime(here):
            with open(here, "w", encoding="utf-8") as f:
                f.write(code)
        return k["mat"] if isinstance(k.get("mat"), dict) and (k.get("look") or "plain") != "plain" and float(k.get("styled") or 0) > os.path.getmtime(os.path.join(folder, "match.json")) else None
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        return None


def _to_shelf(got, asked):
    """The matched model onto that same shelf, so it can be asked for by name, turned and changed in the bubble. The shelf's id, or None."""
    try:
        import brepshelf
        k = brepshelf.new(got, asked=asked); k["blender"] = os.path.dirname(got["code"]); brepshelf.save(k); path = os.path.join(k["blender"], "match.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["shelf"] = k["id"]
        with open(path + ".part", "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(path + ".part", path); return k["id"]
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        return None


def redo(folder, look=None, mat=None, stop=lambda: False, note=lambda s: None, gemini=None, log=print):
    """The Blender version again from what is saved: after model.js was changed, with another look, or after a stop. No AI. The camera stays."""
    import picmatch_fit as fit
    with open(os.path.join(folder, "match.json"), encoding="utf-8") as f:
        old = json.load(f)
    if look is None and mat is None:
        mat = _from_shelf(folder, old)
    restyle = look is not None or mat is not None
    t0 = time.monotonic(); m = Match(folder, None, stop, note, gemini, look if restyle else old.get("look"), log, mat if restyle else old.get("mat"))
    m.d.update({k: old[k] for k in ("brief", "made", "source", "title", "unseen_share", "shelf") if old.get(k) is not None})
    try:
        with open(m.at("model.js"), encoding="utf-8") as f:
            m.code = f.read()
        note("Building the BREPcode model"); a, m.tris, m.part = m._mesh(m.code)
        if not a.get("ok"):
            raise Failed(f"the BREPcode model wouldn't build: {str(a.get('error'))[:120]}")
        m.info = a; m.cam = fit.Camera(**old["camera"]); m.stl(); why = ""
        if not os.path.exists(m.at("picture.png")):
            return _alone(m, t0)
        m.d["picture"] = True; m._picture()
        same = old.get("scene") and not restyle and [p.get("color") for p in a["parts"]] == [p.get("color") for p in old.get("parts", [])] and [p.get("finish") for p in a["parts"]] == [p.get("finish") for p in old.get("parts", [])]
        s = None
        if same:                                              # the same parts in another shape: the light and materials found before still hold
            s = old["scene"]
            for p, q in zip(s["parts"], a["parts"]):
                p.update(start=q["start"], count=q["count"])
            if s.get("ground"):
                s["ground"]["z"] = float(m.tris[..., 2].min())
        elif old.get("scene") and restyle:           # another look: the light stays, the parts change
            s = dict(old["scene"], parts=m.materials())
        try:
            m.paint(s, rounds=1 if s else ROUNDS)
        except Failed as e:
            why = str(e)
        sheet = m.sheet(blender_ok=not why); m.d["seconds"] = round(time.monotonic() - t0)
        return {**m.save(), "folder": folder, "sheet": sheet, "ok": not why, "why": why}
    finally:
        m.b.close()


def _alone(m, t0):
    """A BREPcode model in Blender with no picture to match: its own colours and looks, from a pleasant angle, in plain studio light."""
    import numpy as np
    m.rgb = np.full((720, 960, 3), 0.8); mats = m.materials(); low = float(m.tris[..., 2].min())
    s = {"parts": mats, "ground": {"name": "ground", "color": [0.55] * 3, "rough": 0.6, "z": low, "reach": m.cam.radius * 60, "centre": list(m.cam.centre[:2])}, "ambient": [0.45] * 3, "background": [0.6, 0.63, 0.68],
         "suns": [{"dir": [-0.5, -0.55, 0.75], "strength": 0.6, "color": [1, 0.97, 0.92], "soft": 0.35}, {"dir": [0.8, -0.2, 0.5], "strength": 0.15, "color": [0.9, 0.95, 1], "soft": 0.6}]}
    m.note("Rendering in Blender"); m._render(s, "blender", 960, 96, LIMITS["final"], blend=True); m.d["scene"] = s; m.d["seconds"] = round(time.monotonic() - t0)
    for f in glob.glob(m.at("*.done.json")):
        os.remove(f)
    return {**m.save(), "folder": m.dir, "sheet": m.at("blender.png"), "ok": True, "why": ""}


def from_model(code, title="Model", look=None, mat=None, stop=lambda: False, note=lambda s: None, folder=None, log=print):
    """A BREPcode model straight to Blender."""
    import picmatch_fit as fit
    folder = folder or os.path.join(OUT, time.strftime("%Y-%m-%d %H.%M.%S")); t0 = time.monotonic(); m = Match(folder, None, stop, note, None, look, log, mat); m.d["title"] = title; m.d["source"] = "model"; ok = False
    try:
        note("Building the BREPcode model"); a, m.tris, m.part = m._mesh(code)
        if not a.get("ok"):
            raise Failed(f"the BREPcode model wouldn't build: {str(a.get('error'))[:120]}")
        m.info, m.code = a, a["code"]; m._save_code(); m.stl(); p = m.tris.reshape(-1, 3); lo, hi = p.min(0), p.max(0); r = float(np_norm(hi - lo)) / 2 or 1.0
        m.cam = fit.Camera(32, 24, 0, 0.3 / r, 0.16, 0, 0, (lo + hi) / 2, r).framed(p, (-0.32, -0.25, 0.32, 0.25)); got = _alone(m, t0); ok = True; return got
    finally:
        m.b.close()
        if not ok:
            shutil.rmtree(folder, ignore_errors=True)


def np_norm(v):
    import numpy as np
    return np.linalg.norm(v)


def latest(max_age=None):
    """The newest match on this computer, or None."""
    found = [f for f in glob.glob(os.path.join(OUT, "*", "match.json")) if max_age is None or time.time() - os.path.getmtime(f) < max_age]
    return os.path.dirname(max(found, key=os.path.getmtime)) if found else None


# ------------------------------------------------------------------ spoken requests
_PRE = r"^(?:(?:can you|could you|please|now|okay|ok|and|then|so)[, ]+)*"
_PIC = r"(?:(?:that|this|the|my|last|latest) )*(?:picture|image|photo|drawing|render)"
_SCREEN = r"(?:what(?:ever)?(?:'s| is)? (?:is )?(?:on|showing on) (?:my |the )?(?:screen|desktop|monitor)|(?:my|the|this) (?:screen|window|desktop)|what(?:ever)? (?:i'?m|i am|we'?re|we are) looking at|the thing on (?:my |the )?screen)"
_SHOT = r"(?:(?:that|this|the|my|last|latest) )*screen ?shot"
_COPIED = r"(?:the |that |this |my )?(?:picture|image|photo|file) i (?:just )?copied"
_MODEL = r"(?:(?:that|this|the|my|last) )*(?:brep ?code |3d )?(?:model|design|part)"
_WHAT = rf"(?P<what>{_COPIED}|{_SHOT}|{_SCREEN}|{_PIC}|{_MODEL}|it|that|this)"
OUR_MATCH = re.compile(_PRE + r"(?:(?:make|build|model|recreate|rebuild|remake|copy|match|render|put|do|turn|convert|bring|take) (?:me )?" + _WHAT + r" (?:in|into|to|with|using|as)(?: an?| the)? blender(?: (?:model|version|scene|file|render|one))?"
                       r"|(?:make|build|create|do|give)(?: me)?(?: an?| the)? blender (?:model|version|scene|copy|render)(?: (?:of|from|out of|based on) " + _WHAT.replace("what>", "what2>") + r")?)$", re.I)
OUR_BOTH = re.compile(_PRE + r"(?P<pic>(?:make|create|generate|show|draw)(?: me)?(?: an?)? (?:picture|image|photo) of .+?),?(?: and)?(?: then)? (?:make|build|model|recreate|turn|put|do) (?:it|that) (?:in|into|as)(?: a)? blender(?: (?:model|version))?$", re.I)
OUR_COMPARE = re.compile(_PRE + r"(?:compare (?:them|it|all three|the three|all 3|the 3|the versions|these)(?: side by side)?(?: with the picture)?|show(?: me)? (?:the|that) comparison|show(?: me)? (?:them|all three|the three|all 3) side by side|how close (?:is|was) (?:it|the blender (?:version|model|one)))$", re.I)
OUR_OPEN = re.compile(_PRE + r"(?:open|show|load|edit)(?: me)? (?:(?:it|that|this|the (?:model|scene|match)) in blender|the blender (?:version|file|scene|model|one))(?: in blender)?$", re.I)
OUR_RELOOK = re.compile(_PRE + r"(?:make|turn|paint|change|show)(?: me)? the blender (?:version|model|one|scene)(?: in| to| into| with)?(?: an?)? (?P<look>.+)$", re.I)
OUR_UPDATE = re.compile(_PRE + r"(?:update|redo|refresh|finish|rebuild|re-?render) the blender (?:version|model|render|scene|one)$", re.I)
OUR_STOP = re.compile(_PRE + r"(?:stop|cancel|quit|end) (?:the |that )?(?:blender|match|matching|render|rendering)(?: (?:build|version|model|job|match|render|one))?$", re.I)


def wanted(plain):
    """Is this one of ours? Its kind, or ''. Pure words: no files are read."""
    p = plain.strip(" .!?")
    for kind, rx in (("stop", OUR_STOP), ("both", OUR_BOTH), ("open", OUR_OPEN), ("update", OUR_UPDATE), ("match", OUR_MATCH), ("look", OUR_RELOOK), ("compare", OUR_COMPARE)):
        if rx.match(p):
            return kind
    return ""


def source_of(words):
    """'screen', 'shot', 'copied', 'picture', 'model' or 'that' (whatever was last made)."""
    w = (words or "").strip()
    for name, rx in (("copied", _COPIED), ("shot", _SHOT), ("screen", _SCREEN), ("picture", _PIC), ("model", _MODEL)):
        if re.fullmatch(rx, w, re.I):
            return name
    return "that"


def grab_screen():
    """What is on the screen, as a file. images.py knows which monitor the mouse is on; where it can't say, the main one."""
    import images
    got = images.grab_screen()
    if got:
        return got
    try:
        from PIL import ImageGrab
        return images.save_ref(ImageGrab.grab().convert("RGB"), "screen")
    except Exception as e:
        print(f"   (screen grab failed: {type(e).__name__}: {e})"); return ""


def last_screenshot():
    import extras
    import images
    files = [f for pat in ("*.png", "*.jpg") for f in glob.glob(os.path.join(extras.shot_dir(), pat))]
    return images.clipboard_picture() or (max(files, key=os.path.getmtime) if files else "")


def gemini_maker(save=None):
    """A function(words, picture) -> (path, why) making one Gemini picture, or None without a key. The person's own last picture stays the last one."""
    import images
    if not images.ready():
        return None

    def one(words, picture):
        was = dict(images.last)
        try:
            return images.generate(words, refs=[picture], save=save, timeout=float(LIMITS["texture"]))
        finally:
            images.last.clear(); images.last.update(was)
    return one


busy = {"on": False, "stop": None}


_JUST_IT = re.compile(_PRE + r"(?:put|do|bring|take|copy) (?:me )?(?:it|that|this) (?:in|into|to|with|using|as)(?: the)? blender$", re.I)      # "put it in Blender" is a paste, like into any other app


def off_words():
    import brepbubble
    return "I can't make Blender models." + (" I can make a BREPcode one. Say: use that picture to make a model in BREPcode." if brepbubble.available() else "")


def handle(st, plain, command, zoomer):
    """True when it was one of these. The long part runs on a thread of its own, so Bubbl goes on listening."""
    p = plain.strip(" .!?"); kind = wanted(p)
    if not kind:
        return False
    if not ON:                                                # said plainly, so no AI goes off and tries it; everything else is an ordinary request again
        if kind not in ("match", "both") or _JUST_IT.match(p):
            return False
        print(f"\n> {command}   (Blender match: {kind}) (switched off)"); st.say(off_words(), "heard"); return True
    if kind == "stop":
        if not busy["on"]:
            return False
        print(f"\n> {command}   (stop the Blender match)"); busy["stop"].set(); st.say("Stopping it.", "heard"); return True
    last = latest(6 * 3600 if kind == "compare" else None)
    if kind in ("compare", "open", "update", "look") and not last:
        if kind == "compare":
            return False                                      # "compare them" with nothing of ours to compare is someone else's request
        print(f"\n> {command}   (Blender match: none yet)"); st.say(NO_PICTURE, "heard"); return True
    print(f"\n> {command}   (Blender match: {kind})")
    if st.args.dry_run:
        return True
    if kind == "compare":
        sheet = next((f for f in (os.path.join(last, "comparison.png"), os.path.join(last, "blender.png")) if os.path.exists(f)), "")
        _show(st, zoomer, sheet, "Side by side"); st.acted = True; st.say(verdict(last) or "Here they are.", "happy"); return True
    if kind == "open":
        f, exe = os.path.join(last, "scene.blend"), blender()
        if not exe or not os.path.exists(f):
            st.say(NO_BLENDER if not exe else "There's no Blender file for that one yet. Say: update the Blender version.", "sad"); return True
        try:
            subprocess.Popen([exe, f], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **({} if os.name == "nt" else {"start_new_session": True}))
        except OSError as e:
            st.say(f"Blender wouldn't start ({type(e).__name__}).", "sad"); return True
        st.acted = True; st.say("Opening it in Blender. The camera is where the picture was taken from.", "happy"); return True
    if busy["on"]:
        st.say("I'm still working on the last one. Say stop the Blender build to drop it.", "heard"); return True
    why = missing()
    if why:
        st.say(why, "sad"); return True
    if kind == "look":
        import brepbubble
        look = brepbubble.look_named(OUR_RELOOK.match(p).group("look"))
        if not look:
            st.say("I don't know that look. Try brushed steel, gold, clear coat, rainbow foil or oak.", "heard"); return True
        return _go(st, zoomer, lambda **k: redo(last, look=look, **k), f"Doing it in {look}.")
    if kind == "update":
        return _go(st, zoomer, lambda **k: redo(last, **k), "Updating the Blender version.")
    return _begin(st, p, kind, zoomer)


def _begin(st, p, kind, zoomer):
    """A new match: find the picture, say what it will use, then go."""
    import freefall as ff
    import images
    m = OUR_MATCH.match(p) if kind == "match" else None; src = "make" if kind == "both" else source_of(m.group("what") or m.group("what2")); pic = ""
    model = getattr(st, "last_brep", None) or {}
    if src == "that":
        src = "picture" if images.latest() else "model" if model.get("code") else "picture"
    if src == "model":
        f = model.get("code") or ""
        if not os.path.exists(f):
            st.say("There's no BREPcode model yet. Say: make me a phone stand in a bubble. Then ask again.", "heard"); return True
        with open(f, encoding="utf-8") as h:
            code = h.read()
        look = model.get("look") or getattr(st, "brep_look", None); mat = model.get("mat") if isinstance(model.get("mat"), dict) else None
        return _go(st, zoomer, lambda **k: from_model(code, model.get("title") or "Model", *((None, None) if look in (None, "plain") else (look, mat)), **k), "Making it in Blender.", shelf=model.get("shelf"))
    if src == "screen":
        pic = grab_screen()                                   # before the bubble says anything, so it is the screen as you saw it
        if not pic:
            st.say("I couldn't take a picture of the screen.", "sad"); return True
    elif src == "shot":
        pic = last_screenshot()
    elif src == "copied":
        pic = images.clipboard_picture()
    elif src == "picture":
        pic = images.latest()
    if src == "make" and not images.ready():
        zoomer.panel("settings", "pictures"); st.say("Making pictures needs a Google Gemini key. I opened Settings: paste it under AI and API keys, Google Gemini API key.", "heard"); return True
    if src != "make" and not (pic and os.path.exists(pic)):
        st.say({"shot": "I can't find a screenshot. Take one, or copy one, then ask again.", "copied": "Copy a picture first, then ask again."}.get(src, NO_PICTURE), "heard"); return True
    used = {}; ask = eyes(st, used)
    if ask is None:
        st.say(NO_EYES, "heard"); return True
    maker = gemini_maker(ff.save_settings); pics = (1 if src == "make" else 0) + (TEXTURES if maker else 0)
    cost = "This uses 2 to 5 AI requests" + (f" and up to {pics} Gemini picture{'s' if pics != 1 else ''}" if pics else "")
    if ff.load_settings().get("ai_spend", "free") == "ask":
        if not st.confirm(f"{cost}, charged to your own keys"):
            st.say("Okay, I left it.", "heard"); return True
    else:
        print(f"   (spending freely: {cost})"); zoomer.tag(cost + " on your own keys", ttl=10)

    def work(stop, note):
        path = pic
        if src == "make":
            note("Making the picture"); words = OUR_BOTH.match(p).group("pic")
            path, why = within(lambda: images.generate(words, save=ff.save_settings), 200, stop, "Gemini")
            if not path:
                raise Failed(f"I couldn't make the picture: {why}")
            _show(st, zoomer, path, words)
        try:
            return make(path, ask, stop=stop, note=note, gemini=maker, source=src)
        finally:
            if used.get("in"):
                ff.add_usage(used)
            if src == "screen":
                try:
                    os.remove(pic)                            # a picture of the screen is never left lying about; the match keeps its own copy of the object
                except OSError:
                    pass
    return _go(st, zoomer, work, "Working on it. This takes a few minutes, so keep going; I'll tell you when it's ready.")


def _show(st, zoomer, path, prompt, note=""):
    if path and os.path.exists(path):
        zoomer.media("show", "picture", path, prompt=prompt, note=note)


def verdict(folder):
    """How the match came out, in a sentence or two to say."""
    try:
        with open(os.path.join(folder, "match.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return ""
    c = (d.get("scores") or {}).get("picture and Blender")
    if not c:
        c = (d.get("scores") or {}).get("picture and BREPcode")
        return f"The BREPcode model's outline covers {c['shape']:.0f}% of the picture's. There's no Blender version yet." if c else ""
    un = d.get("unseen_share")
    return f"The Blender version matches the picture {c['match']:.0f} out of 100 from this angle." + (f" About {un * 100:.0f}% of it isn't in the picture, so that part is a guess." if un and un > 0.2 else "")


def _go(st, zoomer, work, words, shelf=None):
    """work(stop=, note=) on its own thread, with the bubble saying which stage it is at, and an end to it whatever happens."""
    words_said = str(getattr(st, "_last_routed", "") or ""); ev = threading.Event(); busy.update(on=True, stop=ev); li = getattr(st, "listener", None); t0 = time.monotonic()

    def stop():
        # "Stop" on its own means this, when Bubbl isn't in the middle of something else
        return ev.is_set() or bool(li and time.monotonic() - t0 > 3 and li.stop.is_set() and not li.busy.is_set())

    def note(s):
        print(f"   ({s})")
        if not li or not li.busy.is_set():
            zoomer.bubble(s, "thinking", ttl=max(90, 5 + LIMITS["draft"]))

    def go():
        try:
            got = work(stop=stop, note=note); _show(st, zoomer, got["sheet"], got["title"], f"Made in {_mins(max(1, time.monotonic() - t0))}")
            st.last_match = got["folder"]; st.last_brep = {"ok": True, "stl": os.path.join(got["folder"], "model.stl"), "title": got["title"], "size": got.get("size_mm"), "triangles": sum(p["count"] for p in got["parts"]), "ms": 0, "params": [], "code": os.path.join(got["folder"], "model.js"), "kind": "written", "id": got["title"]}
            shelf_ = shelf or got.get("shelf") or _to_shelf(st.last_brep, words_said)
            if shelf_:
                st.last_brep["shelf"] = shelf_
            if got["ok"]:
                st.say((verdict(got["folder"]) or "It's ready.") + " Say open it in Blender, or compare them.", "happy")
            else:
                st.say(f"The BREPcode model is ready, but not the Blender version: {got['why']}.", "sad")
        except Stopped:
            st.say("Stopped.", "heard")
        except Failed as e:
            w = str(e); st.say(w if w.startswith(("This needs", "Blender isn't", "I couldn't")) else f"That didn't work: {w}.", "sad")
        except Exception as e:
            print(f"   (Blender match failed: {type(e).__name__}: {e})"); st.say("That didn't work. The details are in the log.", "sad")
        finally:
            busy.update(on=False, stop=None)
    st.acted = True; st.say(words, "happy"); threading.Thread(target=go, daemon=True, name="picmatch").start()
    return True


if __name__ == "__main__":                       # python picmatch.py picture.png brief.json model.js [folder]: a run with no AI at all, for trying it out
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(2)
    with open(sys.argv[2], encoding="utf-8") as f_, open(sys.argv[3], encoding="utf-8") as c_:
        got_ = make(sys.argv[1], brief=json.load(f_), code=c_.read(), note=lambda s: print("*", s), folder=sys.argv[4] if len(sys.argv) > 4 else None)
    print(json.dumps({k: got_[k] for k in ("ok", "why", "scores", "unseen_share", "calls", "notes", "seconds", "sheet")}, indent=1))
