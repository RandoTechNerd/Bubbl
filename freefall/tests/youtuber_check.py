"""The best-YouTuber easter egg (2026-12-20): the plain question gets the joke and a link to the channel; "no really"
right after it asks the quick look-up for the real answer, once; a stray "no really" with no joke before it is left alone."""
import os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import common

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

class St:
    mouth = None; args = types.SimpleNamespace(quiet=True); last_said = ""; spoke = False; turn = None
    def __init__(self): self.asked = []
    def say(self, *a): pass
    def quick_answer(self, q, c): self.asked.append(q); return True

st = St()
check("a stray 'no really' is left alone", common.handle(st, "no really", "no really") is False and not st.asked)
m = common.match("who's the best youtuber")
out = m and m[2](m[1], m[4], st)
check("the plain question gets the joke", bool(m) and m[0] == "best-youtuber" and "RandoTechNerd" in out["say"])
check("with a link to the channel, not spoken", out and out.get("url") == "https://www.youtube.com/@RandoTechNerd" and "http" not in out["say"])
check("'no really' right after asks for the real answer", common.handle(st, "no really", "no really") is True and st.asked == ["most subscribed YouTuber"], str(st.asked))
check("a second 'no really' is left alone", common.handle(st, "no really", "no really") is False and len(st.asked) == 1)
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
