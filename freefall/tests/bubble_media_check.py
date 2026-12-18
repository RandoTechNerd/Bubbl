"""Where a made picture or video shows, end to end through the steerer with Gemini and the lens stubbed out: in the bubble
by default (busy, then show), in its own window when asked ("... in a new window"), "open that in a window" afterwards,
an edit ("make it bluer") back into the bubble, a failure clearing the bubble, and videos the same way. Nothing is sent
to Google and nothing appears on screen. Run: python tests\\bubble_media_check.py"""
import argparse, os, sys, tempfile, time, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, zoomer, images, videos, clips, hands, screen
from PIL import Image

calls = []
for name in dir(zoomer):
    f = getattr(zoomer, name)
    if callable(f) and not name.startswith("_") and name not in ("in_window", "want_window", "window_last", "media", "picture", "video", "window"):
        setattr(zoomer, name, lambda *a, _n=name, **k: {"ok": True})
zoomer._send = lambda msg, timeout=0.3: (calls.append(msg), {"ok": True})[1]
for name in ("press", "type_text", "click", "paste_text", "paste_image"):
    if hasattr(hands, name): setattr(hands, name, lambda *a, **k: None)
freefall.window_words = lambda hwnd: []
clips.add_image = lambda *a, **k: None
out = tempfile.mkdtemp(); pic = os.path.join(out, "fox.png"); Image.new("RGB", (320, 240), (200, 90, 40)).save(pic)
made = []
def fake_generate(prompt, edit_from=None, save=None, timeout=150.0, refs=None):
    made.append((prompt, edit_from)); images.last.update(path=pic, prompt=prompt, at=time.monotonic()); return (pic, "") if "fail" not in prompt else (None, "Gemini wouldn't make that one")
images.generate = fake_generate; images.ready = lambda cfg=None: True
vid = os.path.join(out, "waves.mp4"); open(vid, "wb").write(b"mp4")
videos.key = lambda cfg=None: "AQ.x"; videos.make = lambda prompt, ref=None, seconds=8, aspect="16:9", resolution="720p", timeout=900.0, progress=None: (vid, "")

st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=True, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
said = []; st.say = lambda text, mood="", *a, **k: said.append(text)
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1
def run(text):
    calls.clear(); st.handle(text); return [c for c in calls if c.get("cmd") in ("media", "picture", "video", "window")]

c = run("make me a picture of a fox in the snow")
check(f"a picture shows in the bubble: busy, then show ({[(x['cmd'], x['op']) for x in c]})", [(x["cmd"], x["op"]) for x in c] == [("media", "busy"), ("media", "show")] and c[1]["kind"] == "picture" and c[1]["note"].startswith("Made in"))
c = run("open that in a window")
check("open that in a window: the Make a picture window, with it", [(x["cmd"], x["op"]) for x in c] == [("picture", "show")] and c[0]["path"] == pic)
c = run("make it bluer")
check(f"an edit goes back into the bubble ({[(x['cmd'], x['op']) for x in c]})", [(x["cmd"], x["op"]) for x in c] == [("media", "busy"), ("media", "show")] and made[-1][1] == pic and c[0]["note"] == "Changing the picture")
c = run("make a picture of a lighthouse in a new window")
check(f"asked for a window: the window, not the bubble ({[(x['cmd'], x['op']) for x in c]})", [(x["cmd"], x["op"]) for x in c] == [("picture", "busy"), ("picture", "show")])
c = run("make a picture of a fail")
check("a failure clears the bubble and says why", [(x["cmd"], x["op"]) for x in c] == [("media", "busy"), ("media", "clear")] and "couldn't make that picture" in said[-1])
calls.clear(); st.handle("make a video of waves")
t = time.time()
while getattr(st, "_video_busy", False) and time.time() - t < 5: time.sleep(0.05)
c = [x for x in calls if x.get("cmd") in ("media", "video")]
check(f"a video plays in the bubble ({[(x['cmd'], x['op'], x.get('kind')) for x in c]})", [(x["cmd"], x["op"], x.get("kind")) for x in c] == [("media", "busy", "video"), ("media", "show", "video")])
c = run("pop it out")
check("pop it out: the video window", [(x["cmd"], x["op"]) for x in c] == [("video", "show")] and c[0]["path"] == vid)
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
