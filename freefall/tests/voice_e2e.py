"""Spoken requests, end to end, with nothing carried out: each clip in tests/voice/wav (made from tests/voice_phrases.txt in
the cloned voice by VoiceKit's speak.mjs) is heard by Bubbl's own speech model (Parakeet, as the app uses), the wake phrase
is taken off the way the app does it, and what is left is routed by route_check.py against the expected result.

Run: python tests\\voice_e2e.py      (exit code 1 if a clip is not heard as a request or goes to the wrong place)
"""
import json, os, subprocess, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import voice

WAV = os.path.join(HERE, "voice", "wav")
phrases = [l.rstrip("\n") for l in open(os.path.join(HERE, "voice_phrases.txt"), encoding="utf-8") if l.strip() and not l.startswith("#")]


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="float32")


ears = voice.Whisper("base.en")
t0 = time.time()
while ears.para is None and time.time() - t0 < 180:            # the app listens with Parakeet once it has loaded
    time.sleep(1)
print(f"speech engine: {ears.engine}\n")
out_lines, missed = [], []
for i, line in enumerate(phrases):
    said, expect = [x.strip() for x in line.split(" => ", 1)]
    path = os.path.join(WAV, f"v{i:02d}.wav")
    if not os.path.exists(path):
        missed.append((said, "no clip")); continue
    t = time.perf_counter(); heard = ears.transcribe(load(path)) or ""; ms = (time.perf_counter() - t) * 1000
    rest, woke = voice.strip_wake(heard, name=True)
    rest = rest.strip(" ,.")
    flag = "" if woke else "   << NO WAKE"
    print(f"{ms:5.0f} ms  said {said!r:44} heard {heard!r}{flag}")
    if not woke:
        missed.append((said, heard)); continue
    out_lines.append(f"{rest} => {expect}")
heard_file = os.path.join(HERE, "voice", "heard.txt")
with open(heard_file, "w", encoding="utf-8") as f:
    f.write("# what Bubbl heard from the cloned-voice clips, with what each must do\n" + "\n".join(out_lines) + "\n")
print(f"\n{len(out_lines)} of {len(phrases)} heard with the wake phrase")
for s, h in missed:
    print(f"  NOT WOKEN  said {s!r}, heard {h!r}")
print("\n--- routing what was heard ---")
r = subprocess.run([sys.executable, os.path.join(HERE, "route_check.py"), heard_file], capture_output=True, text=True, encoding="utf-8")
print("\n".join(l for l in r.stdout.splitlines() if l.startswith(("PASS", "FAIL", "  FAIL", "        wanted", "        got")) or "passed" in l))
sys.exit(1 if (missed or r.returncode) else 0)
