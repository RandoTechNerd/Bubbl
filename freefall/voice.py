"""Ears and mouth: microphone -> utterances -> local Whisper text, and short spoken replies.

Everything runs on this PC. Nothing is recorded to disk and no audio leaves the machine.
"""
import queue
import sys
import re
import threading
import time

import numpy as np

RATE = 16000
# How loud speech must be to start listening: the room's own noise floor times a margin, never below a small minimum,
# shifted by Settings > Mic sensitivity. (2026-12-19: a gate learned at setup, 0.0105, sat in the middle of his normal
# speech, 0.007-0.013, once the microphone level was lower than at setup; only a loud "HEY BUBBLE" got through.)
MIN_GATE = 0.0025
SENSITIVITY = {"low": 1.8, "normal": 1.0, "high": 0.6}


def start_level(floor, sens="normal"):
    """The loudness that starts a recording, for this noise floor and sensitivity."""
    k = SENSITIVITY.get(sens, 1.0)
    return max(MIN_GATE, floor * 3.5) * k
FRAME = 480  # 30 ms
# Above this a microphone is "sending sound" (setup's "No audio detected" check). A quiet room through a Mac's microphone
# sits far lower than through a PC's (2026-12-21: 0.0002 on a Shure MV7+, against 0.0008 here), while a muted one sends
# exact zeros: on a Mac anything above digital silence counts.
SOUNDING = 0.00003 if sys.platform == "darwin" else 0.0008

# "Hey Bubbl" (Bubbl was FreeFall until 2026-12-17: "Hey FreeFall" / "OK FreeFall" still work), plus the ways speech
# recognition tends to spell them. "OK Bubbl" counts too: people say it (his own voice, 2026-12-18, "Okay, bubble. What
# time is it?"), and it is still far enough from "OK Google" that a Google speaker in the room does not answer it.
_BUBBL = r"(?:bubbl|bubble|bubbles|bubbel|bobble|bubba|buble|bubl)"
_FF = (r"(?:free[\s-]?fall|free[\s-]?fal|freefalls|free[\s-]?full?|free[\s-]?foal|free[\s-]?fault|three[\s-]?f(?:all|ull)|tree[\s-]?fall|cree[\s-]?fall?"
       r"|freefold|pre[\s-]?fall)")
# "Hey Bubbl" said quickly often comes out as "A bubble", "Ah bubble" or "He bubbles" (heard that way from his own voice,
# 2026-12-17 and 18). That only counts when a comma, a request or nothing at all follows, so "a bubble popped" in
# conversation does not wake it.
# Said fast, "Hey Bubbl" can run together into one word: "global run setup", "Google, open my email" (his voice, 2026-12-17,
# quiet in the room), "Ebubble, what can you do". Those count only with a comma or a request right after, like "A bubble".
_ONEWORD = r"(?:ebubble|abubble|hebubble|ebubbl|abubbl)(?=\s*[,.!?]|\s+\w)"                 # plainly the name: anything may follow
_SOUNDALIKE = (r"(?:global|google|gobble|goble|hubble)(?=[\s,.!?]+(?:run|connect|disconnect|pair|open|close|click|show|type|search|scroll|switch|start|stop|set up|setup|"
               r"make|draw|read|find|go to|turn|take|paste|copy|save|send|play|zoom|remind|cancel|pause|minimize|maximize)\b)")   # only before a command
_SLURRED = (r"(?:" + _ONEWORD + r"|" + _SOUNDALIKE + r"|(?:a|ah|eh|uh|he)[\s,]+" + _BUBBL + r"(?=\s*,|[\s.!?]*$|[\s.!?]+(?:who|what|when|where|how|why|which|is|are|can|could|would|please|open|close|click|show|run|connect|disconnect|pair|"
            r"turn|look|use|make|take|paste|copy|clip|tag|stop|start|keep|label|follow|calibrate|search|type|go|put|move|draw|find|read|scroll|set|switch|"
            r"generate|create|remind|cancel|pause|resume|add|give|tell|play|define|calculate|minimize|maximize|write|save|send|reply|summarize|zoom)\b))")
WAKE = re.compile(r"^\W*(?:(?:(?:hey|hay|hi|ok|okay|o\.?k\.?)[\s,]*)+" + _BUBBL + r"|" + _SLURRED + r"|(?:ok|okay|o\.?k\.?|hey|hay|hi)[\s,]*" + _FF + r")\b[\s,.!?:]*", re.I)
# The name on its own ("Bubbl, dim my screen"). Only counts once the full phrase has been said in this run, so a room
# that happens to mention a bubble cannot start it.
NAME = re.compile(r"^\W*(?:" + _BUBBL + "|" + _FF + r")\b(?!\W*(?:settings?|faq|menu|help|setup|chart|wrap|tea|gum|bath)\b)[\s,.!?:]*", re.I)
# A name of the person's own ("Gerald", "Jarvis"), set in Settings or by saying "call yourself Gerald". It wakes Bubbl the
# same way, with "OK" allowed too, and so do the ways the recogniser spelled it when they said it during the name practice.
# "Hey Bubbl" keeps working as well, so a misheard new name never locks anyone out.
CUSTOM = {"name": "", "heard": []}


def _alts(name, heard):
    out = []
    for w in [name] + list(heard or []):
        w = re.sub(r"[^a-z0-9' ]", " ", (w or "").lower()).strip()
        if len(w) >= 2 and w not in out:
            out.append(w)
    return "|".join(r"[\s-]?".join(re.escape(part) for part in w.split()) for w in sorted(out, key=len, reverse=True))


def set_name(name, heard=()):
    """Use a name of their own (blank: just Bubbl). Rebuilds the wake phrase and the name-alone match."""
    global WAKE, NAME
    name = (name or "").strip()
    CUSTOM["name"], CUSTOM["heard"] = (name if name.lower() not in ("bubbl", "bubble") else ""), list(heard or [])
    own = _alts(CUSTOM["name"], CUSTOM["heard"]) if CUSTOM["name"] else ""
    WAKE = re.compile(r"^\W*(?:(?:(?:hey|hay|hi|ok|okay|o\.?k\.?)[\s,]*)+" + _BUBBL + r"|" + _SLURRED + r"|(?:ok|okay|o\.?k\.?|hey|hay|hi)[\s,]*" + _FF
                      + (r"|(?:ok|okay|o\.?k\.?|hey|hay|hi|yo)[\s,]*(?:" + own + r")" if own else "") + r")\b[\s,.!?:]*", re.I)
    NAME = re.compile(r"^\W*(?:" + _BUBBL + "|" + _FF + ("|" + own if own else "") +
                      r")\b(?!\W*(?:settings?|faq|menu|help|setup|chart|wrap|tea|gum|bath)\b)[\s,.!?:]*", re.I)


def wake_name():
    """What to call it in replies: their name, or Bubbl."""
    return CUSTOM["name"] or "Bubbl"


def name_from(heard):
    """What the recogniser wrote for the name in "Hey Gerald." (the greeting and punctuation taken off), or ''."""
    t = re.sub(r"^\W*(?:hey|hay|hi|ok|okay|o\.?k\.?|yo)\b[\s,]*", "", (heard or "").strip(), flags=re.I)
    return re.sub(r"[^a-z0-9' ]", " ", t.lower()).strip()


# "Stop recording" is a request (screenrec.py), not "stop what you are doing": it would never reach the recorder otherwise.
STOP = re.compile(r"^\W*(?:stop|cancel|abort|never ?mind|hold on|wait)\b(?!\W+(?:the |my |this |that )?(?:screen[- ]?|video )?recording\b)", re.I)
# A sentence that stops on one of these is not finished: wait for the rest instead of acting on half of it.
UNFINISHED = re.compile(r"(?:\b(?:and|then|to|into|in|on|the|a|an|my|with|for|of|type|click|press|open|say|that|also|plus)|,)\W*$", re.I)
# While it is already working, or just after a command, speech that starts like this counts as the next instruction
# without the wake phrase. Ordinary conversation in the room does not.
COMMANDISH = re.compile(r"^\W*(?:and |then |also |now |next |please )*(?:click|press|hit|tap|type|write|scroll|open|close|switch|go|select|choose|"
                        r"show|find|read|undo|save|copy|paste|search|improve|connect|disconnect|pair)\b", re.I)   # questions still need the wake phrase
YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|confirm|do it|go ahead|sure|okay|ok)\b", re.I)


def sounds_like_a_command(heard):
    """Heard without the wake phrase, but it sounds like a request for Bubbl ("global run setup", "open my email"): short,
    and a command at the start or right after one misheard word. Used only to say so, never to act."""
    t = (heard or "").strip()
    if not t or len(t.split()) > 10:
        return False
    rest = re.sub(r"^\W*\w+\W+", "", t, count=1); rest2 = re.sub(r"^\W*\w+\W+", "", rest, count=1)
    sentences = [x for x in re.split(r"[.!?]+\s*", t) if x.strip()]
    return bool(COMMANDISH.match(t) or COMMANDISH.match(rest) or COMMANDISH.match(rest2) or any(COMMANDISH.match(x) for x in sentences[:3])
                or re.search(r"\b(?:run|start|do) (?:the )?(?:voice )?set ?up\b", t, re.I))


def strip_wake(text, name=False):
    """('click save', True) for 'Hey Bubbl, click Save.'; (text, False) when the wake phrase is missing.
    With name=True, 'Bubbl, click Save' counts as well."""
    m = WAKE.match(text) or (NAME.match(text) if name else None)
    if not m:
        return text.strip(), False
    return text[m.end():].strip(), True


# Words the recogniser makes up over silence at the end of a sentence. They are never something someone said to Bubbl.
MADE_UP = re.compile(r"(?:\s*(?:we'?ll see you [^.!?]{0,40}|i'?ll see you (?:next|in the next)[^.!?]{0,30}|thanks?(?: you)?(?: so much)? for watching[^.!?]*"
                     r"|(?:please )?(?:like and )?subscribe[^.!?]*|see you next time)[.!?]*\s*$)|(?:(?<=[.!?])\s+(?:you|people|bye|okay|so)[.!?]*\s*$)|(?:(?:\s*\.){2,}\s*$)", re.I)


STRAY = re.compile(r"(?<=[.!?])\s+[a-z][a-z' ]{0,12}[.!?]*$")      # a few lower-case words tacked on after the sentence ended ("... into Claude. a lot")


def engine_wanted():
    """"parakeet" (the default) or "whisper", from Bubbl's settings (speech_engine)."""
    import json, os
    try:
        path = os.path.join(P.data_root(), "Bubbl", "settings.json")
        return str(json.load(open(path, encoding="utf-8")).get("speech_engine", "parakeet")).lower()
    except Exception:
        return "parakeet"


def tidy(text):
    text = re.sub(r"\s+([?.!,])", r"\1", re.sub(r"\w*<unk>\w*", "", text or "")).strip()   # Parakeet's mark for a sound it has no letters for (and the half word it was in): never typed or acted on
    text = re.sub(r"\s{2,}", " ", text)
    for _ in range(3):
        text = STRAY.sub("", MADE_UP.sub("", text).strip()).strip()
    return text


class Whisper:
    def __init__(self, size="base.en"):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(size, device="cpu", compute_type="int8")
        self.prompt = "Hey Bubbl, type into Claude. Hey Bubbl, click Save."     # what it expects to hear; the app names on screen are added as they change
        self.detail = False        # True: also keep each word with its timing and how sure the model was
        self.last = {}
        self.lock = threading.Lock()     # one transcription at a time: the live preview must never hold up the real one for long
        # A second, much smaller model just for the words shown while you are still talking: three times quicker, a little
        # less exact. What Bubbl acts on always comes from the main model. Loaded in the background (it is fetched once,
        # about 75 MB); until it is ready, or if it cannot be had, the main model does both jobs.
        self.fast = None; self.fast_lock = threading.Lock()
        # And a third, larger one for when the words themselves matter: text being dictated, or a request about to go to an AI.
        # About three times slower than the main model and noticeably more exact. Fetched once (about 460 MB), in the background.
        self.best = None; self.best_lock = threading.Lock()
        # NVIDIA's Parakeet (open, CC-BY-4.0): in a test on 60 real requests it heard as well as small.en in a third of the time
        # base.en takes. Once it is loaded it does the real listening; Whisper keeps the live preview, and takes over again if
        # Parakeet cannot be had (fetched once, about 650 MB, in the background). Set speech_engine to "whisper" to turn it off.
        self.para = None; self.para_lock = threading.Lock()
        self.engine = "whisper " + size
        if size != "tiny.en":
            threading.Thread(target=self._load_fast, daemon=True).start()
        if size in ("base.en", "tiny.en") and engine_wanted() == "parakeet":
            threading.Thread(target=self._load_para, daemon=True).start()
        elif size in ("base.en", "tiny.en"):
            threading.Thread(target=self._load_best, daemon=True).start()

    def _load_para(self):
        try:
            import onnx_asr
            model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", quantization="int8")
            model.recognize(np.zeros(16000, dtype="float32"), sample_rate=16000)     # first run is slow: get it out of the way
            self.para = model; self.engine = "parakeet"
            print("   speech: Parakeet loaded")
        except Exception as e:
            print(f"   speech: Parakeet not available ({type(e).__name__}: {e}); staying with Whisper")
            self._load_best()

    def _para(self, audio):
        with self.para_lock:
            return (self.para.recognize(np.asarray(audio, dtype="float32"), sample_rate=16000) or "").strip()

    def _load_best(self):
        try:
            from faster_whisper import WhisperModel
            self.best = WhisperModel("small.en", device="cpu", compute_type="int8")
        except Exception:
            self.best = None

    def careful(self, audio):
        """The same sound again through the larger model. None if that model is not available."""
        if self.best is None:
            return None
        with self.best_lock:
            segments, _ = self.best.transcribe(audio, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False, without_timestamps=True,
                                               initial_prompt=self.prompt)
            return tidy(" ".join(seg.text.strip() for seg in segments).strip())

    def _load_fast(self):
        try:
            from faster_whisper import WhisperModel
            self.fast = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        except Exception:
            self.fast = None

    def quick(self, audio, exact=False):
        """A fast first guess at what is being said, for showing while the person is still talking. None if busy.
        exact=True: the guess may be acted on (the early finish), so use Parakeet when it is there: quick and exact."""
        if exact and self.para is not None:
            if not self.para_lock.acquire(blocking=False):
                return None
            try:
                return tidy((self.para.recognize(np.asarray(audio, dtype="float32"), sample_rate=16000) or "").strip())
            finally:
                self.para_lock.release()
        model, lock = (self.fast, self.fast_lock) if self.fast is not None else (self.model, self.lock)
        if not lock.acquire(blocking=False):
            return None
        try:
            segments, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False, without_timestamps=True,
                                           initial_prompt=self.prompt)
            return tidy(" ".join(seg.text.strip() for seg in segments).strip())
        finally:
            lock.release()

    def transcribe(self, audio):
        if self.para is not None:
            try:
                text = self._para(audio)
                self.last = {"words": [], "no_speech": None, "engine": "parakeet"} if self.detail else {}
                return tidy(text)
            except Exception:
                pass                                   # fall through to Whisper for this one
        with self.lock:
            return tidy(self._transcribe(audio))

    def _transcribe(self, audio):
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False,
                                            word_timestamps=self.detail, initial_prompt=self.prompt)
        segments = list(segments)
        if self.detail:
            self.last = {"words": [{"w": w.word.strip(), "from": round(w.start, 2), "to": round(w.end, 2), "sure": round(w.probability, 2)}
                                   for seg in segments for w in (seg.words or [])],
                         "no_speech": round(max((seg.no_speech_prob for seg in segments), default=0.0), 2)}
        return " ".join(seg.text.strip() for seg in segments).strip()


class Heard(str):
    """What was heard, with keyed=True when it was said while the push to talk key was held."""
    keyed = False


class HoldGate:
    """Push to talk, read from which keys are down: talking once the key has been held 0.3 s by itself. Any other key, a mouse
    button or the wheel during the hold (Ctrl+C, Ctrl+click, Ctrl+scroll) stops it for that hold, and what was heard is dropped
    (cancelled). Quick taps never reach 0.3 s, so they stay pause and mute. No Windows in here: the tests feed it."""
    HOLD = 0.30
    FAMILY = {0xA2: 0x11, 0xA3: 0x11, 0xA0: 0x10, 0xA1: 0x10, 0xA4: 0x12, 0xA5: 0x12}     # Left/Right Ctrl also show as Ctrl

    def __init__(self, vks):
        self.vks = tuple(vks); self.ignore = set(self.vks) | {self.FAMILY[v] for v in self.vks if v in self.FAMILY}
        self.start = None; self.spoiled = False; self.talking = False; self.cancelled = False

    def update(self, now, down, wheel_at=0.0):
        if not any(v in down for v in self.vks):
            self.start = None; self.spoiled = False; self.talking = False
            return False
        if self.start is None:
            self.start = now; self.spoiled = False
        if (set(down) - self.ignore) or (wheel_at and wheel_at >= self.start):
            if self.talking:
                self.cancelled = True
            self.spoiled = True; self.talking = False
        if self.spoiled:
            return False
        if now - self.start >= self.HOLD:
            self.talking = True
        return self.talking


class WheelWatch:
    """When the mouse wheel last turned, from a watch-only mouse hook on its own thread (push to talk only, so Ctrl+scroll is
    not taken for talking). The hook passes every event on unchanged and does nothing else."""
    def __init__(self):
        self.at = 0.0

    def start(self):
        threading.Thread(target=self._run, name="ptt-wheel", daemon=True).start()

    def _run(self):
        def turned():
            self.at = time.monotonic()
        P.watch_wheel(turned, {})


class Listener(threading.Thread):
    """Background thread. Cuts the mic stream into utterances and transcribes them.

    Text goes to .heard. While .busy is set, a spoken "stop" sets .stop instead, so you can
    interrupt an action in progress without the wake phrase.
    """

    def __init__(self, whisper, ptt_vk=None, patience=1.0):
        super().__init__(daemon=True)
        self.whisper = whisper
        self.ptt_vk = ptt_vk          # hold this key to talk; None = always listening
        self._keyed = False; self.ptt_spot = None     # push to talk: was the key held for this stretch of speech; the wake-phrase reminder
        self.patience = patience      # seconds of quiet that count as "finished talking"
        self.on_voice = None          # called with True when sound starts, "voice" once it has gone on long enough to be speech, False when it stops
        self.on_level = None          # called with the loudness, 0..1, several times a second while sound is coming in
        self.on_partial = None        # called with the words so far, while the person is still talking
        self.complete = None          # called with the words so far at the first short pause: True when they already make a whole request
                                      # Bubbl knows how to do, so it acts after a third of a second of quiet instead of the full patience
        self.early = 0                # how many utterances were ended early that way
        self.early_last = False       # and whether the last one was
        self.last_preview = ""        # the last live guess at the words (the quick model), for "it trails off, wait"
        self.talking = False          # True from the moment sound starts until that utterance has been turned into words
        self.off = threading.Event()  # set: the microphone is closed and nothing is heard (mute, with "stop listening completely" on)
        self.sounds = {}              # the last few things heard, with their sound, so one can be listened to again more carefully
        self.marks = {}               # and when each began and ended (seconds, on the monotonic clock)
        self.gate = 0.012             # sound quieter than this is never speech; the setup chat sets it for the room and the voice
        self.floor = 0.004            # how loud the room is when nobody is talking, kept up to date
        self.rms = 0.0                # the loudness of the last moment of sound from the microphone, whatever it was
        self.sound_at = 0.0           # when the microphone last sent any real sound (monotonic): a muted or dead one sends none
        self.frames_at = 0.0          # when it last sent anything at all
        self._previewing = False
        self.span = (0.0, 0.0, 0.0)   # when the last utterance was really said: first sound, last sound, and where its audio begins
        self.on_utterance = None      # called with (text, audio, detail) for everything it transcribes, command or not
        self.heard = queue.Queue()
        self.busy = threading.Event()
        self.stop = threading.Event()
        self.muted = threading.Event()  # set while Bubbl itself is speaking
        self.lost = False             # True while the microphone cannot be opened or has gone quiet; it keeps trying
        self.problem = ""             # why, in the system's words
        self.reopened = 0             # how many times the microphone has been opened again
        self._frames = queue.Queue()

    def _on_audio(self, indata, frames, t, status):
        self._frames.put(indata[:, 0].copy())

    def _held(self):
        """Push to talk: the key held on its own for 0.3 s (2026-12-20: Left Ctrl both talks when held and pauses when tapped)."""
        vks = tuple(self.ptt_vk) if isinstance(self.ptt_vk, (tuple, list)) else (self.ptt_vk,)
        if getattr(self, "_gate", None) is None or self._gate.vks != vks:
            self._gate = HoldGate(vks)
        if not any(P.is_key_down(v) for v in vks):
            return self._gate.update(time.monotonic(), set())
        if getattr(self, "_wheel", None) is None:
            self._wheel = WheelWatch(); self._wheel.start()          # Ctrl+scroll: the wheel can't be read any other way
        down = {v for v in range(1, 255) if P.key_down_or_pressed(v)}
        return self._gate.update(time.monotonic(), down, self._wheel.at)

    def run(self):
        while True:
            if self.off.is_set():
                time.sleep(0.2)                   # switched right off: the microphone is closed, nothing is heard at all
                continue
            try:
                self._listen()
            except Exception as e:
                # The microphone went away (unplugged, a headset switched off, the PC woke from sleep). Without this the
                # thread would end and Bubbl would sit there deaf. Say so once, then keep trying until one is back.
                self.problem = f"{type(e).__name__}: {e}"
                if not self.lost:
                    print(f"   (microphone lost: {self.problem}; trying again)")
                self.lost = True
            self.talking = False
            if self.off.is_set():
                continue
            self.reopened += 1
            try:
                import sounddevice as sd
                sd._terminate(); sd._initialize()      # look at the sound devices afresh, so a new default microphone is found
            except Exception:
                pass
            time.sleep(0.4 if self.reopened < 5 else 1.0)          # quickly at first; a missing microphone is retried every second

    def _listen(self):
        import sounddevice as sd
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME, callback=self._on_audio, device=getattr(self, "device", None)):
            floor, pre, buf, voiced, quiet, talking = 0.001, [], [], 0, 0, False      # a quiet room to begin with; it learns the real one in a few seconds
            checked, known, real_quiet, spec = 0, None, 0, None
            silent = 0
            while True:
                try:
                    frame = self._frames.get(timeout=0.5)
                    silent = 0
                    if self.lost:
                        self.lost = False; print("   (microphone back)")
                except queue.Empty:
                    frame = None
                    silent += 1
                    if silent >= 4:               # two seconds with nothing at all from the microphone (it sends every 30 ms): the stream has died quietly
                        raise OSError("the microphone stopped sending sound")
                if self.off.is_set() or getattr(self, "reopen", False):
                    self.talking = False; self.reopen = False
                    while not self._frames.empty():
                        self._frames.get_nowait()
                    return                        # leaving this block closes the microphone (and, for another microphone, opens that one)
                if frame is None:
                    continue
                rms = float(np.sqrt(np.mean(frame * frame))); self.rms = rms; self.frames_at = time.monotonic()
                if rms > SOUNDING: self.sound_at = self.frames_at        # above digital silence: the microphone is picking something up
                if self.muted.is_set():
                    pre, buf, voiced, quiet, talking = [], [], 0, 0, False
                    self.talking = False                 # what was being said when Bubbl started talking is dropped: not "still talking"
                    continue
                # Push to talk: what is said with the key held is a request. Said without it, it is only checked for the wake
                # phrase (on this PC, never shown, kept or acted on), so "Hey Bubbl" can get a reminder to hold the key (2026-12-20).
                held = self._held() if self.ptt_vk is not None else False
                if getattr(self, "_gate", None) is not None and self._gate.cancelled:
                    self._gate.cancelled = False         # another key came in during the hold (Ctrl+C): what was heard is dropped, unheard
                    if talking:
                        pre, buf, voiced, quiet, talking = [], [], 0, 0, False; self.talking = False; known = None; spec = None
                        print("   (push to talk: another key was pressed, so that was dropped)")
                    continue
                if not talking: self._keyed = held
                elif held: self._keyed = True
                keyedm = self.ptt_vk is not None and self._keyed
                both = self.ptt_vk is not None and getattr(self, "both", False)      # "Hey Bubbl or hold Ctrl": without the key, as wake phrase
                spot = self.ptt_vk is not None and not both and not self._keyed and getattr(self, "ptt_spot", None) is not None
                if keyedm or (self.ptt_vk is not None and not spot and not both):
                    loud, end_after = held, 1
                else:
                    thr = start_level(floor, getattr(self, "sensitivity", "normal")); self.thr = thr
                    loud, end_after = rms > (thr * 0.65 if talking else thr), max(10, int(self.patience / 0.03))  # a pause this long ends an utterance
                    # Once someone is talking, their quieter syllables still count (65% of the gate): his own requests from across the
                    # room peaked at 0.016 with the gate at 0.0105, and fell apart into pieces. Starting still takes the full gate.
                    if not talking:
                        floor = floor * 0.97 + rms * 0.03; self.floor = floor
                if not talking:
                    pre = (pre + [frame])[-20:]          # 0.6 s from before the start counts: a soft "Hey" before the gate opened (2026-12-18)
                    voiced = voiced + 1 if (loud or (not keyedm and rms > thr * 0.8)) else 0     # a voice just under the gate still starts, after three frames in a row
                    if voiced >= (1 if keyedm else 3):
                        talking, buf, quiet = True, list(pre), 0
                        self.talking = True; began = time.monotonic() - 0.09; spoke = began; self.last_preview = ""
                        late = self._frames.qsize() * 0.03; said = [began - late, began - late, began - late + 0.09 - 0.03 * len(pre)]      # sound still waiting to be looked at: it was said that much earlier
                        if self.on_voice and not spot: self.on_voice(True)
                    continue
                buf.append(frame)
                quiet = 0 if loud else quiet + 1
                if loud: spoke = time.monotonic(); checked = 0; said[1] = spoke - self._frames.qsize() * 0.03
                if (not keyedm and not spot and self.complete is not None and quiet in (12, 20) and quiet < end_after and checked < (1 if quiet == 12 else 2)
                        and hasattr(self.whisper, "quick") and len(buf) >= 20):
                    checked += 1                                         # at the first short pause, and once more a quarter second on: a quick listen to everything said so far
                    try:
                        try:
                            guess = self.whisper.quick(np.concatenate(buf[:len(buf) - 8]), exact=True)
                        except TypeError:
                            guess = self.whisper.quick(np.concatenate(buf[:len(buf) - 8]))     # a stand-in recogniser (tests)
                        if guess and self.on_partial:
                            self.on_partial(guess)                                 # the exact words so far, at the first pause: the bubble shows them at once
                        if guess and quiet == 20 and getattr(self.whisper, "para", None) is not None:
                            spec = (spoke, guess)                                  # the whole thing, already worked out: if nothing more is said, it is the answer
                        finished = (getattr(self, "complete_late", None) or self.complete) if quiet == 20 else self.complete
                        trails = bool(UNFINISHED.search((getattr(self, "last_preview", "") or "").rstrip(".!?, ")))   # the live words end on "of", "to", "and": more is coming
                        if guess and finished(guess) and not trails:
                            real_quiet = quiet; quiet = end_after; self.early += 1; known = guess      # a whole, known request: no need to wait out the pause
                    except Exception:
                        pass
                if len(buf) % 2 == 0 and self.on_level and not spot:
                    self.on_level(min(1.0, (rms / 0.09) ** 0.6))
                if len(buf) == 22 and quiet < 4 and self.on_voice and not spot:      # about a third of a second of it, still going: a voice, not a cough or a door
                    self.on_voice("voice")
                if self.on_partial and not spot and len(buf) >= 17 and len(buf) % 6 == 0 and quiet < 6 and not self._previewing and hasattr(self.whisper, "quick"):
                    # Show the words as they come: the first guess a fifth of a second in, then again as fast as the recogniser
                    # can turn them round (it is asked every 0.18 s and skipped while still busy), on its own thread.
                    self._previewing = True
                    snap = np.concatenate(buf)

                    def preview(audio=snap):
                        try:
                            text = self.whisper.quick(audio)
                            if text: self.last_preview = text
                            if text and self.on_partial:
                                self.on_partial(text)
                        except Exception:
                            pass
                        finally:
                            self._previewing = False
                    threading.Thread(target=preview, daemon=True).start()
                if quiet >= end_after or len(buf) > 500:  # 15 s cap
                    talking, voiced, pre = False, 0, []
                    keep = len(buf) - max(0, (real_quiet if known else quiet) - 9)          # drop the silence that ended it (all but a quarter second; ended early, only the pause it really had): quicker, and
                    audio = np.concatenate(buf[:keep]) if keep >= 12 else None   # silence is where the recogniser makes words up
                    if spot:                                     # push to talk, no key held: only "was that the wake phrase?", then forgotten
                        self.talking = False; known = None; spec = None
                        try:
                            said = self.whisper.quick(audio) if (audio is not None and hasattr(self.whisper, "quick")) else ""
                            if said: self.ptt_spot(said)
                        except Exception:
                            pass
                        continue
                    # A request already understood from the quick listen is taken as heard: the full listen would only say it again, half a second later.
                    ended = time.monotonic(); self.talking = False
                    if self.on_voice: self.on_voice(False)          # the bubble says "heard you" now, before the words are worked out
                    reuse = spec[1] if (spec and spec[0] == spoke and not known) else None      # nothing said since the 0.6 s listen: no second decode
                    text = known or reuse or (self.whisper.transcribe(audio) if audio is not None else "")
                    spec = None
                    self.timing = {"spoke": spoke, "ended": ended, "decoded": time.monotonic(), "early": bool(known)}   # for the per-stage timing line
                    self.early_last = bool(known)
                    known = None
                    if audio is not None:
                        self.last_level = float(np.sqrt(np.mean(audio * audio)))        # how loud it was, for "Test my mic"
                    self.span = tuple(said)
                    if self.on_utterance and audio is not None:
                        try: self.on_utterance(text, audio, dict(getattr(self.whisper, "last", {}) or {}))
                        except Exception: pass
                    if not text:
                        self.heard.put("")      # a cough or a door: lets the app settle the bubble again
                        continue
                    if self._keyed and self.ptt_vk is not None:
                        text = Heard(text); text.keyed = True        # said with the key held: addressed to Bubbl, no name needed
                    self.sounds[text] = audio; self.marks[text] = (began, spoke)
                    for old in list(self.sounds)[:-6]:
                        del self.sounds[old]; self.marks.pop(old, None)
                    if self.busy.is_set() and STOP.match(text):
                        self.stop.set()
                    else:
                        self.heard.put(text)

    def better(self, text):
        """What was heard as `text`, listened to again with the larger model. None if it cannot be done."""
        audio = self.sounds.get(text)
        return self.whisper.careful(audio) if audio is not None and hasattr(self.whisper, "careful") else None

    def next(self, timeout=None):
        try:
            return self.heard.get(timeout=timeout)
        except queue.Empty:
            return None


import os as _os
from platforms import P

VOICE_DIR = _os.path.join(P.data_root(), "Bubbl", "voices")
KOKORO_FILES = {"kokoro-v1.0.int8.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
                "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"}
# The optional voices. Each is an original blend of Kokoro's open voices (Apache 2.0, runs on this PC), with a Windows voice
# tuned the same way (pitch and pace) to stand in until the natural voices are fetched.
VOICES = {
    "deep": {"blend": {"am_onyx": 0.6, "am_michael": 0.4}, "speed": 0.88, "sapi": ("David", -7, -2), "mac": ("Daniel", -2), "sample": "Hello. I'm the deep narrator voice. Slow, low, and in no hurry at all."},
    "warm": {"blend": {"af_heart": 0.6, "af_nicole": 0.4}, "speed": 0.95, "sapi": ("Zira", -2, -1), "mac": ("Samantha", -1), "sample": "Hi, it's me. I'll be right here whenever you need something."},
    "bright": {"blend": {"af_bella": 0.7, "af_sky": 0.3}, "speed": 1.05, "sapi": ("Zira", 3, 1), "mac": ("Karen", 0), "sample": "Hey! Bright helper here. Tell me what to do and I'm on it."},
    "storyteller": {"blend": {"bm_george": 0.7, "bm_fable": 0.3}, "speed": 0.94, "sapi": ("David", -3, -1), "mac": ("Moira", -1), "sample": "Good evening. Shall we begin? I'll read it out, nice and steady."},
    "gentle": {"blend": {"bf_emma": 0.7, "bf_isabella": 0.3}, "speed": 0.96, "sapi": ("Zira", 0, -1), "mac": ("Tessa", -1), "sample": "Hello there. I'm the gentle guide. We'll take it one step at a time."},
}


def _xml(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def chosen_voice():
    try:
        import json
        with open(_os.path.join(_os.path.dirname(VOICE_DIR), "settings.json"), encoding="utf-8") as f:
            v = json.load(f).get("voice", "windows")
        return v if v in VOICES else "windows"
    except Exception:
        return "windows"


def natural_ready():
    """True when the natural voices can speak here: the kokoro-onnx library and both model files."""
    try:
        import kokoro_onnx  # noqa: F401
    except Exception:
        return False
    return all(_os.path.exists(_os.path.join(VOICE_DIR, n)) and _os.path.getsize(_os.path.join(VOICE_DIR, n)) > 1_000_000 for n in KOKORO_FILES)


def fetch_natural(progress=lambda text: None):
    """Fetch the natural voice files once (about 115 MB) from the kokoro-onnx releases on GitHub. True when they are there."""
    import urllib.request
    _os.makedirs(VOICE_DIR, exist_ok=True)
    for name, url in KOKORO_FILES.items():
        dest = _os.path.join(VOICE_DIR, name)
        if _os.path.exists(dest) and _os.path.getsize(dest) > 1_000_000:
            continue
        progress(f"Fetching the natural voices ({name})...")
        try:
            urllib.request.urlretrieve(url, dest + ".part"); _os.replace(dest + ".part", dest)
        except Exception as e:
            print(f"   (voices: could not fetch {name}: {type(e).__name__})"); return False
    return True


HUSH = [lambda: False]           # True while someone is filming: replies show in the bubble and aren't spoken


class Mouth:
    """Spoken replies. Windows' built-in speech (SAPI) unless a natural voice is chosen in Settings and ready. The listener is
    muted while it talks so it can't hear itself."""

    def __init__(self, listener=None):
        self.listener = listener
        self.voice = None
        self._kokoro = None; self._fetching = False
        # Replies are spoken on a thread of their own, so a reply never holds up the request (or the next one): on
        # 2026-12-18 a stalled Windows voice kept "what time is it" waiting 29 s, deaf, until the mouse moved. The thread
        # owns its own Windows voice (a COM object belongs to the thread that made it); the newest reply wins.
        self._q = queue.Queue(); self._ready = threading.Event(); self.speaking = False
        threading.Thread(target=self._speaker, daemon=True).start()
        self._ready.wait(5.0)

    def _speaker(self):
        try:
            self.voice = P.speech_voice()                        # Windows: SAPI's SpVoice, made on (and owned by) this thread
            self.voice.Rate = 2
            self._default_token = self.voice.Voice
        except Exception:
            pass
        self._ready.set()
        try:                                                       # the natural voice, if chosen, loaded now (not on the first reply)
            natural = chosen_voice() in VOICES and natural_ready() and bool(self._natural())
        except Exception:
            natural = False
        print(f"   speech: voice ready ({'natural' if natural else P.os_label})")
        while True:
            text, done = self._q.get()
            while not self._q.empty():                           # several queued: only the newest is worth saying
                if done: done.set()
                text, done = self._q.get_nowait()
            try:
                self.speaking = True; self._say_now(text)
            except Exception as e:
                print(f"   (speech: {type(e).__name__}: {e})")
            finally:
                self.speaking = False
                if done: done.set()

    stopped = False      # set by "stop reading" (or anything else that wants the talking to end now)

    def hush(self):
        self.stopped = True                                       # the speaking thread sees it within a tenth of a second and stops
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    def _sapi_for(self, vid):
        """Pick the Windows voice for a preset, and say how to speak: (xml prefix, xml suffix)."""
        if vid not in VOICES or not self.voice:
            try:
                if getattr(self, "_default_token", None) is not None or P.name == "mac": self.voice.Voice = self._default_token   # a Mac's default is None: the system's own voice
                if P.name == "mac": self.voice.Rate = 2                                 # a preset's pace is undone too
            except Exception:
                pass
            return "", ""
        name, pitch, rate = VOICES[vid]["sapi"]
        if P.name == "mac":
            # a Mac has no Zira or David, and `say` takes no pitch: a Mac voice of the same kind, at the preset's pace
            name, rate = VOICES[vid].get("mac", ("", 0))
            try:
                self.voice.Voice = next((t for t in self.voice.GetVoices() if t.name == name), None) or self._default_token
                self.voice.Rate = 2 + rate
            except Exception:
                pass
            return "", ""
        try:
            for tok in self.voice.GetVoices():
                if name.lower() in tok.GetDescription().lower():
                    self.voice.Voice = tok; break
        except Exception:
            pass
        return f'<pitch absmiddle="{pitch}"><rate absspeed="{rate}">', "</rate></pitch>"

    def _natural(self):
        if self._kokoro is None and natural_ready():
            try:
                from kokoro_onnx import Kokoro
                self._kokoro = Kokoro(_os.path.join(VOICE_DIR, "kokoro-v1.0.int8.onnx"), _os.path.join(VOICE_DIR, "voices-v1.0.bin"))
            except Exception as e:
                print(f"   (voices: {type(e).__name__}: {e})"); self._kokoro = False
        return self._kokoro or None

    def _speak_natural(self, text, vid):
        """Speak with the natural voice: made a sentence or two at a time so it starts quickly; Escape, a mouse move or stop ends it."""
        import sounddevice as sd
        k = self._natural(); cfg = VOICES[vid]
        style = sum(w * k.get_voice_style(n) for n, w in cfg["blend"].items())
        x0, y0 = P.cursor_pos()
        for chunk in re.findall(r"[^.!?]+[.!?]*", text) or [text]:
            if not chunk.strip():
                continue
            audio, rate = k.create(chunk.strip(), voice=style, speed=cfg["speed"], lang="en-gb" if vid in ("storyteller", "gentle") else "en-us")
            sd.play(audio, rate); end = time.monotonic() + len(audio) / rate
            while time.monotonic() < end:
                time.sleep(0.05); x, y = P.cursor_pos()
                if P.is_key_down(0x1B) or abs(x - x0) + abs(y - y0) > 60 or self.stopped:
                    sd.stop(); self.stopped = False; return
        sd.wait()

    def get_ready(self, progress=lambda text: None):
        """Fetch the natural voices if a natural one is chosen and they are not here yet (once, in the background)."""
        if chosen_voice() == "windows" or natural_ready() or self._fetching:
            return
        try:
            import kokoro_onnx  # noqa: F401
        except Exception:
            return                                            # no library: the tuned Windows voice speaks instead
        self._fetching = True
        def go():
            try: fetch_natural(progress)
            finally: self._fetching = False
        threading.Thread(target=go, daemon=True).start()

    def sample(self):
        """Settings > Hear it: a line in the chosen voice."""
        vid = chosen_voice()
        self.get_ready()
        self.say(VOICES[vid]["sample"] if vid in VOICES else f"Hello. This is the {P.os_label} voice, built in.")

    def say(self, text, wait=False):
        """Speak in the background (the newest reply cuts off an older one); wait=True only where the words must come first
        (headphone narration before the click it describes). Never longer than the words need: a stalled voice is stopped."""
        if not text or HUSH[0]() or (not self.voice and not natural_ready()):
            return
        if self.speaking:
            self.stopped = True                                   # a new reply: the old one stops now
        done = threading.Event() if wait else None
        self._q.put((text, done))
        if done:
            done.wait(30 + len(text) / 8)

    def _say_now(self, text):
        self.stopped = False
        if self.listener:
            self.listener.muted.set()
        try:
            vid = chosen_voice()
            if vid in VOICES and self._natural():
                try:
                    self._speak_natural(text, vid); return
                except Exception as e:
                    print(f"   (natural voice failed, Windows voice instead: {type(e).__name__}: {e})")
            if not self.voice:
                return
            pre, post = self._sapi_for(vid)
            # Spoken in the background and watched: pressing Escape or moving the mouse stops it at once, so reading a long
            # page aloud never holds the PC hostage. (The microphone is closed while it speaks, so it cannot hear itself.)
            self.voice.Speak(pre + _xml(text) + post if pre else text, 1 | (8 if pre else 0))       # 8 = the text is SAPI XML
            x0, y0 = P.cursor_pos()
            cap = time.monotonic() + 3.0 + 2.0 * (0.5 + 0.45 * len(text.split()))        # twice what the words need, and a little
            while not self.voice.WaitUntilDone(80):
                if time.monotonic() > cap:
                    print("   (speech: the Windows voice stalled, so it was stopped)")
                    self.voice.Speak("", 2); break
                x, y = P.cursor_pos()
                if P.is_key_down(0x1B) or abs(x - x0) + abs(y - y0) > 60 or self.stopped:
                    self.voice.Speak("", 2); self.stopped = False; break       # purge: stop talking now
        finally:
            if self.listener:
                time.sleep(0.15)
                self.listener.muted.clear()
