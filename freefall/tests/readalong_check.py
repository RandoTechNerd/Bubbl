"""Read-along and live words. Part 1: the alignment (pure). Part 2: the steerer's ask() with a sentence to say sends the
read-along to the bubble and clears it. Part 3 (unless --quick): REAL speech: Windows' own voice says the setup sentence
into a WAV, and Bubbl's recogniser listens to it in growing pieces, the way live partials arrive while someone talks;
the sentence must fill in from the start as more is heard, and the final words must line up.
Run: python tests\\readalong_check.py [--quick]"""
import argparse, os, queue, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import readalong as ra
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1
S = lambda r: [st for _, st in r["words"]]

# 1. alignment
T = "Hey Bubbl, open my email and read the latest message."
r = ra.align(T, ""); check("nothing heard: all still to say", set(S(r)) == {"todo"} and r["score"] == 0)
r = ra.align(T, "hey bubble open"); check("a partial fills the start, the rest waits", S(r)[:3] == ["said"] * 3 and set(S(r)[3:]) == {"todo"})
r = ra.align(T, "hey bobble open my e mail and"); check("a misheard word is amber, a split word still counts", S(r)[1] == "missed" and S(r)[4] == "said" and [s for _, s in r["heard"]][1] == "off")
r = ra.align(T, "hey bubble open my gmail and read the last message", final=True)
check("final: wrong words amber, the rest said", S(r)[4] == "missed" and S(r)[8] == "missed" and S(r).count("said") == 8 and 0.75 <= r["score"] < 1 and "Close enough" in ra.verdict(r))
r = ra.align(T, "Hey Bubbl, open my email and read the latest message.", final=True); check("every word", r["done"] and ra.verdict(r) == "Got every word.")
r = ra.align(T, "open the door", final=True); check("final with little in common: all unsaid words amber", S(r).count("missed") >= 8)
r = ra.align("Hey Gerald.", "hey jerald", final=True); check("a name heard differently is shown as such", S(r) == ["said", "missed"])

# 2. the steerer's ask() with a sentence to say
import zoomer
sent = []; zoomer._send = lambda msg, timeout=0.3: (sent.append(msg), {"ok": True})[1]
import freefall
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=True, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.say = lambda *a, **k: None
box = {}
th = threading.Thread(target=lambda: box.update(got=st.ask("Say this sentence.", 5, expect=T))); th.start()
t0 = time.time()
while st.answer is None and time.time() - t0 < 3: time.sleep(0.02)
check("while waiting, the sentence to say is known", st.expect == T and any(m.get("cmd") == "read" and m.get("words") and not m.get("heard") for m in sent))
st.answer.put("hey bubble open my email and read the latest message"); th.join(6)
check("the answer comes back, and the read-along is cleared after", box.get("got", "").startswith("hey bubble") and sent[-1] == {"cmd": "read", "clear": True} and st.expect is None)

# 3. real speech, heard in growing pieces like live partials
if "--quick" not in sys.argv:
    import numpy as np, voice
    wav = os.path.join(tempfile.mkdtemp(), "say.wav")
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = -1; "
          f"$s.SetOutputToWaveFile('{wav}'); $s.Speak('Hey Bubble, open my email and read the latest message.'); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype="float32"); print(f"   (speech clip {len(audio) / 16000:.1f} s)")
    ears = voice.Whisper("base.en")
    steps, said = [], []
    for end in np.arange(0.6, len(audio) / 16000 + 0.01, 0.4):
        text = None
        for _ in range(40):
            text = ears.quick(audio[:int(end * 16000)])
            if text is not None: break
            time.sleep(0.05)
        r = ra.align(T, text or ""); steps.append((round(float(end), 1), text)); said.append(S(r).count("said"))
    for e, t in steps: print(f"   {e:4.1f} s  heard: {t!r}")
    final = ears.transcribe(audio); fr = ra.align(T, final, final=True)
    print(f"   final ({ears.engine}): {final!r} -> score {fr['score']}")
    check(f"live words fill the sentence as more is heard (said: {said})", said[-1] >= 6 and said[-1] > said[0] and sum(1 for a, b in zip(said, said[1:]) if b < a - 1) <= 1)
    check("the final words line up with the sentence", fr["score"] >= 0.7)
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
