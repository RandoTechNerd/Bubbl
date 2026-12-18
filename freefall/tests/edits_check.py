"""Basic editing by voice and hearing "@" (edits.py): rules only, no app, no AI. Each line is said the way people say it,
messy corrections and mishearings included. Run: python tests\\edits_check.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import edits as e

T = "A cactus planter needs a drainage hole. Water that pools has nowhere to go. Without one, the roots rot.\nSecond line here.\n\nNew paragraph starts. It has two sentences."
END = len(T)
fails = total = 0
def check(name, ok, got=""):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n      got: {got!r}")); fails += 0 if ok else 1

def edit(said, caret=END):
    k, m = e.parse(said)
    if not k:
        return None
    if k in ("keys", "soft_undo"):
        return k, m
    return e.plan(T, k, m, caret)

def text_after(said, want, caret=END):
    r = edit(said, caret); got = r.get("text") if isinstance(r, dict) else r
    check(said, got == want, got)

def picks(said, want, caret=END):
    r = edit(said, caret); got = T[r["select"][0]:r["select"][1]] if isinstance(r, dict) and r.get("select") else r
    check(said, got == want, got)

# ---- picking and deleting
picks("select the last word", "sentences")
picks("highlight the second sentence", "Water that pools has nowhere to go.")
picks("select the previous sentence", "It has two sentences.")          # the one just before the cursor, as in dictation apps
picks("select the previous sentence", "New paragraph starts.", caret=END - 5)
picks("select this sentence", "It has two sentences.")
picks("select the next sentence", "Water that pools has nowhere to go.", caret=3)
picks("um select the sentence that starts with without one", "Without one, the roots rot.")
picks("select the sentence that starts with with out one", "Without one, the roots rot.")          # misheard: "with out"
picks("highlight the line that says second line", "Second line here.")
picks("select the second paragraph", "New paragraph starts. It has two sentences.")
picks("select the word drainage", "drainage")
text_after("delete the word drainage", T.replace("drainage ", ""))
text_after("delete the last sentence", T.replace(" It has two sentences.", ""))
text_after("okay delete the second line", T.replace("Second line here.\n", ""))
text_after("remove the sentence about pools", T.replace("Water that pools has nowhere to go. ", ""))
text_after("get rid of the first paragraph", "New paragraph starts. It has two sentences.")
r = edit("cut the last word"); check("cut the last word (also copies it)", r["copy"] == "sentences" and r["text"].endswith("two."), r)
r = edit("copy the word cactus"); check("copy the word cactus", r["copy"] == "cactus" and "text" not in r, r)
r = edit("copy the next sentence", caret=0); check("copy the next sentence", r["copy"] == "A cactus planter needs a drainage hole.", r)
check("copy the second paragraph goes to textmove", e.parse("copy the second paragraph")[0] is None)
# ---- replace, change, case
text_after("replace cactus with succulent", T.replace("cactus", "succulent"))
text_after("change roots to Roots", T.replace("roots", "Roots"))
text_after("change the word hole to opening", T.replace("hole", "opening"))
text_after("uppercase cactus", T.replace("cactus", "CACTUS"))
text_after("capitalize the word water", T)                                 # already capitalised: nothing changes
text_after("lowercase the first word", T.replace("A cactus", "a cactus", 1))
text_after("capitalize second line", T.replace("Second line here.", "Second Line Here."))
r = edit("replace kaktus with succulent"); check("replace a word that isn't there says so", "can't find" in r.get("error", ""), r)
check("change the volume to 50 is not an edit", e.parse("change the volume to 50")[0] is None)
check("switch to chrome is not an edit", e.parse("switch to chrome")[0] is None)
# ---- moving, keys, undo
text_after("move this sentence to the end", "A cactus planter needs a drainage hole. Water that pools has nowhere to go. Without one, the roots rot.\nSecond line here.\n\nNew paragraph starts. It has two sentences.", caret=END)
text_after("move the first sentence to the end", "Water that pools has nowhere to go. Without one, the roots rot.\nSecond line here.\n\nNew paragraph starts. It has two sentences. A cactus planter needs a drainage hole.")
text_after("put the last sentence at the start", "It has two sentences. A cactus planter needs a drainage hole. Water that pools has nowhere to go. Without one, the roots rot.\nSecond line here.\n\nNew paragraph starts.")
for said, keys in [("new line", ["enter"]), ("new paragraph", ["enter", "enter"]), ("go to the end", ["ctrl+end"]), ("jump back to the start of the note", ["ctrl+home"]),
                   ("select all", ["ctrl+a"]), ("delete everything", ["ctrl+a", "delete"]), ("undo that", ["ctrl+z"]), ("redo", ["ctrl+y"]),
                   ("Delete the last. Actually, undo that", ["ctrl+z"])]:
    r = edit(said); check(said, r and r[0] == "keys" and r[1][0] == keys, r)
check("never mind / scratch that undo only our edit", edit("never mind") == ("soft_undo", None) and edit("scratch that") == ("soft_undo", None))
check("misheard 'delete the last were' is not acted on", e.parse("delete the last were")[0] is None)

# ---- hearing @
for said, want in [("john at gmail dot com", "john@gmail.com"), ("email it to sam underscore lee at yahoo dot co dot uk", "email it to sam_lee@yahoo.co.uk"),
                   ("send it to rando dash tech at proton dot me", "send it to rando-tech@proton.me"), ("my email is mary hyphen jo at outlook dot com", "my email is mary-jo@outlook.com"),
                   ("sam period lee at gmail dot com", "sam.lee@gmail.com"), ("Bob At Gmail Dot Com", "bob@gmail.com"),
                   ("tag at randotechnerd", "tag @randotechnerd"), ("follow at mrbeast please", "follow @mrbeast please"), ("at randotechnerd", "@randotechnerd"),
                   ("the handle is at sign rando_tech", "the handle is @rando_tech"), ("mention at cruxless in the reply", "mention @cruxless in the reply"),
                   # left alone
                   ("look at this", "look at this"), ("meet at noon", "meet at noon"), ("I'm at home", "I'm at home"), ("we met at Starbucks", "we met at Starbucks"),
                   ("see you at 5pm", "see you at 5pm"), ("at least once", "at least once"), ("it is at the top", "it is at the top"), ("look at the dot com era", "look at the dot com era"),
                   ("tag at noon", "tag at noon"), ("I'm good at it", "I'm good at it")]:
    got = e.addresses(said); check(f"@: {said}", got == want, got)
for said in ("randotechnerd at gmail dot com", "tag at randotechnerd", "the handle is at sign rando_tech"):
    out = e.addresses(said); check(f"plain ASCII @ (U+0040) in {out!r}", "@" in out and all(ord(c) < 128 for c in out))
check("no fullwidth @ (U+FF20) anywhere in the code", not any("\uff20" in open(os.path.join(os.path.dirname(HERE), f), encoding="utf-8").read() for f in ("edits.py", "freefall.py", "textmove.py", "youtube.py")))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
