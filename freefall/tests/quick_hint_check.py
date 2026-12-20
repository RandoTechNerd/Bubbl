"""Said without the name: an everyday question Bubbl answers on its own (a sum, the time, the weather, a quick look-up) gets the
quiet "Did you mean me? Say yes." hint, and is only answered after the yes (2026-12-20: "what's three plus three", asked three
times after the awake window had closed, got nothing at all)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); os.chdir(os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
q = freefall.quick_unnamed
for t in ["What's three plus three?", "what is 12 times 7", "what time is it", "what's the weather", "how many feet in a mile", "what's 15% of 80"]:
    check(f"'{t}' gets the hint", bool(q(t)), q(t))
for t in ["I think it's going to rain later", "yeah that's fine", "so anyway he said three", "okay", "tell him I'll be there at five thirty tonight with the stuff",
          "it's raining again"]:
    check(f"'{t}' does not", not q(t), q(t))
check("'So it's three plus three.' (what's, misheard) is offered as what's three plus three", q("So it's three plus three.") == "what's three plus three", q("So it's three plus three."))
check("'Let's 3 plus 3.' too", q("Let's 3 plus 3.").startswith("what's"), q("Let's 3 plus 3."))
check("the test pad hint still works", bool(freefall.mine_unnamed("open your test pad")))
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
