"""The Mac's own voice, shaped like Windows' SAPI SpVoice, which voice.Mouth was written against.

It runs `say`, the system's speech command: it uses the voice chosen in System Settings > Accessibility > Spoken Content
(or one named), needs no permission and no extra library, and speaking stops the moment the process is ended.

    Rate              SAPI's -10..10, about 10 % a step; 0 is the system's own rate
    Voice             a token: the default (None) or one of GetVoices()
    GetVoices()       tokens with GetDescription(), like SAPI's
    Speak(text, f)    f & 1 in the background, f & 2 stop what is being said first, f & 8 the text is SAPI XML (the tags
                      are dropped; the words are said)
    WaitUntilDone(ms) True once it has finished speaking
"""
import html
import re
import subprocess
import time

BASE_WPM = 185        # roughly what `say` uses when given no rate


class VoiceToken:
    def __init__(self, name, lang=""):
        self.name, self.lang = name, lang

    def GetDescription(self):
        return f"{self.name} ({self.lang})" if self.lang else self.name

    def __eq__(self, other):
        return isinstance(other, VoiceToken) and other.name == self.name

    def __hash__(self):
        return hash(self.name)


class MacVoice:
    def __init__(self):
        self.Rate = 0
        self.Voice = None
        self._proc = None
        self._voices = None

    def GetVoices(self):
        if self._voices is None:
            self._voices = []
            try:
                out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=10).stdout
            except Exception:
                out = ""
            for line in out.splitlines():
                m = re.match(r"^(.+?)\s{2,}([a-z]{2}_[A-Z0-9]{2,3})\s+#", line)
                if m:
                    self._voices.append(VoiceToken(m.group(1).strip(), m.group(2)))
        return list(self._voices)

    def _stop(self):
        p, self._proc = self._proc, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(1.0)
            except subprocess.TimeoutExpired:
                p.kill()

    def Speak(self, text, flags=0):
        if flags & 2 or self._proc is not None:
            self._stop()
        if not text:
            return
        if flags & 8:
            text = html.unescape(re.sub(r"<[^>]+>", " ", text))
        cmd = ["say", "-r", str(int(BASE_WPM * (1.1 ** max(-10, min(10, int(self.Rate))))))]
        if isinstance(self.Voice, VoiceToken):
            cmd += ["-v", self.Voice.name]
        # the words go in on stdin: never read as options, whatever they start with
        self._proc = subprocess.Popen(cmd + ["-f", "-"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self._proc.stdin.write(text.encode("utf-8")); self._proc.stdin.close()
        except OSError:
            pass
        if not flags & 1:
            self.WaitUntilDone(-1)

    def WaitUntilDone(self, ms):
        p = self._proc
        if p is None:
            return True
        end = None if ms is None or ms < 0 else time.monotonic() + ms / 1000.0
        while p.poll() is None:
            if end is not None and time.monotonic() >= end:
                return False
            time.sleep(0.02)
        return True
