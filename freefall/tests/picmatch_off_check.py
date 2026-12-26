"""The picture-to-Blender match while it is held back (picmatch.ON = False): never started, offered, listed or described, with
everything near it as before: BREPcode models, pasting into Blender, opening it. Then the same with it on. Nothing is opened or spent.
Run: python tests\\picmatch_off_check.py"""
import contextlib, io, os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
import aboutme, brepbubble, picmatch as pm

fails = total = 0
def check(name, ok, detail=""):
    global fails, total
    total += 1; fails += 0 if ok else 1; print(("PASS " if ok else "FAIL ") + name + (f"   [{detail}]" if detail and not ok else ""), flush=True)

pm.missing = lambda *a, **k: ""; begun = []; pm._go = lambda *a, **k: begun.append("go") or True; was_begin = pm._begin; pm._begin = lambda *a, **k: begun.append("begin") or True
class St:
    def __init__(self): self.said = []; self.last_brep = None; self.args = types.SimpleNamespace(dry_run=False)
    def say(self, w, *a): self.said.append(w)
def ask(words):
    st = St(); begun.clear()
    with contextlib.redirect_stdout(io.StringIO()): took = pm.handle(st, words, words, None)
    return took, " ".join(st.said), list(begun)
def about(q):
    got = aboutme.part(q); return aboutme.part_words(got) if got else None

shipped = pm.ON; print(f"(this copy ships with the match {'on' if shipped else 'off'})")
real = brepbubble.available; pm.ON = False
MATCH = ("make that picture in blender", "turn this picture into a blender model", "make what's on my screen in blender", "recreate what we're looking at in blender", "make this screenshot in blender", "make a blender version of that",
         "make it in blender", "can you turn my screen into a blender model", "make the brepcode model in blender", "make a picture of a red mug and build it in blender")
for there in (True, False):
    brepbubble.available = lambda: there
    for w in MATCH:
        took, said, went = ask(w); check(f"off, BREPcode {'here' if there else 'not here'}: {w}", took and said.startswith("I can't make Blender models.") and ("BREPcode" in said) == there and not went, str((took, said, went)))
for w in ("put it in blender", "copy that to blender", "open blender", "open it in blender", "open the blender version", "compare them", "show me all three side by side", "how close is it", "stop the match", "cancel the render", "stop the blender build",
          "update the blender version", "make the blender version brushed steel", "make me a phone stand", "use that picture to make a model in brepcode", "compare these two files", "stop"):
    took, said, went = ask(w); check(f"off: an ordinary request again: {w}", not took and not said and not went, str((took, said, went)))

# ---- what Bubbl says it can do
brepbubble.available = lambda: True
for q in ("can you turn a picture into a blender model", "can you turn pictures into blender", "can you make blender models"):
    a = about(q); check(f"off: {q}: says no, and what it can do", a and a.startswith("No, I can't make Blender models.") and "BREPcode" in a, str(a))
for q in ("can you use blender", "do you have blender", "can you open blender"): check(f"off: {q}: not a question about the match", about(q) is None, str(about(q)))
for q in ("can you turn a picture into a 3d model", "can you turn a photo into 3d", "do you have picture to 3d", "do you have image to brepcode"):
    a = about(q); check(f"off: {q}: BREPcode, by its own words", a and a.startswith("Yes") and "BREPcode" in a and "lender" not in a, str(a))
a = about("can you make 3d models"); check("off: 3D models as before", a and a.startswith("Yes") and "phone stand" in a, str(a))
got = aboutme.parts_list(); check("off: in none of the lists of parts", not any("lender" in x for v in got.values() for x in v), str(got)); check("off: 3D models are still listed", "3D models" in got["yes"], str(got))
f = "\n".join(aboutme.facts({})); check("off: the AI isn't told about it either", "lender" not in f, f)
def guide(): aboutme._guide = None; return [c["text"] for c in aboutme.guide()]
off = guide(); check("off: Bubbl's guide leaves it out when it answers questions", not any("picmatch" in t for t in off), str([t for t in off if "picmatch" in t])[:200])

# ---- one word brings it back
pm.ON = True
for w in MATCH: took, said, went = ask(w); check(f"on: {w}", took and went == ["begin"] and not said, str((took, said, went)))
on = guide(); check("on: back in the guide, and nothing else moved", len(on) > len(off) and [t for t in on if not t.startswith("`picmatch")] == off, f"{len(on)} {len(off)}")
got = aboutme.parts_list(); check("on: back in the list of parts", any("lender" in x for v in got.values() for x in v), str(got))
pm.ON, brepbubble.available, pm._begin, aboutme._guide = shipped, real, was_begin, None
print(f"\n{total - fails} of {total} passed" + (f", {fails} FAILED" if fails else "")); sys.exit(1 if fails else 0)
