"""The microphone section and its privacy rule (off screen, no microphone needed; nothing on the screen).

  - the meter and the listener start listening at the same level (one rule, in two places)
  - sensitivity moves that level: High lower, Low higher
  - the meter says "hearing" only above the line, and the line follows the room's noise
  - speech without Bubbl's name is never written down or kept: no words and no sound in heard.jsonl or log.md, only
    a count; with "keep missed clips for debugging" on, it is kept (dev only)
  - pictures of the Mic panel with the level moving, for the record

Run: python tests\\mic_check.py [OUTDIR]
"""
import json, os, sys, tempfile, time
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp(prefix="bubbl_mic_")
os.makedirs(os.path.join(OUT, "appdata", "Bubbl"), exist_ok=True)
os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ.setdefault("FREEFALL_PORT", "47945")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
HERE = os.path.dirname(os.path.abspath(__file__)); FF = os.path.dirname(HERE); ROOT = os.path.dirname(FF)
sys.path.insert(0, ROOT); sys.path.insert(0, FF); sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


import voice
from mag import mic
from mag.base import ff_save
for floor in (0.0, 0.0003, 0.001, 0.004):
    for sens in ("low", "normal", "high"):
        if abs(voice.start_level(floor, sens) - mic.start_level(floor, sens)) > 1e-12:
            check(f"one rule: floor {floor} {sens}", False)
check("the meter and the listener start listening at the same level", not fails)
check("sensitivity: High starts lower than Normal, Low higher", voice.start_level(0.0003, "high") < voice.start_level(0.0003, "normal") < voice.start_level(0.0003, "low"))
check("his quiet speech (0.007-0.013) starts listening at Normal in his quiet room (floor 0.0003); the old gate 0.0105 did not",
      0.007 > voice.start_level(0.0003, "normal") and 0.007 < 0.0105, f"start level {voice.start_level(0.0003, 'normal'):.4f}")
check("a noisy room (floor 0.004) raises the line above its noise", voice.start_level(0.004, "normal") > 0.004 * 3)

# --- privacy: unwoken speech is counted, not kept -----------------------------------------------------------------------
import numpy as np
import freefall as ff
import heardlog
ff.SESSIONS = os.path.join(OUT, "sessions"); heardlog.ff.SESSIONS = ff.SESSIONS
audio = (np.sin(np.linspace(0, 300, 16000)) * 0.02).astype("float32")
secret = "this is a private conversation in the room"
heardlog.log_utterance(secret, audio, {}, keep_audio=True)
heardlog.log_utterance("Hey Bubbl, what time is it?", audio, {}, keep_audio=True)
day = os.path.join(ff.SESSIONS, time.strftime("%Y-%m-%d"))
rows = [json.loads(l) for l in open(os.path.join(day, "heard.jsonl"), encoding="utf-8")]
wavs = sorted(os.listdir(os.path.join(day, "heard"))) if os.path.isdir(os.path.join(day, "heard")) else []
check("speech without the name: no words and no sound kept, only a count", rows[0]["text"] is None and rows[0]["audio"] is None and rows[0]["words_count"] == 8 and secret not in open(os.path.join(day, "heard.jsonl"), encoding="utf-8").read())
check("speech to Bubbl: its words and sound are kept (dev)", rows[1]["text"].startswith("Hey Bubbl") and rows[1]["audio"] and len(wavs) == 1)
ff.save_settings({"keep_missed_clips": True}); heardlog.log_utterance(secret, audio, {}, keep_audio=True); ff.save_settings({"keep_missed_clips": False})
rows = [json.loads(l) for l in open(os.path.join(day, "heard.jsonl"), encoding="utf-8")]
check("with \"keep missed clips for debugging\" on, a miss is kept", rows[-1]["text"] == secret and rows[-1]["audio"])
src = open(os.path.join(FF, "freefall.py"), encoding="utf-8").read()
check("log.md lines for speech not said to Bubbl carry a count, never the words",
      'no wake phrase: \\"{heard' not in src and "left alone: \\\"{heard" not in src and "heard, no wake phrase ({len(heard.split())} words)" in src)

# --- the panel, with the level moving -----------------------------------------------------------------------------------
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter, QColor
app = QApplication(sys.argv)
ff_save({"mic_sensitivity": "normal", "mic": None})
panel = mic.MicPanel(); panel.refresh()
lv = [0.0003]; panel.meter.feed = lambda: lv[0]
panel.show(); app.processEvents()
for _ in range(150): panel.meter._pump()                    # a few seconds of his quiet room first: the line settles
shots = []; heard_flags = []
for v in (0.0003, 0.0004, 0.0015, 0.009, 0.02, 0.0005):     # room, room, a murmur, normal speech, loud, room
    lv[0] = v
    for _ in range(12): panel.meter._pump(); app.processEvents(); time.sleep(0.02)
    heard_flags.append(panel.meter.hears()); shots.append(panel.grab().toImage())
check("the meter says hearing only above the line: quiet room no, normal speech yes", heard_flags == [False, False, False, True, True, False],
      str(heard_flags) + f" line at {panel.meter.gate:.4f}")
ff_save({"mic_sensitivity": "high"}); panel.meter._pump(); g_hi = panel.meter.gate
ff_save({"mic_sensitivity": "low"}); panel.meter._pump(); g_lo = panel.meter.gate; ff_save({"mic_sensitivity": "normal"})
check("the line moves with sensitivity, live", g_hi < g_lo, f"high {g_hi:.4f} low {g_lo:.4f}")
w, h = shots[0].width(), shots[0].height()
strip = QImage(w * 3, h * 2, QImage.Format.Format_ARGB32); strip.fill(QColor(40, 44, 52)); p = QPainter(strip)
for i, s in enumerate(shots): p.drawImage((i % 3) * w, (i // 3) * h, s)
p.end(); strip.save(os.path.join(OUT, "mic_panel_levels.png")); print("pictures:", os.path.join(OUT, "mic_panel_levels.png"))
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)
