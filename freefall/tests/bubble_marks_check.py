"""Paused and muted, as the bubble shows them (off screen, no lens needed): straight to the small bubble with its sign
(two amber pause bars, or the microphone crossed out in red), shown within 0.2 s. While it still hears ("come back") the
sign breathes slowly, and sound coming in shows as a ring that moves with it; with the microphone truly off, the sign is
still. Carrying on shows a short "Listening". Dark and clear, 60/100/200 percent, plus a frame strip.
(2026-12-18: "instantly change to ||" ... "a paused listening animation so it is clear it is still paused but also hearing".)

Run: python tests\\bubble_marks_check.py [OUTDIR]       pictures of each go to OUTDIR (a temp folder if none)
"""
import math, os, sys, tempfile, time
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp(prefix="bubbl_marks_")
os.makedirs(os.path.join(OUT, "appdata", "Bubbl"), exist_ok=True)
os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ.setdefault("FREEFALL_PORT", "47921")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import magnifier as M
from mag.base import ff_save, ff_load
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv); fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


class SM:
    def __init__(self): self.d = {}
    def value(self, k, d=None): return self.d.get(k, d)
    def setValue(self, k, v): self.d[k] = v


class O: pass


o = O(); o.settings_manager = SM(); o.panel = None
hb = M.HomeBubble(o)


def settle(sec):
    t = time.time()
    while time.time() - t < sec: hb._tick(); app.processEvents(); time.sleep(0.012)


def colour_count(img, test):
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            if test(img.pixelColor(x, y)): n += 1
    return n


# by hue, not brightness: the sign breathes (dims a little) while it still hears
amber = lambda c: c.alpha() > 150 and c.red() > 150 and c.red() - c.green() > 30 and c.green() - c.blue() > 30
red = lambda c: c.alpha() > 150 and c.red() > 150 and c.red() - c.green() > 70 and c.red() - c.blue() > 60
from PyQt6.QtGui import QImage, QPainter, QColor


def follow(sec, every=None, feed=None):
    """Run the bubble for sec seconds; frames every `every` seconds; feed(t) gives a microphone level to send."""
    t0 = time.time(); frames = []; nxt = 0.0
    while time.time() - t0 < sec:
        el = time.time() - t0
        if feed is not None: hb.level(feed(el))
        hb._tick(); app.processEvents(); time.sleep(0.012)
        if every is not None and el >= nxt:
            nxt += every; hb.repaint(); frames.append(hb.grab().toImage())
    return frames


def strip(rows, path):
    """Frame by frame: one row per stage, left to right in time."""
    n = max(len(r) for r in rows); fw = max(f.width() for r in rows for f in r); fh = max(f.height() for r in rows for f in r)
    out = QImage(fw * n, fh * len(rows), QImage.Format.Format_ARGB32); out.fill(QColor(40, 44, 52))
    p = QPainter(out)
    for i, r in enumerate(rows):
        for j, f in enumerate(r): p.drawImage(j * fw, i * fh, f)
    p.end(); out.save(path)


def sign_px(look):
    hb.repaint(); return colour_count(hb.grab().toImage(), look)


rows = []
for theme in ("dark", "clear"):
    for pct in (60, 100, 200):
        ff_save({"bubble": theme, "bubble_size": pct, "mute_off": False}); film = theme == "dark" and pct == 100
        hb.set("Listening", "happy", 6.0); follow(1.2)
        for mark, word, look in (("paused", "Paused", amber), ("muted", "Muted", red)):
            hb.set(word, "muted", 20.0, mark=mark); fr = follow(0.2, every=0.04 if (film and mark == "paused") else None)
            small = hb._w <= hb.R * 2 + 6 and not hb._text; found = sign_px(look)
            if fr: rows.append(fr[:6])
            check(f"{theme} {pct}%: {mark}: straight to the small bubble with its sign, shown by 0.2 s (no word first)", small and found > 3 and hb._mark == mark,
                  f"small={small} w={hb._w:.0f} sign pixels={found}")
            check(f"{theme} {pct}%: {mark}: how to undo it is on hover", ("unpause" in hb.toolTip()) if mark == "paused" else ("unmute" in hb.toolTip()))
            # breathing at idle: the sign changes slowly over time, and nothing hears
            hb._lv = hb._lvs = 0.0; idle = follow(2.8, every=0.7 if (film and mark == "paused") else 0.35)
            a = [colour_count(f, look) for f in idle]
            if film and mark == "paused": rows.append(idle[:4])
            check(f"{theme} {pct}%: {mark}: the sign breathes slowly at idle, with no hearing reaction", max(a) > min(a) and not hb.hearing_paused(), f"sign pixels {min(a)}..{max(a)}")
            # voice coming in: the ring reacts; it stops when the sound does
            talk = follow(1.2, every=0.2 if (film and mark == "paused") else None, feed=lambda t: 0.25 + 0.6 * abs(math.sin(t * 5)))
            heard = hb.hearing_paused()
            if talk: rows.append(talk[:6])
            follow(1.0, feed=lambda t: 0.0)
            check(f"{theme} {pct}%: {mark}: sound coming in shows (a ring with the voice), and goes when it stops", heard and not hb.hearing_paused())
        # muted with the microphone truly off: still, and no hearing reaction even if a level arrives
        ff_save({"mute_off": True}); hb.set("Muted", "muted", 20.0, mark="muted"); follow(0.3)
        still = [colour_count(f, red) for f in follow(2.8, every=0.35)]
        follow(0.5, feed=lambda t: 0.8); off_heard = hb.hearing_paused(); ff_save({"mute_off": False})
        check(f"{theme} {pct}%: muted with the microphone off: a still sign, never a hearing reaction", max(still) - min(still) <= 2 and not off_heard and "turn me back on" in hb.toolTip(),
              f"sign pixels {min(still)}..{max(still)} heard={off_heard}")
        # carrying on: the sign goes, a short "Listening", then the plain small bubble
        hb.set("Paused", "muted", 20.0, mark="paused"); follow(0.3)
        hb.set("Listening", "happy", 6.0); un = follow(1.4, every=0.2 if film else None)
        if un: rows.append(un[:7])
        check(f"{theme} {pct}%: carrying on: the sign goes, a short \"Listening\", then the plain small bubble", hb._mark is None and hb.toolTip() == hb._mode_tip(ff_load()) and "aused" not in hb.toolTip() and not hb._text and hb._w <= hb.R * 2 + 6)
        if theme == "dark" and pct in (100, 200):
            hb.set("Paused", "muted", 20.0, mark="paused"); follow(0.4); hb.grab().save(os.path.join(OUT, f"small_paused_{pct}.png"))
# Clicks on the bubble (the defaults: double-click mutes, a third click pauses): the sign is drawn by the lens itself, on
# that click, with nothing shown first; Bubbl confirming it a moment later does not redraw or fade it again.
ff_save({"bubble": "dark", "bubble_size": 100, "paused": False, "muted": False, "mute_off": False, "click_double": "mute", "click_triple": "pause"})
hb.set("Listening", "happy", 6.0); follow(1.2)
widest = []
hb.mouseDoubleClickEvent(None); t0 = time.time()
while time.time() - t0 < 0.2: hb._tick(); app.processEvents(); widest.append(hb._w); time.sleep(0.012)
check("double-click: the crossed-out microphone is up within 0.2 s, nothing shown first", hb._mark == "muted" and not hb._text and max(widest) <= hb.R * 2 + 6 and sign_px(red) > 3,
      f"widest {max(widest):.0f} sign pixels {sign_px(red)}")
hb.triple_click(); hb._dbl_at = 0.0; widest = []; t0 = time.time()
while time.time() - t0 < 0.2: hb._tick(); app.processEvents(); widest.append(hb._w); time.sleep(0.012)
check("third click: the pause bars are up within 0.2 s, nothing shown first", hb._mark == "paused" and not hb._text and max(widest) <= hb.R * 2 + 6 and sign_px(amber) > 3 and M.ff_load().get("paused") is True,
      f"widest {max(widest):.0f} sign pixels {sign_px(amber)}")
t_sign = hb._mark_t0; hb.set("Paused", "muted", 15.0, mark="paused"); follow(0.1)       # what Bubbl sends when it sees the change
check("Bubbl confirming the pause changes nothing on screen (no second fade, no word)", hb._mark_t0 == t_sign and not hb._text and hb._w <= hb.R * 2 + 6)
for mark, look in (("paused", amber), ("muted", red)):             # a reply still up with its heard line: pausing still goes straight to the sign
    ff_save({"paused": False, "muted": False}); hb.set("It is 6:58 PM.", "happy", 20.0, heard="what time is it"); follow(0.6)
    ff_save({mark: True}); hb.set(mark.title(), "muted", 20.0, mark=mark); follow(0.2)
    check(f"{mark} with a reply and heard line up: straight to the small sign, the heard line goes", hb._w <= hb.R * 2 + 6 and not hb._text and not hb._heard_on() and sign_px(look) > 3, f"w={hb._w:.0f}")
ff_save({"paused": False, "muted": False})
# Awake and asleep: a thin ring that empties as the awake time runs out; "Sleeping", then dimmer with a small z; waking
# shows "Listening" and the ring again. Dark and clear, 60/100/200 percent. (2026-12-19)
blue = lambda c: c.alpha() > 120 and 90 < c.red() < 170 and 185 < c.green() < 235 and c.blue() > 225     # the ring's own colour (125, 211, 252)
aw_rows = []
for theme in ("dark", "clear"):
    for pct in (60, 100, 200):
        ff_save({"bubble": theme, "bubble_size": pct, "paused": False, "muted": False}); hb.set("", "idle", 0.0); hb._asleep = False; hb._awake_end = 0.0; follow(0.6)
        base = sign_px(blue)                                         # the plain small bubble: its rim has a little of that blue
        hb.awake(300.0, 300.0); follow(0.3); full = sign_px(blue) - base; img_full = hb.grab().toImage()
        hb.awake(75.0, 300.0); follow(0.3); quarter = sign_px(blue) - base; img_q = hb.grab().toImage()
        check(f"{theme} {pct}%: awake: a ring round the bubble that empties as the time runs out", full > 3 and 0 < quarter < full * 0.6, f"full {full} quarter {quarter} base {base}")
        hb.awake(0); follow(0.3); said = hb._text; follow(1.4)
        img_sleep = hb.grab().toImage(); dimmed = hb._asleep and not hb._text and hb._w <= hb.R * 2 + 6 and sign_px(blue) <= base + 1
        check(f"{theme} {pct}%: falling asleep: a short \"Sleeping\", then the small bubble, dimmer, no ring", said == "Sleeping" and dimmed, f"said={said!r}")
        hb.awake(300.0, 300.0); follow(0.2); woke_word = hb._text; follow(1.2)
        check(f"{theme} {pct}%: waking: a short \"Listening\", then the ring again", woke_word == "Listening" and not hb._asleep and sign_px(blue) > base + 3)
        hb.set("Paused", "muted", 20.0, mark="paused"); follow(0.3)
        check(f"{theme} {pct}%: paused wins over awake: the bars, no ring", sign_px(blue) <= base + 1 and sign_px(amber) > 3)
        hb.set("Listening", "happy", 6.0); follow(1.0); hb.awake(0); follow(1.6)
        if pct == 100: aw_rows.append([img_full, img_q, img_sleep])
strip(aw_rows, os.path.join(OUT, "awake_strip.png")); print("awake strip:", os.path.join(OUT, "awake_strip.png"), "(rows: dark, clear; awake full, a quarter left, asleep)")
# --- The look chart (2026-12-19): one state shows, the highest wins; its sign is never swapped out -------------------------
from mag import states
order = ["mic_off", "muted", "paused", "working", "answer", "hearing", "awake", "asleep"]
bad_rows = 0
for n in range(256):
    f = {k: bool(n >> i & 1) for i, k in enumerate(order)}
    want = next((k for k in order if f[k] and (k != "mic_off" or f["muted"])), "idle")
    bad_rows += states.resolve(**f) != want
check("the state resolver: every one of the 256 combinations shows the highest true state", bad_rows == 0, f"{bad_rows} wrong")
check("while paused, muted or with the microphone off, no mood shows; asleep dims", not any(states.visual(k)["moods"] for k in ("mic_off", "muted", "paused")) and states.visual("asleep")["dim"])
ff_save({"bubble": "dark", "bubble_size": 100, "paused": True, "muted": False, "mute_off": False}); hb._flags_at = 0.0
hb.set("Paused", "muted", 15.0, mark="paused"); follow(0.4)
t0 = time.time(); frames_ok = 0; frames = 0; strip_pv = []; nxt = 0.0; plain = 0
while time.time() - t0 < 3.0:
    el = time.time() - t0
    hb.level(0.3 + 0.6 * abs(math.sin(el * 6)))                       # a voice in the room
    if int(el * 10) % 7 == 0: hb.set("", "sound", 15.0)                # what Bubbl's hearing used to send
    if int(el * 10) % 9 == 0: hb.set("", "voice", 15.0, heard="hey bub")
    if 1.0 < el < 1.05: hb.set("", "listening", 0.3)                    # and a short ttl that used to hide it
    hb._tick(); app.processEvents(); time.sleep(0.012)
    hb.repaint(); img = hb.grab().toImage(); frames += 1
    ok = hb._mark == "paused" and colour_count(img, amber) > 3 and hb.isVisible()
    frames_ok += ok; plain += (not ok)
    if el >= nxt: nxt += 0.4; strip_pv.append(img)
check("paused with voice in the room for 3 s: the bars on every frame, never the plain bubble", plain == 0 and frames > 50, f"{frames_ok}/{frames} frames with the bars")
check("paused with sound: the amber ring shows it hears", hb.hearing_paused())
rows.append(strip_pv[:8])
ff_save({"paused": False, "muted": True, "mute_off": False}); hb._flags_at = 0.0; hb.set("Muted", "muted", 15.0, mark="muted"); follow(0.4)
follow(1.0, feed=lambda t: 0.5); mute_heard = hb.hearing_paused() and hb._mark == "muted" and sign_px(red) > 3
hb.set("", "sound", 15.0); follow(0.3, feed=lambda t: 0.5)
check("muted with sound: the crossed-out microphone stays, with a pale ring", mute_heard and hb._mark == "muted" and sign_px(red) > 3)
ff_save({"mute_off": True}); hb._flags_at = 0.0; hb.set("Muted", "muted", 15.0, mark="muted"); follow(0.4, feed=lambda t: 0.0)
still = [colour_count(f_, red) for f_ in follow(1.5, every=0.25, feed=lambda t: 0.7)]
check("microphone off with sound: no reaction, a still sign", not hb.hearing_paused() and max(still) - min(still) <= 2 and hb._mark == "muted")
ff_save({"muted": False, "mute_off": False, "paused": False}); hb._flags_at = 0.0; hb.set("Listening", "happy", 6.0); follow(1.2)
hb.awake(300.0, 300.0); follow(0.4); hb.set("", "working", 15.0, heard="open the test pad"); follow(0.6)
check("working while awake: the dots and words, the awake ring gives way", hb.resolved() == "working" and hb._w > hb.R * 2 + 20, f"state {hb.resolved()} w {hb._w:.0f} ring px {sign_px(blue)} flags {hb._flags}")
# live words in italics; the words it settled on upright, and they stay up at least half a second
hb.set("Listening", "happy", 6.0); follow(1.2); strip_tx = []
hb.set("", "voice", 15.0, heard="what time"); follow(0.25); it_live = hb._hfont(hb._state in ("voice", "hearing")).italic(); strip_tx.append(hb.grab().toImage())
hb.set("", "voice", 15.0, heard="what time is"); follow(0.25); strip_tx.append(hb.grab().toImage())
hb.set("", "heard", 15.0, heard="what time is it"); follow(0.15); up_final = not hb._hfont(hb._state in ("voice", "hearing")).italic(); strip_tx.append(hb.grab().toImage())
hb.set("", "idle", 15.0); follow(0.1); kept = hb._heard == "what time is it"; strip_tx.append(hb.grab().toImage())
follow(0.5); hb.set("", "idle", 15.0); follow(0.1); gone = hb._heard == ""
check("the live guess is in italics, the final words upright", it_live and up_final)
check("the final words stay up at least 0.5 s before anything clears them", kept and gone)
rows.append(strip_tx)
# a heard line left on its own (no reply came yet): once it fades, the small bubble, never an empty wide card (2026-12-19)
ff_save({"paused": False, "muted": False}); hb._flags_at = 0.0; hb.set("Listening", "happy", 6.0); follow(1.2)
hb.set("", "heard", 40.0, heard="A bubble. What time is it?"); follow(1.0); wide_then = hb._w > hb.R * 2 + 20
follow(8.5); small_after = hb._w <= hb.R * 2 + 6 and not hb._heard_on()
check("a heard line on its own fades, and the bubble goes small: no empty wide card", wide_then and small_after, f"w={hb._w:.0f}")
# words said, the reply goes to an answer card, the bubble rests: the words never pop up again on their own (2026-12-20,
# "I see the text that I previously said pop up again")
ff_save({"paused": False, "muted": False}); hb._flags_at = 0.0; hb.awake(0); hb.set("Listening", "happy", 6.0); follow(1.2)
hb.set("", "voice", 15.0, heard="Hey Bubble, who is the best Youtuber?"); follow(0.3)
hb.set("", "working", 30.0, heard="who is the best Youtuber"); follow(0.3)
hb.set("Looking up who is the best Youtuber...", "working", 10.0); follow(0.3)
hb.set("", "happy", 6.0)                                       # what Bubbl sends when the reply has gone to a card
alone = 0; frames_ = 0; t0 = time.time()
while time.time() - t0 < 3.0:
    hb._tick(); app.processEvents(); time.sleep(0.03); frames_ += 1
    if hb._heard_on() and not hb._text: alone += 1
check("after the reply goes to a card, the words never show on their own again", alone == 0 and frames_ > 30 and hb._w <= hb.R * 2 + 6, f"{alone} of {frames_} frames showed them")
hb.set("", "voice", 15.0, heard="flip a coin"); follow(0.2)
check("and the next request's words still show", hb._heard_on())
strip(rows[-2:-1], os.path.join(OUT, "paused_voice_strip.png")); strip(rows[-1:], os.path.join(OUT, "live_to_final_text.png"))
print("strips:", os.path.join(OUT, "paused_voice_strip.png"), os.path.join(OUT, "live_to_final_text.png"))
strip(rows, os.path.join(OUT, "pause_strip.png"))
print("frame strip:", os.path.join(OUT, "pause_strip.png"), "(rows: pause to bars every 40 ms; idle breathing every 0.7 s; voice coming in every 0.2 s; unpause every 0.2 s)")
print("pictures:", OUT)
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)
