"""Dev-mode records: every request with screenshots and a readable log, and what was heard but not used."""
import json
import os
import re
import time
import freefall as ff
from platforms import P


KEEP_REQUESTS = 300


class Tee:
    """Sends everything printed during a request to the usual place and into a list, so the recording has it."""
    def __init__(self, real):
        self.real, self.lines = real, []

    def write(self, text):
        if self.real:
            try:
                self.real.write(text)
            except Exception:
                pass
        self.lines.append(text)

    def flush(self):
        if self.real:
            try:
                self.real.flush()
            except Exception:
                pass


# A window whose title looks like it holds keys or passwords: while one is on screen, the dev pictures are grey instead
# (2026-12-20: a Notepad "gemini.env.txt" with an API key in it was in the before, after and filmstrip pictures).
SECRET_TITLE = re.compile(r"\.env\b|\benv\.txt|\bsecrets?\b|\bpasswords?\b|\bpasswd\b|\bcredentials?\b|\btokens?\b|api[ _-]?keys?\b|\bkeys?\.(?:txt|json|pem)|\.pem\b|\.key\b|\.kdbx\b|\bkeepass|\b1password\b|\bbitwarden\b|\blastpass\b", re.I)


def secret_on_screen():
    """The title of a visible window that looks like it holds secrets, or ''."""
    try:
        import screen
        return next((t for _, t in screen.list_windows() if t and SECRET_TITLE.search(t)), "")
    except Exception:
        return ""


def _grey(size, note):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, (58, 62, 70)); d = ImageDraw.Draw(im)
    d.text((16, 16), note, fill=(220, 226, 234)); return im


def grab_screen(path):
    """Save a reduced picture of the whole screen. Good enough to see what happened, small enough to keep hundreds."""
    try:
        from PIL import ImageGrab
        if secret_on_screen():
            _grey((1700, 956), "Not pictured: a window that looks like it holds keys or passwords was on screen.").save(path, "JPEG", quality=72)
            return os.path.basename(path)
        im = P.screen_grab(all_screens=False).convert("RGB")
        im.thumbnail((1700, 1700))
        im.save(path, "JPEG", quality=72)
        return os.path.basename(path)
    except Exception:
        return None


class Filmstrip:
    """The nearest thing to a video of a request: frames of the screen taken a few times a second while it runs,
    laid out in one picture with the time on each, so the whole action can be seen at a glance."""

    def __init__(self, every=0.3, limit=120):
        import threading
        self.frames, self.every, self.limit, self.t0 = [], every, limit, time.perf_counter()
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._shoot, daemon=True)
        self.thread.start()

    def _shoot(self):
        from PIL import ImageGrab
        while not self.done.is_set() and len(self.frames) < self.limit:
            try:
                if secret_on_screen():
                    im = _grey((640, 360), "Not pictured: keys or passwords on screen")
                else:
                    im = P.screen_grab(all_screens=False).convert("RGB")
                im.thumbnail((640, 640))
                self.frames.append((time.perf_counter() - self.t0, im))
            except Exception:
                pass
            self.done.wait(self.every)

    def save(self, path, tiles=12):
        self.done.set(); self.thread.join(2)
        if not self.frames:
            return None
        try:
            from PIL import Image, ImageDraw
            n = min(tiles, len(self.frames)); picks = [self.frames[round(i * (len(self.frames) - 1) / max(1, n - 1))] for i in range(n)]
            w, h = picks[0][1].size; cols = 4; rows = (n + cols - 1) // cols
            sheet = Image.new("RGB", (w * cols, h * rows), (6, 8, 12)); d = ImageDraw.Draw(sheet)
            for i, (t, im) in enumerate(picks):
                x, y = (i % cols) * w, (i // cols) * h
                sheet.paste(im, (x, y)); d.rectangle((x, y, x + 78, y + 22), fill=(6, 8, 12)); d.text((x + 6, y + 4), f"{t:5.1f} s", fill=(238, 243, 249))
            sheet.save(path, "JPEG", quality=70)
            return os.path.basename(path)
        except Exception:
            return None


# ------------------------------------------------------------------ the last hour, on this PC only
# Everything the microphone turned into words is kept here for one hour (sound and words), so "type what I said a
# minute ago" works, then deleted. It is the only place speech not said to Bubbl is kept, it never leaves the PC, and
# none of it is sent anywhere unless the person asks for it. Settings > Microphone > "Clear recent audio now".
RECENT_FOR = 3600.0


def recent_dir():
    return os.path.join(os.path.dirname(ff.SETTINGS_FILE), "recent")


def keep_recent(text, audio, woke=False, now=None):
    try:
        import wave
        import numpy as np
        now = time.time() if now is None else now; d = recent_dir(); os.makedirs(d, exist_ok=True)
        stem = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f"-{int(now * 1000) % 1000:03d}"
        if audio is not None and len(audio):
            with wave.open(os.path.join(d, stem + ".wav"), "wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000)
                f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        with open(os.path.join(d, "recent.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": now, "text": text, "woke": bool(woke), "audio": stem + ".wav" if audio is not None and len(audio) else None}) + "\n")
    except Exception:
        pass


def prune_recent(now=None, keep=RECENT_FOR):
    """Delete everything in the recent folder older than an hour. Returns how many entries went."""
    now = time.time() if now is None else now; d = recent_dir(); gone = 0
    try:
        path = os.path.join(d, "recent.jsonl")
        rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()] if os.path.exists(path) else []
        keep_rows = [r for r in rows if now - float(r.get("t", 0)) < keep]; gone = len(rows) - len(keep_rows)
        if gone:
            with open(path, "w", encoding="utf-8") as f:
                f.write("".join(json.dumps(r) + "\n" for r in keep_rows))
        wanted = {r.get("audio") for r in keep_rows}
        for n in os.listdir(d) if os.path.isdir(d) else []:
            if n.endswith(".wav") and n not in wanted:
                os.remove(os.path.join(d, n))
    except Exception:
        pass
    return gone


# Dev pictures (before, after, filmstrip) are kept an hour too. Only pictures listed here as written by Bubbl are ever
# deleted: anything older, or kept on purpose, is left alone.
PICTURES_FOR = 3600.0


def pictures_list():
    return os.path.join(ff.SESSIONS, "pictures.jsonl")


def note_pictures(paths, now=None):
    now = time.time() if now is None else now
    try:
        os.makedirs(ff.SESSIONS, exist_ok=True)
        with open(pictures_list(), "a", encoding="utf-8") as f:
            for p in paths:
                if p: f.write(json.dumps({"t": now, "path": os.path.abspath(p)}) + "\n")
    except Exception:
        pass


def prune_pictures(now=None, keep=PICTURES_FOR):
    """Delete the dev pictures Bubbl wrote more than an hour ago. Returns how many went."""
    now = time.time() if now is None else now; gone = 0
    try:
        path = pictures_list()
        rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()] if os.path.exists(path) else []
        keep_rows = []
        for r in rows:
            if now - float(r.get("t", 0)) >= keep:
                try:
                    if os.path.exists(r["path"]): os.remove(r["path"]); gone += 1
                except OSError:
                    keep_rows.append(r)
            else:
                keep_rows.append(r)
        if len(keep_rows) != len(rows):
            with open(path, "w", encoding="utf-8") as f:
                f.write("".join(json.dumps(r) + "\n" for r in keep_rows))
    except Exception:
        pass
    return gone


def clear_recent():
    """Settings > Microphone > Clear recent audio now: everything in the recent folder, gone."""
    d = recent_dir()
    for n in os.listdir(d) if os.path.isdir(d) else []:
        try: os.remove(os.path.join(d, n))
        except OSError: pass


def log_utterance(text, audio, detail, keep_audio=True):
    """Everything the microphone picked up and how it was understood, word by word. The sound itself is kept too
    (dev mode only), so a mishearing can be re-examined later."""
    try:
        import wave
        import numpy as np
        day = os.path.join(ff.SESSIONS, time.strftime("%Y-%m-%d")); heard = os.path.join(day, "heard")
        os.makedirs(heard, exist_ok=True)
        stem = time.strftime("%H%M%S")
        level = float(np.sqrt(np.mean(audio * audio))); clip = None
        # Only what was said to Bubbl (the wake phrase, or a follow-up it took) is kept as words and sound. Anything else
        # is counted, never written: unless "keep missed clips for debugging" is on (off unless chosen, dev only).
        from voice import strip_wake
        mine = bool(strip_wake(text or "")[1]) or bool(re.match(r"^\W*(?:bubbl|bubble|bubbles)\b", text or "", re.I))
        missed_ok = bool(ff.load_settings().get("keep_missed_clips"))
        if not mine and not missed_ok:
            with open(os.path.join(day, "heard.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "text": None, "words_count": len((text or "").split()), "said_to_bubbl": False,
                                    "seconds": round(len(audio) / 16000, 2), "loudness": round(level, 4), "audio": None}) + "\n")
            return
        if keep_audio:
            clip = f"heard/{stem}.wav"
            with wave.open(os.path.join(day, clip), "wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000)
                f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
            old = sorted(n for n in os.listdir(heard) if n.endswith(".wav"))
            for n in old[:-250]:
                os.remove(os.path.join(heard, n))
        with open(os.path.join(day, "heard.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "text": text, "seconds": round(len(audio) / 16000, 2), "loudness": round(level, 4),
                                "words": detail.get("words", []), "no_speech": detail.get("no_speech"), "audio": clip}) + "\n")
    except Exception:
        pass


def files_of(paths):
    return ", ".join(os.path.basename(p) for p in paths[:4]) or "none"


def voice_words(heard):
    """What was said, without the wake phrase or the full stop the recogniser adds."""
    from voice import strip_wake
    return strip_wake(heard or "")[0].strip(" .,!?")


def log_flag(note, last, result):
    """One line in flags.md for today: when, what was asked last, how it went, and what the person said about it."""
    try:
        day = os.path.join(ff.SESSIONS, time.strftime("%Y-%m-%d")); os.makedirs(day, exist_ok=True)
        with open(os.path.join(day, "flags.md"), "a", encoding="utf-8") as f:
            f.write(f"- **{time.strftime('%H:%M:%S')}**  FLAG: {note or '(no words)'}\n  - last request: `{last or '(none)'}`\n  - how it went: {result or '(not recorded)'}\n")
        log_note(f"FLAG: {note or '(no words)'}  (after: {last})")
        return True
    except OSError:
        return False


HEARD = []            # [when, words, what became of it]: everything heard in the last few minutes. Kept in memory only, never written down.


KEEP_HEARD = 600      # seconds


def note_heard(text, fate="ignored"):
    """Remember what was just heard, acted on or not, so "type what I said" and a model both have the words to hand."""
    text = re.sub(r"^(?:hey|ok(?:ay)?|hi)[, ]+(?:free ?fall|bubbl|bubble)[,.!]?\s*", "", (text or "").strip(), flags=re.I)
    if not text:
        return
    now = time.time()
    HEARD[:] = [h for h in HEARD if now - h[0] < KEEP_HEARD][-60:]
    HEARD.append([now, text, fate])


def mark_heard(text, fate):
    """Say what became of something heard: 'asked' (Bubbl acted on it), 'typed' (it is in a box), 'ignored' (left alone)."""
    words = set(re.findall(r"\w+", (text or "").lower()))
    for h in reversed(HEARD[-8:]):
        mine = set(re.findall(r"\w+", h[1].lower()))
        if mine and len(mine & words) >= 0.7 * len(mine):
            h[2] = fate


def heard_unused(seconds=240):
    """What was said lately and went nowhere: not a request that was carried out, not already typed. Oldest first."""
    now = time.time(); out = []
    for when, text, fate in HEARD:
        if now - when <= seconds and fate == "ignored":
            out.append(text)
    return out


ASKS_FOR_SAID = re.compile(r"\b(?:what i (?:just )?(?:said|was saying|told you)|i (?:just )?said|my (?:ideas|notes|words|thoughts)|you missed|the ideas i had|type (?:that|it) (?:out|up)|what we (?:were )?(?:talking|talked) about|a minute ago|earlier)\b", re.I)


def heard_block(limit=2600):
    """What they said to Bubbl lately, for a model. Speech in the room that was not said to Bubbl is never sent on its
    own: only when this request asks for it ("type what I said a minute ago", "you missed some") (2026-12-19)."""
    now = time.time(); lines = []
    asked_for = bool(HEARD) and bool(ASKS_FOR_SAID.search(HEARD[-1][1]))
    for when, text, fate in HEARD:
        if now - when > KEEP_HEARD: continue
        if fate == "ignored" and not asked_for: continue
        ago = int(now - when)
        lines.append(f"  [{ago // 60}:{ago % 60:02d} ago, {'not acted on' if fate == 'ignored' else 'already typed' if fate == 'typed' else 'a request, handled'}] {text}")
    body = "\n".join(lines)[-limit:]
    if not body:
        return ""
    return ("What they said aloud in the last few minutes, oldest first, as the recogniser heard it (the last line is this request). When they refer to something they said "
            "(\"the ideas I had\", \"what I just said\", \"you missed some\", \"type that\"), it is HERE: use these words, tidy them, and do not ask where it is. "
            "Do not type again what is marked already typed.\n" + body + "\n")


def log_note(text):
    """A line in today's readable log that is not a request: speech it ignored, a reload, a start."""
    try:
        day = os.path.join(ff.SESSIONS, time.strftime("%Y-%m-%d"))
        os.makedirs(day, exist_ok=True)
        with open(os.path.join(day, "log.md"), "a", encoding="utf-8-sig") as f:      # a BOM on a new file: Windows tools read the quotes right
            f.write(f"*{time.strftime('%H:%M:%S')}  {text}*\n\n")
    except OSError:
        pass
