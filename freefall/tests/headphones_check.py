"""Headphone mode, with nothing clicked or spoken for real: the steerer narrates its clicks, typing and drags out loud
only when the mode is on, always speaks replies in it (even with speech off), and says where you are.
Run: python tests\\headphones_check.py"""
import argparse, os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, zoomer, hands, screen, bluetooth
for name in dir(zoomer):
    if callable(getattr(zoomer, name)) and not name.startswith("_"): setattr(zoomer, name, lambda *a, **k: {"ok": True})
for name in ("glide_to", "click", "type_text", "paste_text", "press", "right_click", "double_click", "move_like_a_hand", "drag"):
    if hasattr(hands, name): setattr(hands, name, lambda *a, **k: None)
cfg = {"speak": False}
freefall.load_settings = lambda: dict(cfg); freefall.save_settings = lambda d: cfg.update(d)
spoken = []
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=True, quiet=False, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.mouth = types.SimpleNamespace(say=lambda t, **k: spoken.append(t))
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1
el = {"id": 1, "role": "button", "name": "Save As", "rect": (10, 400, 90, 430), "value": ""}        # below any browser toolbar (clicks up there are refused)
st.say("Hello.")
check("speech off and headphone mode off: replies are not spoken", spoken == [])
st.narrate("Clicking Save As."); check("narration is silent when the mode is off", spoken == [])
st.handle("headphone mode on"); check("'headphone mode on' turns it on and says so", cfg.get("headphones") is True and spoken and "Headphone mode on" in spoken[-1])
spoken.clear(); st.say("Done."); check("in headphone mode replies are always spoken, even with speech off", spoken == ["Done."])
spoken.clear()
try:
    st.execute({"do": "click", "id": 1}, [el])
except Exception as e:
    print("   (execute:", type(e).__name__, e, ")")
check(f"a click is said as it happens ({spoken})", any(t.startswith("Clicking Save As") for t in spoken))
spoken.clear()
try:
    st.as_heard = "type hello there"; st.execute({"do": "type", "text": "hello there"}, [el])
except Exception as e:
    print("   (execute:", type(e).__name__, e, ")")
check(f"typing is said ({spoken})", any(t.startswith("Typing: hello there") for t in spoken))
screen.foreground_window = lambda *a, **k: 77; screen.window_title = lambda h: "Inbox (3) - you@example.com - Gmail - Google Chrome"
screen.read = lambda h: [{"name": "Compose", "role": "button"}, {"name": "Search mail", "role": "edit"}, {"name": "Inbox", "role": "link"}]
w = st.where_now(full=True); check(f"where am I names the app and what is on it ({w})", w.startswith("You're in Google Chrome") and "Compose" in w and "Search mail" in w)
st.handle("headphone mode off"); spoken.clear(); st.narrate("Clicking Save As."); check("off again: quiet", cfg.get("headphones") is False and spoken == [])
fake = [{"name": "Galaxy Buds4 Pro", "connected": False, "kind": "headset", "address": "0", "_info": None}, {"name": "MX Master 3", "connected": True, "kind": "mouse", "address": "1", "_info": None},
        {"name": "JBL Flip 6", "connected": False, "kind": "speaker", "address": "2", "_info": None}]
check("my earbuds = the Buds; the speaker = the JBL; the mouse = the MX", bluetooth.find("my earbuds", fake)["name"].startswith("Galaxy") and bluetooth.find("the speaker", fake)["name"].startswith("JBL")
      and bluetooth.find("my mouse", fake)["name"].startswith("MX") and bluetooth.find("the dots", fake) is None)
check("a device list in words", bluetooth.describe(fake).startswith("Connected: MX Master 3 (mouse). Paired but not connected: Galaxy Buds4 Pro (headset), JBL Flip 6 (speaker)."))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
