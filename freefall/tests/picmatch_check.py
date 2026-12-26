"""A picture matched in BREPcode and Blender (picmatch.py), without BREPcode, Blender, an AI or Gemini: small pretend programs and a
pretend service stand in for all four, including ones that hang, crash and never answer. Nothing is spent and nothing real is opened.
Run: python tests\\picmatch_check.py          add --real to also use the real BREPcode source and Blender on this computer (a minute or two)"""
import io, json, os, socket, subprocess, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
for k_ in ("GEMINI_API_KEY", "GOOGLE_API_KEY"): os.environ.pop(k_, None)      # no Gemini key unless a check gives one (run_all.py sets a stand-in key for the other checks)
import numpy as np
from PIL import Image
import images, picmatch as pm, picmatch_fit as fit
pm.ON = True                 # the match itself is what is checked here, switched on or not (switched off: picmatch_off_check.py)

fails = total = 0
def check(name, ok, detail=""):
    global fails, total
    total += 1; fails += 0 if ok else 1; print(("PASS " if ok else "FAIL ") + name + (f"   [{detail}]" if detail and not ok else ""), flush=True)
def raises(kind, fn):
    t = time.monotonic()
    try: fn()
    except kind as e: return str(e) or kind.__name__, time.monotonic() - t
    except BaseException as e: return f"!! {type(e).__name__}: {e}", 0
    return "", time.monotonic() - t

TMP = tempfile.mkdtemp(prefix="bubbl_match_"); pm.OUT = os.path.join(TMP, "Matches"); images.OUT = os.path.join(TMP, "Pictures"); images.REF_DIR = os.path.join(TMP, "refs")
settings = {}; images._settings = lambda: dict(settings)
quiet = dict(log=lambda *a: None, note=lambda s: None)

# ---- what is said
yes = {"make that picture in blender": "picture", "turn this picture into a blender model": "picture", "make what's on my screen in blender": "screen", "recreate what we're looking at in blender": "screen", "turn my screen into a blender scene": "screen",
       "make that screenshot in blender": "shot", "make a blender version of that": "that", "make it in blender": "that", "build the picture i copied in blender": "copied", "make a blender model of my last screenshot": "shot", "make the brepcode model in blender": "model"}
def src(p):
    m = pm.OUR_MATCH.match(p); return pm.source_of(m.group("what") or m.group("what2")) if m else None
bad = {p: src(p) for p, s in yes.items() if src(p) != s}; check("phrases: what to match, and from where", not bad, str(bad))
kinds = {"make a picture of a red mug and build it in blender": "both", "show me a picture of a brass lamp and then make it in blender": "both", "compare them": "compare", "show me all three side by side": "compare", "how close is it": "compare",
         "open it in blender": "open", "open the blender version": "open", "make the blender version brushed steel": "look", "update the blender version": "update", "stop the blender build": "stop", "cancel the render": "stop"}
bad = {p: pm.wanted(p) for p, k in kinds.items() if pm.wanted(p) != k}; check("phrases: compare, open, looks, update, stop", not bad, str(bad))
no = ["open blender", "make me a phone stand", "make a picture of a blender", "turn it into a watercolour", "compare these two files", "stop", "make it bigger", "show me the blender manual", "close blender", "turn this picture into brepcode", "make it night time", "copy that", "put it on my calendar"]
bad = [p for p in no if pm.wanted(p)]; check("phrases: everything else is left alone", not bad, str(bad))

# ---- the AI's answer about a picture, however badly it comes back
b = pm.read_brief('Sure! {"name": "a mug", "parts": [{"name": "body", "color": "#ff0000", "finish": "gloss"}, {"name": "rim", "color": "#ff0000", "finish": "shiny?"}], "camera": {"az": "x", "el": 400}, "box": [0.9, 0, 0.1, 1]}')
check("a half-right answer is made safe", b and b["camera"]["az"] == 25 and b["camera"]["el"] == 90 and b["parts"][1]["finish"] == "satin" and b["parts"][0]["color"] != b["parts"][1]["color"] and b["box"] is None, str(b))
check("words instead of the form are not taken for one", pm.read_brief("I see a mug.") is None and pm.read_brief("{broken") is None and pm.read_brief(None) is None and pm.read_brief('{"name": 3, "parts": "none", "camera": [], "ground": 1}')["parts"][0]["name"] == "body")
check("code is taken out of its fences", pm.clean_code("Here:\n```js\nreturn cube(1);\n```\nDone") == "return cube(1);" and pm.clean_code("no code") is None and pm.clean_code(None) is None)

# ---- the measuring: a made-up object seen by a known camera
def box(c, s):
    v = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * s + c
    return v[np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])]
def thing(h=40.0):
    a, b_, c = box([0, 0, h / 2], [60, 40, h]), box([18, 0, h + 8], [16, 16, 16]), box([-20, -22, 12], [10, 8, 24]); return np.concatenate([a, b_, c]), np.repeat([0, 1, 2], 12)
T, P = thing(); COL = [(0.75, 0.2, 0.12), (0.15, 0.3, 0.75), (0.9, 0.8, 0.2)]
lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0); true = fit.Camera(28, 24, 0, 0.0062, 0.22, 0.03, -0.02, (lo + hi) / 2, np.linalg.norm(hi - lo) / 2)
pic, truth = fit.draw_model(T, P, COL, true, 480, 360, back=(0.55, 0.6, 0.5)); PIC = os.path.join(TMP, "thing.png"); Image.fromarray((pic * 255).round().astype("uint8")).save(PIC)
yy, xx = np.nonzero(truth); BOX = [xx.min() / 480, yy.min() / 360, xx.max() / 480, yy.max() / 360]
n_, _a = fit.face_normals(T); check("the pretend object faces outwards", (n_ * (T.mean(1) - np.repeat([[0, 0, 20], [18, 0, 48], [-20, -22, 12]], 12, 0))).sum(1).min() > 0)
got = fit.object_mask(pic, BOX); check("finds the object in the picture from a box", (got & truth).sum() / (got | truth).sum() > 0.95, f"{(got & truth).sum() / (got | truth).sum():.3f}")
got = fit.object_mask(np.full((90, 120, 3), 0.5), None); check("a blank picture doesn't break it", got.shape == (90, 120) and got.any())
t0 = time.monotonic(); cam, c = fit.find_camera(pic, truth, T, P, {"az": 5, "el": 40}); check("finds the camera from a guess 23 degrees out", abs(cam.az - 28) < 2 and abs(cam.el - 24) < 2 and abs(cam.persp - 0.22) < 0.08, f"{cam.az:.1f} {cam.el:.1f} {cam.persp:.2f} misfit {c:.3f} in {time.monotonic() - t0:.0f} s")
new, t2, p2, cam2, c2, n = fit.fit_sliders(pic, truth, lambda many: [thing(v["h"]) for v in many], [{"name": "h", "value": 30.0, "min": 10, "step": 0.5, "max": 90}], *thing(30.0), true, note=lambda s: None, seconds=30)
check("moves a slider to the size in the picture", abs(new.get("h", 30) - 40) <= 2.5, f"{new} after {n} builds")
new = fit.fit_sliders(pic, truth, lambda many: [None for v in many], [{"name": "h", "value": 30.0, "min": 10, "step": 0.5, "max": 90}], *thing(30.0), true, note=lambda s: None, seconds=10)[0]; check("sizes that never build change nothing", new == {})
same = fit.compare(pic, truth, pic, truth); off = fit.compare(pic, truth, np.roll(pic, 60, 1), np.roll(truth, 60, 1)); dull = fit.compare(pic, truth, pic * 0.6, truth)
check("the score: the same picture is 100, a moved one and a darker one are less", same["match"] > 99 and off["match"] < 75 and dull["shape"] > 99 and dull["match"] < 95, str((same, off, dull)))
check("nothing at all in the other picture scores nothing", fit.compare(pic, truth, pic, np.zeros_like(truth))["match"] == 0)
s = fit.seen_share(T, true); check("says how much of the shape the picture shows", 0.3 < s < 0.7, f"{s:.2f}")
L = fit.fit_light(pic, truth, T, P, true, COL); check("works out light and colours without going wild", len(L["suns"]) <= 3 and all(0 <= v <= 1 for c in L["colours"] for v in c) and np.isfinite(L["ambient"]).all(), str(L)[:200])
sq, side = fit.flat_patch(pic, ~truth, 20); check("a texture out of the picture tiles", sq is not None and np.allclose(sq[:, 0], sq[:, -1], atol=0.02) and np.allclose(sq[0], sq[-1], atol=0.02))
check("no clean patch, no texture", fit.flat_patch(pic, np.zeros_like(truth))[0] is None)

# ---- nothing waits for ever
why, t = raises(pm.Failed, lambda: pm.within(lambda: time.sleep(60), 0.6, what="Gemini")); check(f"a call that never answers is given up on ({why})", "gave up" in why and t < 2)
flag = threading.Event(); threading.Timer(0.5, flag.set).start(); why, t = raises(pm.Stopped, lambda: pm.within(lambda: time.sleep(60), 50, flag.is_set)); check("stop is noticed while waiting for a call", why == "Stopped" and t < 1.5, f"{why} {t:.1f}")
sleeper = os.path.join(TMP, "sleeper.py"); open(sleeper, "w").write("import subprocess, sys, time\np = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\nopen(sys.argv[1], 'w').write(str(p.pid))\nprint('x' * 300000, flush=True)\ntime.sleep(120)\n")
def gone(pidfile):
    pid = int(open(pidfile).read())
    for _ in range(30):
        if os.name == "nt":
            if str(pid) not in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout: return True
        else:
            try:
                os.kill(pid, 0)
                if open(f"/proc/{pid}/stat").read().split()[2] == "Z": return True       # ended, only not yet swept up
            except (OSError, IndexError): return True
        time.sleep(0.1)
    return False
f1, f2 = os.path.join(TMP, "p1"), os.path.join(TMP, "p2")
why, t = raises(pm.Failed, lambda: pm.run([sys.executable, sleeper, f1], 2.0)); check("a program that hangs is closed when its time is up, with what it started", "closed it" in why and t < 6 and gone(f1), f"{why} {t:.1f}")
flag = threading.Event(); threading.Timer(1.5, flag.set).start(); why, t = raises(pm.Stopped, lambda: pm.run([sys.executable, sleeper, f2], 60, flag.is_set)); check("stop closes a running program, with what it started", why == "Stopped" and t < 5 and gone(f2), f"{why} {t:.1f}")
why, _ = raises(pm.Failed, lambda: pm.run([os.path.join(TMP, "not there")], 5)); check(f"a program that isn't there is said plainly ({why})", "wouldn't start" in why)

# ---- pretend BREPcode and Blender, each able to misbehave
builder = os.path.join(TMP, "builder.py"); open(builder, "w").write('''
import json, sys, time, re, os
sys.path.insert(0, %r)
print("@@" + json.dumps({"ready": True}), flush=True)
import numpy as np
def box(c, s):
    v = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * s + c
    return v[np.array([[0,1,3],[0,3,2],[4,6,7],[4,7,5],[0,4,5],[0,5,1],[2,3,7],[2,7,6],[0,2,6],[0,6,4],[1,5,7],[1,7,3]])]
for line in sys.stdin:
    q = json.loads(line); code = q["code"]
    if "HANG" in code: time.sleep(120)
    if "CRASH" in code: sys.stderr.write("Error: the kernel fell over\\n"); sys.exit(3)
    if "BROKEN" in code: print("@@" + json.dumps({"id": q["id"], "ok": False, "error": "wobble is not defined"}), flush=True); continue
    h = float((q.get("params") or {}).get("h", re.search(r"h = ([\\d.]+)", code).group(1))); code = re.sub(r"h = [\\d.]+", "h = %%g" %% h, code)
    t = np.concatenate([box([0, 0, h / 2], [60, 40, h]), box([18, 0, h + 8], [16, 16, 16]), box([-20, -22, 12], [10, 8, 24])]).astype("<f4")
    if q.get("out"): t.tofile(q["out"])
    print("chatter from a model"); print("@@" + json.dumps({"id": q["id"], "ok": True, "code": code, "triangles": 36, "size": [60, 40, h], "params": [{"name": "h", "value": h, "min": 10, "step": 0.5, "max": 90, "note": ""}],
        "parts": [{"name": "p", "color": c, "finish": None, "opacity": None, "glow": None, "start": 12 * i, "count": 12} for i, c in enumerate(["#bf331f", "#264dbf", "#e6cc33"])]}), flush=True)
''' % os.path.dirname(HERE))
fake = os.path.join(TMP, "fake_blender.py"); open(fake, "w").write('''
import json, sys, time, os
from PIL import Image
how = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "how")).read(); a = sys.argv; job = json.load(open(a[a.index("--") + 1]))
if how == "hang" or (how == "hang once" and job["size"][0] > 300): time.sleep(120)
if how == "crash": print("Error: out of memory"); sys.exit(11)
if how == "half": open(job["out"], "wb").write(b"not a picture"); sys.exit(0)
if how == "no full" and job["samples"] > 100: sys.exit(1)
if job.get("probe"):
    import numpy as np
    w, h = job["size"]; np.save(job["lights"], np.full((len(job["probe"]), h, w, 3), 0.2, "float16")); json.dump({"ok": True}, open(job["done"], "w")); sys.exit(0)
im = Image.open(job["reference"] or job["out"]).convert("RGB").resize(job["size"]) if job["reference"] else Image.new("RGB", job["size"], (90, 90, 90)); im.save(job["out"])
m = Image.new("RGBA", job["size"], (0, 0, 0, 0)); o = os.path.join(os.path.dirname(job["mesh"]), "outline.png")
if os.path.exists(o): m.putalpha(Image.open(o).convert("L").resize(job["size"]))
m.save(job["mask"]); job["blend"] and open(job["blend"], "w").write("blend"); json.dump({"ok": True, "secs": 1, "device": "CPU", "blender": "pretend"}, open(job["done"], "w"))
''')
def how(x): open(os.path.join(TMP, "how"), "w").write(x)
import brepbubble
brepbubble.CACHE = os.path.join(TMP, "brep")                         # never the person's own models
real = (brepbubble.source_root, pm.node, pm.blender, pm.commands); brepbubble.source_root = lambda: TMP; pm.node = lambda: "node"; pm.blender = lambda: "blender"
pm.commands = lambda exe, script=None: [sys.executable, "-u", builder if exe == "node" else fake]
BRIEF = {"name": "a toy block", "shape": "blocks", "box": BOX, "camera": {"az": 20, "el": 28, "lens": "normal"}, "parts": [{"name": "body", "color": "#bf331f", "finish": "matte"}, {"name": "cap", "color": "#264dbf", "finish": "matte", "texture": "speckled glaze"}, {"name": "post", "color": "#e6cc33"}],
         "ground": {"seen": True, "name": "cloth", "color": "#8c9980", "texture": "woven cloth", "texture_mm": 80}, "unseen": "The back is hidden."}
CODE = "// a toy\nconst h = 36; // [10:0.5:90] height\nreturn cube(h);"
asked = []
def ai(prompt, pics, system="", tokens=0):
    asked.append((prompt, list(pics))); return json.dumps(BRIEF) if prompt.startswith("Look at") else "```js\n" + CODE + "\n```"
real_rules = pm._rules; pm._rules = lambda: "rules"
how("ok"); r = pm.make(PIC, ai, folder=os.path.join(pm.OUT, "one"), **quiet); D = r["folder"]
check("a whole run: picture, BREPcode, Blender, side by side", r["ok"] and all(os.path.exists(os.path.join(D, f)) for f in ("picture.png", "model.js", "model.stl", "scene.blend", "brepcode.png", "blender.png", "comparison.png", "match.json")), str(r.get("why")))
check("the comparison has all three pairs", set(r["scores"]) == {"picture and BREPcode", "picture and Blender", "BREPcode and Blender"} and r["scores"]["picture and BREPcode"]["shape"] > 90, str(r["scores"]))
check(f"a run asks the AI a fixed, small number of times and renders a fixed number of times ({r['calls']})", 2 <= r["calls"]["ai"] <= 5 and r["calls"]["renders"] == pm.ROUNDS + 2 and r["calls"]["gemini"] == 0)
check("the size came from the picture and is in the code", abs(float(open(os.path.join(D, "model.js")).read().split("h = ")[1].split(";")[0]) - 40) <= 3)
check("nothing half-made is left behind", not [f for f in os.listdir(D) if f.startswith(("test", "try")) or f.endswith((".part", ".done.json"))], str(os.listdir(D)))
check("what was found is said in a sentence", "out of 100" in pm.verdict(D) and pm.latest() == D, pm.verdict(D))
real_fit = fit.find_camera, fit.fit_sliders; quick_fit = (lambda *a, **k: (true, 0.05)), (lambda rgb, mask, build, sliders, t, p, cam, *a, **k: ({"h": 40.0}, *build([{"h": 40.0}])[0], cam, 0.05, 1))
fit.find_camera, fit.fit_sliders = quick_fit                       # the fitting is checked above; from here on it is the running that is
def tex(w, p):
    path = os.path.join(TMP, "swatch.png"); Image.new("RGB", (64, 64), (120, 130, 110)).save(path); return path, ""
r = pm.make(PIC, ai, gemini=tex, folder=os.path.join(pm.OUT, "two"), **quiet); used = [m["texture"]["from"] for m in r["scene"]["parts"] + [r["scene"]["ground"]] if m.get("texture")]
check("Gemini's textures are used, two at most, and marked as Gemini's", r["calls"]["gemini"] == 2 and used == ["gemini", "gemini"], f"{r['calls']} {used}")
pm.LIMITS["texture"] = 1; t = time.monotonic(); r = pm.make(PIC, ai, gemini=lambda w, p: time.sleep(90), folder=os.path.join(pm.OUT, "three"), **quiet)
check("Gemini never answering: carries on with the picture's own texture, and says so", r["ok"] and any("Gemini took longer" in n for n in r["notes"]) and all(m["texture"]["from"] == "picture" for m in r["scene"]["parts"] + [r["scene"]["ground"]] if m.get("texture")) and time.monotonic() - t < 60, str(r["notes"]))
pm.LIMITS["texture"] = 150
how("crash"); r = pm.make(PIC, ai, folder=os.path.join(pm.OUT, "four"), **quiet); check(f"Blender crashing: the BREPcode model is kept and compared ({r['why']})", not r["ok"] and "out of memory" in r["why"] and os.path.exists(r["sheet"]) and set(r["scores"]) == {"picture and BREPcode"} and "no Blender version yet" in pm.verdict(r["folder"]))
how("ok"); r = pm.redo(r["folder"], **quiet); check("and the Blender version is made later from what was kept", r["ok"] and "picture and Blender" in r["scores"])
how("half"); r = pm.make(PIC, ai, folder=os.path.join(pm.OUT, "five"), **quiet); check("Blender ending without finishing is a failure, not a picture", not r["ok"] and "before it finished" in r["why"], r["why"])
how("hang"); pm.LIMITS["draft"] = 2; t = time.monotonic(); r = pm.make(PIC, ai, folder=os.path.join(pm.OUT, "six"), **quiet); check(f"Blender hanging: closed, tried once smaller, then given up on ({r['why']})", not r["ok"] and "closed it" in r["why"] and r["calls"]["renders"] == 3 and time.monotonic() - t < 60)
pm.LIMITS["final"] = 2; how("hang once"); r = pm.make(PIC, ai, folder=os.path.join(pm.OUT, "seven"), **quiet); check("Blender too slow for the first test render: the smaller one carries the run", r["calls"]["renders"] >= 5 and "rounds" in r, str(r["calls"]))
pm.LIMITS.update(draft=240, final=900); how("no full"); r = pm.make(PIC, ai, folder=os.path.join(pm.OUT, "eight"), **quiet); check("the full render failing: a smaller one is kept, and said", r["ok"] and any("smaller" in n for n in r["notes"]), f"{r['why']} {r['notes']}")
how("ok"); r = pm.redo(D, look="brushed steel", **quiet); check("another look: metal on every part, no AI", r["ok"] and all(m.get("metal") == 1.0 for m in r["scene"]["parts"]) and r["look"] == "brushed steel" and r["calls"]["ai"] == 0)
r = pm.from_model(CODE, "Toy", look="gold", folder=os.path.join(pm.OUT, "nine"), **quiet); check("a BREPcode model with no picture goes to Blender too", r["ok"] and r["title"] == "Toy" and os.path.exists(os.path.join(r["folder"], "scene.blend")) and r["scene"]["parts"][0]["metal"] == 1.0)
fit.find_camera, fit.fit_sliders = real_fit; small = Image.new("RGB", (1600, 1000), (240, 240, 240)); small.paste(Image.open(PIC).resize((240, 180)), (1100, 200)); SCR = os.path.join(TMP, "screen.png"); small.save(SCR)
sb = [(1100 + BOX[0] * 240) / 1600, (200 + BOX[1] * 180) / 1000, (1100 + BOX[2] * 240) / 1600, (200 + BOX[3] * 180) / 1000]
r = pm.make(SCR, lambda p, pics, **k: json.dumps(dict(BRIEF, box=sb)) if p.startswith("Look at") else CODE, folder=os.path.join(pm.OUT, "ten"), source="screen", **quiet); check("the rest of the screen is not kept", not os.path.exists(os.path.join(r["folder"], "whole picture.png")))
fit.find_camera, fit.fit_sliders = quick_fit; w, h = Image.open(os.path.join(r["folder"], "picture.png")).size; check("a small thing on a big screen is cut out first", max(w, h) == 700 and r["scores"]["picture and BREPcode"]["shape"] > 85, f"{w}x{h} {r['scores']['picture and BREPcode']}")

# ---- the AI and the builder misbehaving
why, _ = raises(pm.Failed, lambda: pm.make(PIC, lambda *a, **k: "I can't help with that.", folder=os.path.join(pm.OUT, "x1"), **quiet)); check(f"an AI that won't say what it sees ({why})", "couldn't say" in why and not os.path.exists(os.path.join(pm.OUT, "x1")))
tries = []
def repairs(p, pics, **k):
    if p.startswith("Look at"): return json.dumps(BRIEF)
    tries.append(p); return CODE + ("// BROKEN" if len(tries) == 1 else "")
r = pm.make(PIC, repairs, folder=os.path.join(pm.OUT, "x2"), **quiet); check("code that doesn't build is repaired once, with the kernel's words", r["ok"] and "wobble is not defined" in tries[1])
why, _ = raises(pm.Failed, lambda: pm.make(PIC, lambda p, pics, **k: json.dumps(BRIEF) if p.startswith("Look at") else CODE + "// BROKEN", folder=os.path.join(pm.OUT, "x3"), **quiet)); check(f"code that never builds ends the run ({why})", "wouldn't build" in why)
pm.LIMITS["build"] = 2; why, t = raises(pm.Failed, lambda: pm.make(PIC, lambda p, pics, **k: json.dumps(BRIEF) if p.startswith("Look at") else CODE + "// HANG", folder=os.path.join(pm.OUT, "x4"), **quiet)); check(f"a build that hangs is given up on ({why})", "took longer" in why and t < 20)
why, _ = raises(pm.Failed, lambda: pm.make(PIC, lambda p, pics, **k: json.dumps(BRIEF) if p.startswith("Look at") else CODE + "// CRASH", folder=os.path.join(pm.OUT, "x5"), **quiet)); check(f"a builder that dies is noticed ({why})", "stopped" in why and "fell over" in why)
pm.LIMITS["build"] = 60; pm.LIMITS["look"] = 1; why, t = raises(pm.Failed, lambda: pm.make(PIC, lambda *a, **k: time.sleep(90), folder=os.path.join(pm.OUT, "x6"), **quiet)); check(f"an AI that never answers is given up on ({why})", "gave up" in why and t < 5); pm.LIMITS["look"] = 120
why, _ = raises(pm.Failed, lambda: pm.make(builder, ai, folder=os.path.join(pm.OUT, "x7"), **quiet)); check(f"a file that isn't a picture ({why})", "isn't a picture" in why)
for stage in ("Looking", "Fitting", "Finding", "Blender test 2", "Rendering"):      # stop said at each stage of a run
    fit.find_camera, fit.fit_sliders = real_fit if stage == "Fitting" else quick_fit
    flag = threading.Event(); how("ok"); where = os.path.join(pm.OUT, "stop " + stage)
    why, _ = raises(pm.Stopped, lambda: pm.make(PIC, ai, stop=flag.is_set, note=lambda s: flag.set() if s.startswith(stage) else None, folder=where, log=lambda *a: None))
    kept = os.path.exists(os.path.join(where, "match.json")); check(f"stop during '{stage}' stops, and keeps the fitted model only once there is one", why == "Stopped" and kept == (stage in ("Blender test 2", "Rendering")), f"{why} kept={kept} {os.listdir(where) if os.path.exists(where) else ''}")
fit.find_camera, fit.fit_sliders = quick_fit; time.sleep(0.5); left = [t.name for t in threading.enumerate() if t.name == "picmatch"]; check("no run is left going", not left)

# ---- what the person hears, start to finish
class St:
    def __init__(s): s.said, s.args, s.listener, s.acted, s.last_brep = [], types.SimpleNamespace(dry_run=False, no_llm=False, model=None), None, False, None; s.asks = []; s.answer = True
    def say(s, t, mood="heard"): s.said.append(t)
    def confirm(s, w): s.asks.append(w); return s.answer
class Zoom:
    def __init__(s): s.shown, s.tags, s.bubbles = [], [], []
    def media(s, op="show", kind="picture", path="", prompt="", note=""): s.shown.append((op, path, note))
    def tag(s, t, ttl=0): s.tags.append(t)
    def bubble(s, t="", state="", ttl=0, **k): s.bubbles.append(t)
    def panel(s, *a, **k): s.shown.append(("panel",))
ff = types.ModuleType("freefall"); ff.load_settings = lambda: dict(settings); ff.save_settings = settings.update; ff.add_usage = lambda u: None; keep_ff = sys.modules.get("freefall"); sys.modules["freefall"] = ff
real_eyes = pm.eyes; pm.eyes = lambda st=None, used=None: ai; how("ok")
def done(limit=90):
    end = time.monotonic() + limit
    while pm.busy["on"] and time.monotonic() < end: time.sleep(0.1)
    return not pm.busy["on"]
import contextlib
def say(st, z, words):
    with contextlib.redirect_stdout(io.StringIO()): return pm.handle(st, words, words, z)
st, z = St(), Zoom(); images.last.update(path="", at=0); check("no picture yet: says what to say", say(st, z, "make that picture in blender") and "no picture yet" in st.said[-1], str(st.said))
images.last.update(path=PIC, at=time.monotonic()); st, z = St(), Zoom(); say(st, z, "make that picture in blender"); early = list(st.said); again = say(st, z, "make that picture in blender"); ok = done()
check("says it has started, goes on listening, and says how it came out", early and "few minutes" in early[0] and again and "still working" in st.said[1] and ok and "out of 100" in st.said[-1], str(st.said))
check("the side by side is shown, and the model is Bubbl's last BREPcode model", z.shown[-1][1].endswith("comparison.png") and st.last_brep["ok"] and os.path.exists(st.last_brep["stl"]) and len(brepbubble.read_stl(st.last_brep["stl"])) == 36)
try: import brepshelf
except ImportError: print("skipped: Bubbl's saved models (this copy has no brepshelf.py yet)")
else:
    k = brepshelf.load(st.last_brep.get("shelf")); check("it is kept with Bubbl's other models, by name, with its Blender folder", k and k["title"] == "Toy block" and k["blender"] == st.last_match and brepshelf.find("toy block"), str(k)[:200])
    d = json.load(open(os.path.join(st.last_match, "match.json"))); check("and the folder knows its place there", d["shelf"] == k["id"])
    time.sleep(1.1); open(brepshelf.code_path(k), "w").write(CODE.replace("h = 36", "h = 52")); k["changes"] = [{"what": "taller", "at": time.time()}]; brepshelf.styled(k, {"color": [255, 200, 90], "metal": 1.0, "rough": 0.18}, "gold")
    r = pm.redo(st.last_match, **quiet); check("a change made in the bubble reaches the Blender version: its shape and its Shine material", r["ok"] and r["size_mm"][2] == 52 and r["scene"]["parts"][0]["metal"] == 1.0 and abs(r["scene"]["parts"][0]["color"][0] - 1) < 0.01, str((r["size_mm"], r["scene"]["parts"][0])))
check("what it will use is shown before it starts", z.tags and "AI requests" in z.tags[0] and "Gemini" not in z.tags[0], str(z.tags))
settings["ai_spend"] = "ask"; st = St(); st.answer = False; say(st, z, "make that picture in blender"); check("asks first where Bubbl is set to ask, and a no is a no", st.asks and "your own keys" in st.asks[0] and "left it" in st.said[-1] and not pm.busy["on"], str((st.asks, st.said))); settings.clear()
st = St(); say(st, z, "compare them"); check("'compare them' brings it back", "out of 100" in st.said[-1] and z.shown[-1][1].endswith("comparison.png"))
how("hang"); st = St(); say(st, z, "make that picture in blender"); end = time.monotonic() + 80
while not any("Blender test" in b for b in z.bubbles[-3:]) and time.monotonic() < end: time.sleep(0.1)
time.sleep(1); t = time.monotonic(); say(st, z, "stop the blender build"); ok = done(10); check("'stop the Blender build' ends it at once, even with Blender hung", ok and st.said[-1] == "Stopped." and time.monotonic() - t < 4, f"{st.said} {time.monotonic() - t:.1f}"); how("ok")
st = St(); check("'stop the render' with nothing running is left for others", not say(st, z, "stop the render"))
st = St(); st.args.dry_run = True; check("practice mode does nothing", say(st, z, "make that picture in blender") and not st.said and not pm.busy["on"])
for miss, words in ((dict(blender=lambda: None), "blender.org"), (dict(node=lambda: None), "nodejs.org")):
    was = {k: getattr(pm, k) for k in miss}; [setattr(pm, k, v) for k, v in miss.items()]; st = St(); n = len(asked); say(st, z, "make that picture in blender"); check(f"missing: {words}, said before anything is spent", words in st.said[-1] and len(asked) == n and not pm.busy["on"]); [setattr(pm, k, v) for k, v in was.items()]
brepbubble.source_root = lambda: None; st = St(); say(st, z, "make that picture in blender"); check("missing: the BREPcode source, said plainly", "BREPcode source" in st.said[-1]); brepbubble.source_root = lambda: TMP
pm.eyes = lambda st=None, used=None: None; st = St(); say(st, z, "make that picture in blender"); check("missing: an AI that can see, said plainly", "look at pictures" in st.said[-1]); pm.eyes = lambda st=None, used=None: ai
st = St(); say(st, z, "make a picture of a red mug and build it in blender"); check("missing: a Gemini key, for a picture that has to be made", "Gemini key" in st.said[-1] and z.shown[-1] == ("panel",))
images.ready = lambda cfg=None: True; images.key = lambda cfg=None: "AIzaSTUB"; settings["image_model"] = "models/x-image"; hole = socket.socket(); hole.bind(("127.0.0.1", 0)); hole.listen(5); images.API = f"http://127.0.0.1:{hole.getsockname()[1]}/v1beta"      # takes calls and never answers
was_within = pm.within; pm.within = lambda fn, secs, stop=lambda: False, what="that": was_within(fn, min(secs, 2) if what == "Gemini" else secs, stop, what); st, z = St(), Zoom(); say(st, z, "make a picture of a red mug and build it in blender"); ok = done(20)
check(f"Gemini taking the call and never answering is given up on ({st.said[-1]})", ok and "gave up" in st.said[-1] and "3 Gemini pictures" in z.tags[0], str(z.tags)); pm.within = was_within; hole.close()
pm.eyes = real_eyes
if keep_ff is not None: sys.modules["freefall"] = keep_ff
else: del sys.modules["freefall"]

# ---- the AI's side, against a pretend service (needs the rest of Bubbl to load: Windows, or the pretend computer)
try: import freefall, brain, brainlink
except Exception as e: print(f"skipped: the AI's side ({type(e).__name__}: this copy of Bubbl only loads on Windows)")
else:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    seen = []
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); seen.append(q); o = json.dumps({"choices": [{"message": {"content": json.dumps(BRIEF)}}], "usage": {"prompt_tokens": 7, "completion_tokens": 5}}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(o))); self.end_headers(); self.wfile.write(o)
        def log_message(self, *a): pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    a = types.SimpleNamespace(no_llm=False, brain_url=f"http://127.0.0.1:{srv.server_address[1]}/v1", brain_model="sees", brain_key_env=None, model=None); u = {}; ask = pm.eyes(types.SimpleNamespace(args=a), u); got = pm.read_brief(ask("Look at this", [PIC], system="s"))
    c = seen[0]["messages"][1]["content"]; check("any AI that sees pictures can do it, not only Claude", got["name"] == "a toy block" and c[0]["type"] == "image_url" and c[0]["image_url"]["url"].startswith("data:image/jpeg;base64,") and u["in"] == 7 and u["calls"] == 1)
    a.no_llm = True; check("basic mode has no eyes", pm.eyes(types.SimpleNamespace(args=a)) is None)
    r = real_rules(); check("the rules for BREPcode code are found, without the printing advice", "BREPcode" in r and "Build exact" in r and "without supports" not in r)

# ---- the real programs, only when asked
if "--real" in sys.argv:
    fit.find_camera, fit.fit_sliders = real_fit; brepbubble.source_root, pm.node, pm.blender, pm.commands = real; settings.clear(); pm._settings = lambda: {}
    why = pm.missing()
    if why: print(f"skipped: the real programs ({why})")
    else:
        code = open(os.path.join(HERE, "picmatch_sample.js"), encoding="utf-8").read(); b = pm.Builder(); a = b.build(code, {}, os.path.join(TMP, "real.bin")); r_ = b.build(code, {"height": 50}, os.path.join(TMP, "real2.bin"), rough=True)
        check("BREPcode builds coloured parts, and a slider moves", a["ok"] and [p["color"] for p in a["parts"]] == ["#bf331f", "#264dbf", "#e6cc33"] and r_["ok"] and abs(r_["size"][2] - a["size"][2] - 10) < 0.2, str(a)[:300]); c = b.build("return nonsense(1);", {}, os.path.join(TMP, "x.bin")); check("BREPcode's own words for broken code", not c["ok"] and "nonsense" in c["error"]); b.close()
        r = pm.make(PIC, brief=BRIEF, code=code, folder=os.path.join(pm.OUT, "real"), **quiet); s = r["scores"]
        check(f"a real run: {s.get('picture and Blender')}", r["ok"] and s["picture and Blender"]["shape"] > 93 and s["BREPcode and Blender"]["shape"] > 98 and s["picture and Blender"]["match"] > 75, r["why"])
import shutil; shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
