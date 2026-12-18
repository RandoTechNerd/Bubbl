"""Writing and editing by voice (textedit.py), and YouTube comments read off a real page (youtube.py), with no app and no
model: a stand-in writer answers. Run: python tests\\textedit_check.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import textedit as e, youtube as y, textmove as t
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1
T = "A cactus planter needs a drainage hole. Water that pools at the bottom has nowhere to go. Without one, the roots sit wet for days.\n"
ask = lambda p: "A saucer catches what drains out."
def do(q, text=T):
    k, m = e.wants(q); return k, (e.apply(text, k, m, ask=ask) if k else (None, None))
k, (new, _) = do("change the second sentence to say that soggy soil rots the roots"); check("change the 2nd sentence", new == "A cactus planter needs a drainage hole. Soggy soil rots the roots. Without one, the roots sit wet for days.\n")
k, (new, _) = do("delete the last sentence"); check("delete the last sentence (only that one)", new == "A cactus planter needs a drainage hole. Water that pools at the bottom has nowhere to go.\n")
k, (new, _) = do("replace the word cactus with succulent"); check("replace a word, whole words only, case kept", new.startswith("A succulent planter") and "succulents" not in new)
k, (new, _) = do("delete the sentence about pools"); check("delete the sentence about a word", "pools" not in new and new.count(".") == 2)
k, (new, w) = do("add a sentence about using a saucer"); check("add a sentence at the end", new.rstrip().endswith("A saucer catches what drains out."))
k, (new, w) = do("write a paragraph about saucers", ""); check("write into an empty document", new.strip() == "A saucer catches what drains out.")
check("not edits: switch to chrome, change the volume (no document word)", e.wants("switch to chrome")[0] is None and do("change the volume to 50")[1][0] is None)
check("cut stays with the clipboard command", e.wants("cut the last paragraph")[0] is None)
page = open(os.path.join(HERE, "youtube_page_sample.txt"), encoding="utf-8").read()
cs = y.comments(page)
check(f"comments read off the page ({len(cs)})", [c["author"] for c in cs] == ["@RandoTechNerd", "@polegot5488"] and cs[1]["text"] == "No tutorial?")
check("a spoken name finds the handle", y.by_author([{"author": "@LisaZheng-c1b", "text": "x", "when": ""}], "Lisa Zhang") is not None and y.by_author(cs, "Lisa Zhang") is None)
r = t.parse("Okay, highlight this te uh highlight the text. Actually just copy the text that says text each tool all the way to second period.")
TXT = "@LisaZheng-c1b\n3 hours ago\nTest each tool on two separate tasks: open an app without using the mouse, then write and edit a paragraph in it. A tool might handle the first well but still leave you reaching for the keyboard to do the second.\nRead more"
check("a misheard start, to the second period", r and t.pick_span(TXT, r)[0] == TXT.split("\n")[2])
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
