"""Real recordings, replayed through the real ears: each clip is fed frame by frame (30 ms, in real time) into Bubbl's own
Listener, so the end of speech is found the way the app finds it, the words come from the same Parakeet, the wake phrase is
taken off the way the main loop does it, and the request is routed in practice mode (nothing is clicked, typed or sent;
the lens is stubbed out, so the person's own Bubbl never sees any of it).

For each clip: what was heard, whether it woke, where it went, and the time of each stage (the pause it waited out, the
words, the first sign in the bubble, the routing).

    python tests\\replay_check.py                      the fixtures in tests\\voice\\real (index.jsonl)
    python tests\\replay_check.py some\\index.jsonl     another list: one {"audio", "said", "expect"} per line
    --out results.jsonl                               also write one line per clip

A fixture's "expect" is either "woke" / "no wake" or a piece of the route line ("(bubble size 125%)"). Exit code 1 if any
fixture with an "expect" misses it.
"""
import argparse, builtins, contextlib, io, json, os, queue, re, sys, time, types, wave
os.environ.setdefault("FREEFALL_PORT", "47838")      # never the person's own Bubbl
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np


class _Stream:                                       # the microphone: frames arrive from the replay, not from a device
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False


sys.modules["sounddevice"] = types.SimpleNamespace(InputStream=_Stream, _terminate=lambda: None, _initialize=lambda: None,
                                                   query_devices=lambda *a, **k: [], default=types.SimpleNamespace(hostapi=0, device=(None, None)))
import voice, freefall, zoomer, hands, apps, brepcode, screen

for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
zoomer._send = lambda *a, **k: {"ok": True}
_did = []
_note = lambda t: (_did.append(t), None)[1]
for _n in ("press", "click", "double_click", "right_click", "drag", "type_text", "paste_text"):
    if hasattr(hands, _n): setattr(hands, _n, lambda *a, n=_n, **k: _note(n))
hands.glide_to = lambda *a, **k: None; hands.scroll = lambda *a, **k: _note("scroll")
apps.start = lambda *a, **k: (_note("start app"), True)[1]; brepcode.start = lambda *a, **k: False
os.startfile = lambda *a, **k: _note("open file"); builtins.input = lambda *a, **k: "n"
freefall.save_settings = lambda d: _note(f"setting {list(d)[:2]}")
screen.window_action = lambda h, what: _note(f"window {what}")


def load(path):
    with wave.open(path) as w:
        raw = w.readframes(w.getnframes()); rate = w.getframerate()
    a = np.frombuffer(raw, dtype="<i2").astype("float32") / 32768.0
    if rate != voice.RATE:
        a = np.interp(np.arange(0, len(a), rate / voice.RATE), np.arange(len(a)), a).astype("float32")
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("index", nargs="?", default=os.path.join(HERE, "voice", "real", "index.jsonl"))
    ap.add_argument("--out"); ap.add_argument("--patience", type=float, default=1.2); ap.add_argument("--gate", type=float, default=0.012)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--quick", action="store_true", help="(ignored: for the test runner)")
    ap.add_argument("--compare", action="store_true", help="also hear each whole clip at once and flag a replay that lost words (an early cut)")
    ap.add_argument("--scale", type=float, default=1.0, help="play every clip this much louder or softer (0.5 = half as loud)")
    ap.add_argument("--room", type=float, default=0.0015, help="the room noise between and around the clips (his room measured 0.0003)")
    ap.add_argument("--old-gate", action="store_true", help="the start rule before 2026-12-19: never below the learned gate (--gate)")
    ap.add_argument("--sens", default="normal", help="Mic sensitivity: low, normal, high")
    ap.add_argument("--speed", type=float, default=1.0, help="faster than real time: the words and routes are the same, the stage times are not")
    a = ap.parse_args()
    base = os.path.dirname(os.path.abspath(a.index))
    items = [json.loads(l) for l in open(a.index, encoding="utf-8") if l.strip()]
    if a.limit: items = items[:a.limit]
    ears = voice.Whisper("base.en"); t0 = time.time()
    while ears.para is None and time.time() - t0 < 240:
        time.sleep(0.5)
    print(f"speech engine: {ears.engine}, patience {a.patience}s, gate {a.gate}\n", flush=True)
    ear = voice.Listener(ears, patience=a.patience); ear.gate = a.gate; ear.sensitivity = a.sens
    if a.old_gate:
        voice.start_level = lambda floor, sens="normal", g=a.gate: max(g, floor * 3.5)
    ear.complete = getattr(freefall, "sounds_finished", freefall.known_whole)      # what the app uses at the first pause
    try:
        freefall.sounds_finished("x", late=True); ear.complete_late = lambda t: freefall.sounds_finished(t, late=True)   # and at 0.6 s
    except TypeError:
        pass
    ev = {}
    ear.on_voice = lambda st: ev.setdefault("react", time.monotonic()) if st is False else None
    ear.on_partial = lambda t: ev.setdefault("partials", []).append(time.monotonic())
    ear.start()
    st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=True, no_llm=True, model=None, model_given=False,
                                             brain_url=None, brain_model=None, brain_key_env=None, record=False), None, None)
    said = []; st.say = lambda t, *x, **k: said.append(t); st.confirm = lambda w: (said.append("asks: " + w), False)[1]
    rng = np.random.default_rng(7); quiet = lambda s: (rng.standard_normal(int(voice.RATE * s)) * a.room).astype("float32")
    import threading
    feeding = threading.Event(); feeding.set()
    def room():                                              # the room between clips: the microphone never goes silent (it would be taken for unplugged)
        while True:
            if feeding.is_set(): ear._frames.put(quiet(0.03))
            time.sleep(0.03)
    threading.Thread(target=room, daemon=True).start()
    time.sleep(1.3)
    rows, bad = [], []
    out = open(a.out, "w", encoding="utf-8") if a.out else None
    for it in items:
        path = it["audio"] if os.path.isabs(it["audio"]) else os.path.join(base, it["audio"])
        sound = np.concatenate([quiet(0.3), load(path) * a.scale, quiet(a.patience + 1.2)]); ev.clear(); _did.clear(); said.clear()
        while not ear.heard.empty(): ear.heard.get_nowait()
        feeding.clear(); start = time.monotonic()
        for i in range(0, len(sound) - voice.FRAME + 1, voice.FRAME):
            ear._frames.put(sound[i:i + voice.FRAME]); time.sleep(max(0.0, start + (i + voice.FRAME) / voice.RATE / a.speed - time.monotonic()))   # real time unless --speed
        feeding.set(); parts = []
        try:
            parts.append(ear.heard.get(timeout=15))
            while True: parts.append(ear.heard.get(timeout=a.patience + 0.6))   # "Ebubble." then a pause then the request: the app hears both, the conversation open
        except queue.Empty:
            pass
        settle = time.monotonic()
        while (ear.talking or not ear.heard.empty()) and time.monotonic() - settle < 8:     # every word of this clip is in before the next one starts
            try: parts.append(ear.heard.get(timeout=0.5))
            except queue.Empty: pass
        heard = " ".join(p for p in parts if p) or None
        tm = dict(getattr(ear, "timing", None) or {}); ear.timing = None
        row = {"clip": os.path.basename(path), "said": it.get("said", ""), "heard": heard or ""}
        if heard:
            h = freefall.unglue(heard); cmd, woke = voice.strip_wake(h, name=True)
            if not woke:
                rest, named = voice.strip_wake(h, name=True)
                if named and (voice.COMMANDISH.match(rest) or freefall.known_whole("hey freefall " + rest)): cmd, woke = rest, True
            route, r_ms = "", 0.0
            if woke and cmd.strip(" .,!?"):
                buf = io.StringIO(); t1 = time.perf_counter()
                try:
                    with contextlib.redirect_stdout(buf): st.forced = None; st.handle(freefall.tidy_heard(cmd.strip()))
                    lines = [l.strip() for l in buf.getvalue().splitlines() if l.strip()]
                    route = next((l for l in lines if l.startswith(">") and re.search(r"\([^()]*\)\s*$", l)), None) \
                        or next((l for l in lines if l.startswith(">")), lines[0] if lines else "")      # the line that names the rule, if any
                    m = re.search(r"\(([^()]*)\)\s*$", route); route = m.group(1) if m else ("needs AI" if any("needs AI" in l or "couldn't match" in l for l in lines) else route[2:60])
                except Exception as e:
                    route = f"CRASH {type(e).__name__}: {str(e)[:60]}"
                r_ms = (time.perf_counter() - t1) * 1000
            elif woke:
                route = "wake only: listening"
            if not woke and (voice.COMMANDISH.match(h) or voice.YES.match(h.strip())):
                route = "follow-up (needs the conversation open)"
            row.update(woke=woke, route=route[:70], said_back=" / ".join(said)[:80], did=_did[:3],
                       pause=round(tm.get("ended", 0) - tm.get("spoke", 0), 2) if tm else None, early=bool(tm.get("early")),
                       words=round(tm.get("decoded", 0) - tm.get("ended", 0), 2) if tm else None,
                       react=round(min([t for t in ev.get("partials", []) if t > tm["spoke"]] + [ev.get("react", 1e18)]) - tm["spoke"], 2) if tm and ("react" in ev or ev.get("partials")) else None,
                       route_ms=round(r_ms))
        else:
            row.update(woke=False, route="nothing heard")
        if a.compare and row.get("heard") is not None:
            words = lambda t: re.findall(r"[a-z0-9']+", (t or "").lower())
            whole = ears.transcribe(load(path)) or ""; got = words(row["heard"]); missing = [w for w in words(whole) if w not in got]
            row["whole"] = whole; row["lost"] = missing
            if len(missing) >= 2 or (missing and len(words(whole)) <= 4):
                print(f"   LOST WORDS {missing} (whole clip: {whole!r})", flush=True)
        exp = it.get("expect")
        if exp:
            ok = (row["woke"] if exp == "woke" else (not row["woke"]) if exp == "no wake" else exp.lower() in (row.get("route", "") + " " + row.get("said_back", "")).lower())
            row["ok"] = ok
            if not ok: bad.append(row)
        rows.append(row); out and out.write(json.dumps(row) + "\n")
        flag = "" if row.get("ok", True) else "   << MISSED " + exp
        print(f"{row['clip']:24} woke={str(row['woke'])[0]} pause={row.get('pause')} words={row.get('words')} react={row.get('react')} "
              f"route={row.get('route_ms', 0)}ms  heard {row['heard'][:60]!r} -> {row.get('route', '')[:50]}{flag}", flush=True)
    woke = [r for r in rows if r["woke"] and r.get("pause") is not None]
    if woke:
        med = lambda k: sorted(r[k] for r in woke)[len(woke) // 2]
        print(f"\nmedian over {len(woke)} woken clips: pause {med('pause')}s, words {med('words')}s, first reaction {med('react') if all(r.get('react') is not None for r in woke) else '?'}s after you stopped, routing {med('route_ms')} ms")
    if a.compare:
        lost = [r for r in rows if r.get("lost") and (len(r["lost"]) >= 2 or len(re.findall(r"[a-z0-9']+", (r.get("whole") or "").lower())) <= 4)]
        print(f"lost words in {len(lost)} of {len([r for r in rows if 'lost' in r])} clips (early or wrong cuts)")
    checked = [r for r in rows if "ok" in r]
    print(f"{len(checked) - len(bad)} of {len(checked)} passed" if checked else f"{len(rows)} clips replayed")
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
