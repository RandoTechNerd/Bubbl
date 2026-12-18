"""Email fields by rules (mailfields.py): addresses as heard, corrections, and the typed space before an address.
Run: python tests\\mail_check.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import mailfields as mf, edits
fails = total = 0
def check(name, ok, got=""):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}")); fails += 0 if ok else 1
K = ["randotechnerd@gmail.com"]
for heard, want in [("randotechnerd at gmail dot com", "randotechnerd@gmail.com"), ("random tech nerd at gmail", "randotechnerd@gmail.com"),
                    ("randotech nerd", "randotechnerd@gmail.com"), ("Rando Tech Nerd at Gmail dot com", "randotechnerd@gmail.com"),
                    ("sam at gmail dot com", "sam@gmail.com"), ("sam underscore lee at yahoo dot co dot uk", "sam_lee@yahoo.co.uk"),
                    ("bob at gmail, no wait, rob at gmail dot com", "rob@gmail.com"), ("Grandma", "Grandma")]:
    got = mf.address(heard, K); check(f"address: {heard}", got == want, got)
check("random.tech@gmail.com is NOT bent into the known address (a real other address)", mf.address("random dot tech at gmail dot com", K) == "random.tech@gmail.com", mf.address("random dot tech at gmail dot com", K))
for heard, want in [("lunch, no wait, make it dinner", "dinner"), ("meet at 5, actually make it 6", "meet at 6"), ("weekly update", "weekly update"), ("tuesday sorry wednesday", "wednesday")]:
    got = mf.last_version(heard); check(f"correction: {heard}", got == want, got)
check("valid address check", mf.valid("randotechnerd@gmail.com") and not mf.valid("randotechnerd at gmail"))
class FakeBox:
    def __init__(s, t): s.t = t
    def text(s): return s.t
    def caret(s): return len(s.t)
    def selected(s): return ""
check("space before an address typed after a sentence", edits.spaced("sam@gmail.com", FakeBox("a drainage hole.")) == " sam@gmail.com")
check("no space at the start of an empty box", edits.spaced("sam@gmail.com", FakeBox("")) == "sam@gmail.com")
check("no extra space after a space", edits.spaced("sam", FakeBox("hello ")) == "sam")
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
