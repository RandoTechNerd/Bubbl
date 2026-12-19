"""Round 8 + 8b without the screen: the catalog and its search, saved answers, Know me reading nothing when off, and the
memory file header. Run: python tests\\r8_check.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import tutorial as T, knowme as K
fails = total = 0
def check(name, ok, got=""):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}")); fails += 0 if ok else 1
cat = T.catalog()
check("the catalog has the 10 groups and more", len(cat) >= 16 and all(e["say"] for e in cat))
for want in ("Windows and apps", "Mouse", "Browser", "Typing", "Clipboard and formatting", "Files", "System", "Media", "Productivity", "Navigation",
             "Editing text", "Email", "Notes, to-dos and sticky notes", "Marks and diagrams", "Pictures and video", "BREPcode"):
    check(f"catalog has {want}", any(e["title"] == want for e in cat))
check("search: bold", [e["title"] for e in T.search("bold")] == ["Clipboard and formatting"], T.search("bold"))
check("search: ctrl+h finds browser and editing", {"Browser", "Clipboard and formatting"} <= {e["title"] for e in T.search("ctrl+h")})
check("search: nonsense finds nothing", T.search("zebra quantum") == [])
check("every phrase in the catalog is short enough to read in a card", all(len(s) <= 60 for e in cat for s in e["say"]))
check("no em dashes in any shown text", not any("\u2014" in (e["what"] + "".join(e["say"]) + e["keys"]) for e in cat) and "\u2014" not in T.WHAT_ANSWER + T.MODES_ANSWER + T.SUPPORT_ANSWER)
check("support links", "https://buymeacoffee.com/randotechnerd" in T.SUPPORT_ANSWER and "https://github.com/RandoTechNerd/Bubbl" in T.SUPPORT_ANSWER)
for which, url in (("gemini", "aistudio.google.com"), ("claude", "console.anthropic.com"), ("cloudflare", "dash.cloudflare.com")):
    w, words, u = T.key_answer(T.KEY_Q.match(f"how do I get a {which} key"))
    check(f"api key answer for {which}: steps, link, and where to paste", w == which and url in u and "Settings" in words)
check("20 how-to answers", len(T.TOP_HOWTO) >= 20)
check("how-to: no answer for something Bubbl doesn't do", T.howto("fly a plane") is None)
K.READS.clear(); check("Know me: all off reads nothing", K.context({}) == "" and K.READS == [])
check("Know me: every source explained, says it stays on this PC and AI mode only", all("stays on this PC" in n and "AI-mode" in n for _, _, n in K.SOURCES))
check("memory file header explains remember that", "remember that" in K.MEMORY_HEAD and K.MEMORY_HEAD.startswith("# What Bubbl remembers about you"))
check("tour steps are 7 or 8 (the test pad first), the picture one only with a Gemini key", 7 <= len(T.TRY_STEPS) <= 8 and T.TRY_STEPS[0]["id"] == "testpad" and T.TRY_STEPS[-1].get("needs") == "image_key")
check("tour skip and stop phrases", T.TOUR_SKIP.match("skip") and T.TOUR_STOP.match("stop the tour") and not T.TOUR_STOP.match("stop"))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
