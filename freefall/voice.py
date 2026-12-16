"""Ears and mouth: microphone -> utterances -> local Whisper text, and short spoken replies.

Everything runs on this PC. Nothing is recorded to disk and no audio leaves the machine.
"""
import ctypes
import queue
import re
import threading
import time

import numpy as np

RATE = 16000
FRAME = 480  # 30 ms

# "Hey FreeFall" / "OK FreeFall", plus the ways speech recognition tends to spell it.
WAKE = re.compile(r"^\W*(?:ok|okay|o\.?k\.?|hey|hay|hi)[\s,]*"
                  r"(?:free[\s-]?fall|free[\s-]?fal|freefalls|free[\s-]?full|free[\s-]?foal|three[\s-]?fall|freefold|pre[\s-]?fall)\b[\s,.!?:]*",
                  re.I)
# The name on its own ("FreeFall, dim my screen"). Only counts once the full phrase has been said in this run, so a room
# that happens to mention free fall cannot start it.
NAME = re.compile(r"^\W*(?:free[\s-]?fall|free[\s-]?fal|freefalls|free[\s-]?full|free[\s-]?foal|three[\s-]?fall|freefold|pre[\s-]?fall)\b(?!\W*(?:settings?|faq|menu|help|setup)\b)[\s,.!?:]*", re.I)
STOP = re.compile(r"^\W*(?:stop|cancel|abort|never ?mind|hold on|wait)\b", re.I)
# A sentence that stops on one of these is not finished: wait for the rest instead of acting on half of it.
UNFINISHED = re.compile(r"(?:\b(?:and|then|to|into|in|on|the|a|an|my|with|for|of|type|click|press|open|say|that|also|plus)|,)\W*$", re.I)
# While it is already working, or just after a command, speech that starts like this counts as the next instruction
# without the wake phrase. Ordinary conversation in the room does not.
COMMANDISH = re.compile(r"^\W*(?:and |then |also |now |next |please )*(?:click|press|hit|tap|type|write|scroll|open|close|switch|go|select|choose|"
                        r"show|find|read|undo|save|copy|paste|search|improve)\b", re.I)   # questions still need the wake phrase
YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|confirm|do it|go ahead|sure|okay|ok)\b", re.I)


def strip_wake(text, name=False):
    """('click save', True) for 'Hey FreeFall, click Save.'; (text, False) when the wake phrase is missing.
    With name=True, 'FreeFall, click Save' counts as well."""
    m = WAKE.match(text) or (NAME.match(text) if name else None)
    if not m:
        return text.strip(), False
    return text[m.end():].strip(), True


# Words the recogniser makes up over silence at the end of a sentence. They are never something someone said to FreeFall.
MADE_UP = re.compile(r"(?:\s*(?:we'?ll see you [^.!?]{0,40}|i'?ll see you (?:next|in the next)[^.!?]{0,30}|thanks?(?: you)?(?: so much)? for watching[^.!?]*"
                     r"|(?:please )?(?:like and )?subscribe[^.!?]*|see you next time)[.!?]*\s*$)|(?:(?<=[.!?])\s+(?:you|people|bye|okay|so)[.!?]*\s*$)|(?:(?:\s*\.){2,}\s*$)", re.I)


STRAY = re.compile(r"(?<=[.!?])\s+[a-z][a-z' ]{0,12}[.!?]*$")      # a few lower-case words tacked on after the sentence ended ("... into Claude. a lot")


def tidy(text):
    for _ in range(3):
        text = STRAY.sub("", MADE_UP.sub("", text).strip()).strip()
    return text


class Whisper:
    def __init__(self, size="base.en"):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(size, device="cpu", compute_type="int8")
        self.prompt = "Hey FreeFall, type into Claude. OK FreeFall, click Save."     # what it expects to hear; the app names on screen are added as they change
        self.detail = False        # True: also keep each word with its timing and how sure the model was
        self.last = {}
        self.lock = threading.Lock()     # one transcription at a time: the live preview must never hold up the real one for long
        # A second, much smaller model just for the words shown while you are still talking: three times quicker, a little
        # less exact. What FreeFall acts on always comes from the main model. Loaded in the background (it is fetched once,
        # about 75 MB); until it is ready, or if it cannot be had, the main model does both jobs.
        self.fast = None; self.fast_lock = threading.Lock()
        # And a third, larger one for when the words themselves matter: text being dictated, or a request about to go to an AI.
        # About three times slower than the main model and noticeably more exact. Fetched once (about 460 MB), in the background.
        self.best = None; self.best_lock = threading.Lock()
        if size != "tiny.en":
            threading.Thread(target=self._load_fast, daemon=True).start()
        if size in ("base.en", "tiny.en"):
            threading.Thread(target=self._load_best, daemon=True).start()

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

    def quick(self, audio):
        """A fast first guess at what is being said, for showing while the person is still talking. None if busy."""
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


class Listener(threading.Thread):
    """Background thread. Cuts the mic stream into utterances and transcribes them.

    Text goes to .heard. While .busy is set, a spoken "stop" sets .stop instead, so you can
    interrupt an action in progress without the wake phrase.
    """

    def __init__(self, whisper, ptt_vk=None, patience=1.0):
        super().__init__(daemon=True)
        self.whisper = whisper
        self.ptt_vk = ptt_vk          # hold this key to talk; None = always listening
        self.patience = patience      # seconds of quiet that count as "finished talking"
        self.on_voice = None          # called with True when sound starts, "voice" once it has gone on long enough to be speech, False when it stops
        self.on_level = None          # called with the loudness, 0..1, several times a second while sound is coming in
        self.on_partial = None        # called with the words so far, while the person is still talking
        self.talking = False          # True from the moment sound starts until that utterance has been turned into words
        self.off = threading.Event()  # set: the microphone is closed and nothing is heard (mute, with "stop listening completely" on)
        self.sounds = {}              # the last few things heard, with their sound, so one can be listened to again more carefully
        self.marks = {}               # and when each began and ended (seconds, on the monotonic clock)
        self.gate = 0.012             # sound quieter than this is never speech; the setup chat sets it for the room and the voice
        self.floor = 0.004            # how loud the room is when nobody is talking, kept up to date
        self._previewing = False
        self.on_utterance = None      # called with (text, audio, detail) for everything it transcribes, command or not
        self.heard = queue.Queue()
        self.busy = threading.Event()
        self.stop = threading.Event()
        self.muted = threading.Event()  # set while FreeFall itself is speaking
        self.lost = False             # True while the microphone cannot be opened or has gone quiet; it keeps trying
        self.problem = ""             # why, in the system's words
        self.reopened = 0             # how many times the microphone has been opened again
        self._frames = queue.Queue()

    def _on_audio(self, indata, frames, t, status):
        self._frames.put(indata[:, 0].copy())

    def _held(self):
        return bool(ctypes.windll.user32.GetAsyncKeyState(self.ptt_vk) & 0x8000)

    def run(self):
        while True:
            if self.off.is_set():
                time.sleep(0.2)                   # switched right off: the microphone is closed, nothing is heard at all
                continue
            try:
                self._listen()
            except Exception as e:
                # The microphone went away (unplugged, a headset switched off, the PC woke from sleep). Without this the
                # thread would end and FreeFall would sit there deaf. Say so once, then keep trying until one is back.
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
            time.sleep(1.0)

    def _listen(self):
        import sounddevice as sd
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME, callback=self._on_audio, device=getattr(self, "device", None)):
            floor, pre, buf, voiced, quiet, talking = 0.004, [], [], 0, 0, False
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
                    if silent >= 8:               # four seconds with nothing at all from the microphone: the stream has died quietly
                        raise OSError("the microphone stopped sending sound")
                if self.off.is_set():
                    self.talking = False
                    while not self._frames.empty():
                        self._frames.get_nowait()
                    return                        # leaving this block closes the microphone
                if frame is None:
                    continue
                if self.muted.is_set():
                    pre, buf, voiced, quiet, talking = [], [], 0, 0, False
                    continue
                rms = float(np.sqrt(np.mean(frame * frame)))
                if self.ptt_vk is not None:
                    loud, end_after = self._held(), 1
                else:
                    loud, end_after = rms > max(self.gate, floor * 3.5), max(10, int(self.patience / 0.03))  # a pause this long ends an utterance
                    if not talking:
                        floor = floor * 0.97 + rms * 0.03; self.floor = floor
                if not talking:
                    pre = (pre + [frame])[-10:]
                    voiced = voiced + 1 if loud else 0
                    if voiced >= (1 if self.ptt_vk is not None else 3):
                        talking, buf, quiet = True, list(pre), 0
                        self.talking = True; began = time.monotonic() - 0.09; spoke = began
                        if self.on_voice: self.on_voice(True)
                    continue
                buf.append(frame)
                quiet = 0 if loud else quiet + 1
                if loud: spoke = time.monotonic()
                if len(buf) % 2 == 0 and self.on_level:
                    self.on_level(min(1.0, (rms / 0.09) ** 0.6))
                if len(buf) == 22 and quiet < 4 and self.on_voice:      # about a third of a second of it, still going: a voice, not a cough or a door
                    self.on_voice("voice")
                if self.on_partial and len(buf) >= 17 and len(buf) % 6 == 0 and quiet < 6 and not self._previewing and hasattr(self.whisper, "quick"):
                    # Show the words as they come: the first guess a fifth of a second in, then again as fast as the recogniser
                    # can turn them round (it is asked every 0.18 s and skipped while still busy), on its own thread.
                    self._previewing = True
                    snap = np.concatenate(buf)

                    def preview(audio=snap):
                        try:
                            text = self.whisper.quick(audio)
                            if text and self.on_partial:
                                self.on_partial(text)
                        except Exception:
                            pass
                        finally:
                            self._previewing = False
                    threading.Thread(target=preview, daemon=True).start()
                if quiet >= end_after or len(buf) > 500:  # 15 s cap
                    talking, voiced, pre = False, 0, []
                    keep = len(buf) - max(0, quiet - 9)          # drop the silence that ended it (all but a quarter second): quicker, and
                    audio = np.concatenate(buf[:keep]) if keep >= 12 else None   # silence is where the recogniser makes words up
                    text = self.whisper.transcribe(audio) if audio is not None else ""
                    self.talking = False
                    if self.on_voice: self.on_voice(False)
                    if self.on_utterance and audio is not None:
                        try: self.on_utterance(text, audio, dict(getattr(self.whisper, "last", {}) or {}))
                        except Exception: pass
                    if not text:
                        self.heard.put("")      # a cough or a door: lets the app settle the bubble again
                        continue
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


class Mouth:
    """Windows' built-in speech (SAPI). The listener is muted while it talks so it can't hear itself."""

    def __init__(self, listener=None):
        self.listener = listener
        self.voice = None
        try:
            import comtypes.client
            self.voice = comtypes.client.CreateObject("SAPI.SpVoice")
            self.voice.Rate = 2
        except Exception:
            pass

    def say(self, text):
        if not self.voice or not text:
            return
        if self.listener:
            self.listener.muted.set()
        try:
            self.voice.Speak(text, 0)
        finally:
            if self.listener:
                time.sleep(0.15)
                self.listener.muted.clear()
