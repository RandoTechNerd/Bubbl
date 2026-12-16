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
STOP = re.compile(r"^\W*(?:stop|cancel|abort|never ?mind|hold on|wait)\b", re.I)
# A sentence that stops on one of these is not finished: wait for the rest instead of acting on half of it.
UNFINISHED = re.compile(r"(?:\b(?:and|then|to|into|in|on|the|a|an|my|with|for|of|type|click|press|open|say|that|also|plus)|,)\W*$", re.I)
# While it is already working, or just after a command, speech that starts like this counts as the next instruction
# without the wake phrase. Ordinary conversation in the room does not.
COMMANDISH = re.compile(r"^\W*(?:and |then |also |now |next |please )*(?:click|press|hit|tap|type|write|scroll|open|close|switch|go|select|choose|"
                        r"show|find|read|undo|save|copy|paste|search|improve)\b", re.I)   # questions still need the wake phrase
YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|confirm|do it|go ahead|sure|okay|ok)\b", re.I)


def strip_wake(text):
    """('click save', True) for 'Hey FreeFall, click Save.'; (text, False) when the wake phrase is missing."""
    m = WAKE.match(text)
    if not m:
        return text.strip(), False
    return text[m.end():].strip(), True


class Whisper:
    def __init__(self, size="base.en"):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(size, device="cpu", compute_type="int8")
        self.detail = False        # True: also keep each word with its timing and how sure the model was
        self.last = {}

    def transcribe(self, audio):
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False,
                                            word_timestamps=self.detail, initial_prompt="Hey FreeFall, click Save. OK FreeFall, scroll down.")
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
        self.on_voice = None          # called with True when speech starts and False when it stops, so the bubble can show it
        self.on_utterance = None      # called with (text, audio, detail) for everything it transcribes, command or not
        self.heard = queue.Queue()
        self.busy = threading.Event()
        self.stop = threading.Event()
        self.muted = threading.Event()  # set while FreeFall itself is speaking
        self._frames = queue.Queue()

    def _on_audio(self, indata, frames, t, status):
        self._frames.put(indata[:, 0].copy())

    def _held(self):
        return bool(ctypes.windll.user32.GetAsyncKeyState(self.ptt_vk) & 0x8000)

    def run(self):
        import sounddevice as sd
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME, callback=self._on_audio):
            floor, pre, buf, voiced, quiet, talking = 0.004, [], [], 0, 0, False
            while True:
                frame = self._frames.get()
                if self.muted.is_set():
                    pre, buf, voiced, quiet, talking = [], [], 0, 0, False
                    continue
                rms = float(np.sqrt(np.mean(frame * frame)))
                if self.ptt_vk is not None:
                    loud, end_after = self._held(), 1
                else:
                    loud, end_after = rms > max(0.012, floor * 3.5), max(10, int(self.patience / 0.03))  # a pause this long ends an utterance
                    if not talking:
                        floor = floor * 0.97 + rms * 0.03
                if not talking:
                    pre = (pre + [frame])[-10:]
                    voiced = voiced + 1 if loud else 0
                    if voiced >= (1 if self.ptt_vk is not None else 3):
                        talking, buf, quiet = True, list(pre), 0
                        if self.on_voice: self.on_voice(True)
                    continue
                buf.append(frame)
                quiet = 0 if loud else quiet + 1
                if quiet >= end_after or len(buf) > 500:  # 15 s cap
                    talking, voiced, pre = False, 0, []
                    audio = np.concatenate(buf) if len(buf) >= 12 else None
                    text = self.whisper.transcribe(audio) if audio is not None else ""
                    if self.on_voice: self.on_voice(False)
                    if self.on_utterance and audio is not None:
                        try: self.on_utterance(text, audio, dict(getattr(self.whisper, "last", {}) or {}))
                        except Exception: pass
                    if not text:
                        self.heard.put("")      # a cough or a door: lets the app settle the bubble again
                        continue
                    if self.busy.is_set() and STOP.match(text):
                        self.stop.set()
                    else:
                        self.heard.put(text)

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
