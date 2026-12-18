"""After Bubbl types something, more words said without the wake phrase may be more of the same (dictation going on).
But a request in them is a request: his two from 2026-12-17 were typed into YouTube's search box instead of acted on.
Run: python tests\\said_more_check.py"""
import argparse, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, screen
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=True, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.say = lambda *a, **k: None
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1
def more(text):
    st.unsure = True; st.typed_at = time.monotonic(); st.typed_in = screen.foreground_window()
    return st.said_more(text, freefall.normalize(text))
check("'Oh okay, it's right there. Click on like skydive but free and open source.' is a request", not more("Oh okay, it's right there. Click on like skydive but free and open source."))
check("'Hey prep code. Sorry, hey, hey, bubble. It's at the top of the page. Go to the video at the top of the page.' is a request",
      not more("Hey prep code. Sorry, hey, hey, bubble. It's at the top of the page. Go to the video at the top of the page."))
check("'okay great, play the first one for me please' is a request", not more("okay great, play the first one for me please"))
check("more dictation is still added: 'and then we walked down to the river and fed the ducks'", more("and then we walked down to the river and fed the ducks"))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
