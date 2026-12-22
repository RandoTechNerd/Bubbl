"""Screen recordings: "record my screen" starts one at once, "stop recording" saves it.

The screen only, never the camera, and no sound. One at a time. A recording nobody stops ends by itself after an hour,
saved. It goes in the Videos folder (Movies on a Mac), named for when it started.

- Mac: macOS's own recorder (platforms/mac/recorder.py), in a process of its own, so it outlives a dev-mode reload. Its
  process number is kept in recording.json, and stopping it the wrong way would lose the movie, so it is stopped there.
- Windows (and anywhere the system has no recorder Bubbl can start by itself): Bubbl records the main screen itself, a
  picture about 8 times a second, written to an MP4 with OpenCV. Snipping Tool's recorder cannot be started without the
  person dragging an area and pressing Start (its launch protocol always asks), so it is only the fallback when OpenCV
  is missing.
"""
import json
import os
import threading
import time

from platforms import P

MOST_SECONDS = 3600                    # a forgotten recording ends here, saved
FPS = 8                                # Bubbl's own recorder: enough to follow what was done, light on the PC
WIDEST = 1920                          # Bubbl's own recorder scales a bigger screen down to this
DIR = os.path.join(P.data_root(), "Bubbl")
STATE = os.path.join(DIR, "recording.json")
LOG = os.path.join(DIR, "recording.log")

_mine = {"thread": None, "stop": None, "error": "", "t0": 0.0}   # Bubbl's own recorder, when it is the one running
LISTENERS = []                         # called as f("start" or "stop", path, time): the video notes (creator.py)


def _tell(what, path, at):
    """Never lets a listener's trouble stop a recording from starting or being saved."""
    for f in list(LISTENERS):
        try:
            f(what, path, at)
        except Exception as e:
            print(f"   (screen recording: {type(e).__name__}: {e})")


# ------------------------------------------------------------------ the saved state
def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(state):
    os.makedirs(DIR, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def _alive(state):
    h = state.get("handle") or {}
    if h.get("kind") == "frames":
        t = _mine["thread"]
        return bool(t and t.is_alive() and h.get("pid") == os.getpid())
    return bool(h) and P.recording_alive(h)


def current():
    """The recording now running, as its saved state ({"handle", "path", "started"}), or None."""
    st = _load()
    return st if st.get("handle") and _alive(st) else None


def last_path():
    p = _load().get("last") or ""
    return p if p and os.path.exists(p) else ""


def _folder():
    d = P.home_folder("videos")
    os.makedirs(d, exist_ok=True)
    return d


def how_long(secs):
    secs = int(round(max(0, secs)))
    if secs < 60:
        return f"{secs} second{'s' if secs != 1 else ''}"
    m, s = divmod(secs, 60)
    words = f"{m} minute{'s' if m != 1 else ''}"
    return words + (f" {s} second{'s' if s != 1 else ''}" if s else "")


# ------------------------------------------------------------------ starting and stopping
def start():
    """Start recording the screen. Returns (state, words): state is "started", "already", "permission", "snip" (no
    recorder: the caller opens Snipping Tool's) or "failed"."""
    now = current()
    if now:
        return "already", f"I'm already recording the screen, for {how_long(time.time() - now['started'])} so far. Say stop recording to save it."
    for p in P.permissions():
        if p["key"] == "screen" and p["ok"] is not True:
            return "permission", (f"To record the screen, macOS needs Screen Recording turned on for {p['app']}. "
                                  "I opened the permissions card: allow it there, then ask me again.")
    stamp = time.strftime("%Y-%m-%d at %H.%M.%S")
    os.makedirs(DIR, exist_ok=True)
    try:
        path = os.path.join(_folder(), f"Screen recording {stamp}{P.recording_ext()}")
        handle = P.record_screen(path, MOST_SECONDS, LOG)
    except RuntimeError as e:
        return "failed", f"The screen recorder wouldn't start: {e}"
    except OSError as e:
        return "failed", f"I couldn't start a screen recording: {e}"
    if handle is None:
        path = os.path.join(_folder(), f"Screen recording {stamp}.mp4")
        why = _start_frames(path)
        if why == "no-opencv":
            return "snip", "Snipping Tool's recorder is open: drag over what to record, then press Start."
        if why:
            return "failed", f"I couldn't start a screen recording: {why}"
        handle = {"kind": "frames", "pid": os.getpid(), "path": path}
    st = _load()
    began = _mine["t0"] if handle.get("kind") == "frames" else time.time()      # the first picture's time, so notes line up with the video
    st.update({"handle": handle, "path": handle["path"], "started": began or time.time()})
    _save(st)
    _tell("start", handle["path"], st["started"])
    return "started", "Recording the screen. Say stop recording when you're done."


def stop():
    """Stop and save the recording. Returns (ok, words, path)."""
    st = _load()
    h = st.get("handle")
    if not h:
        return False, "I'm not recording the screen.", ""
    if not _alive(st) and not os.path.exists(h.get("path", "")):
        st["handle"] = None; _save(st)
        return False, "I'm not recording the screen.", ""
    took = time.time() - float(st.get("started") or time.time())
    if h.get("kind") == "frames":
        ok = _stop_frames()
    else:
        ok = P.stop_recording(h)
    path = h.get("path", "")
    st.update({"handle": None, "last": path if ok else st.get("last", "")})
    _save(st)
    _tell("stop", path if ok else "", float(st.get("started") or 0) + took)
    if not ok:
        return False, "The recording stopped, but it wasn't saved." + (f" {_mine['error']}" if _mine["error"] else ""), ""
    where = os.path.basename(os.path.dirname(path)) or "your videos"
    return True, f"Saved the screen recording ({how_long(min(took, MOST_SECONDS))}) in {where}.", path


def before_exit(reloading):
    """Bubbl is about to stop. Its own recorder dies with it, so that one is saved now; macOS's recorder carries on
    through a dev-mode reload (the new copy can stop it) and is saved when Bubbl really quits."""
    st = _load()
    h = st.get("handle") or {}
    if not h or not _alive(st):
        return ""
    if h.get("kind") != "frames" and reloading:
        return ""
    ok, words, _ = stop()
    return words


# ------------------------------------------------------------------ Bubbl's own recorder (Windows)
def _start_frames(path):
    """'' when it is recording, 'no-opencv', or why it could not start."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
    except ImportError:
        return "no-opencv"
    try:
        P.screen_grab(all_screens=False)                          # a first picture now: a grab that fails, fails here
    except Exception as e:
        return f"I can't take pictures of the screen ({e})"
    stop_ev = threading.Event()
    ready = threading.Event()
    _mine.update({"stop": stop_ev, "error": ""})
    t = threading.Thread(target=_frames, args=(path, stop_ev, ready), daemon=True, name="screen recording")
    _mine["thread"] = t
    t.start()
    ready.wait(10)
    return _mine["error"] if not t.is_alive() else ""


def _frames(path, stop_ev, ready):
    import cv2
    import numpy as np
    out, size, written, t0 = None, None, 0, time.time()
    _mine["t0"] = t0
    try:
        while not stop_ev.is_set() and time.time() - t0 < MOST_SECONDS:
            img = P.screen_grab(all_screens=False)
            if size is None:
                w, h = img.size
                if w > WIDEST:
                    w, h = WIDEST, round(h * WIDEST / w)
                size = (w - w % 2, h - h % 2)                        # the encoder wants even sizes
                out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, size)
                if not out.isOpened():
                    raise RuntimeError("the video file could not be made")
                ready.set()
            if img.size != size:
                img = img.resize(size)
            frame = np.asarray(img.convert("RGB"))[:, :, ::-1].copy()      # OpenCV wants blue, green, red
            due = int((time.time() - t0) * FPS) + 1                   # frames there should be by now: a slow grab repeats
            for _ in range(max(1, due - written)):                    # the picture, so the video plays at the real speed
                out.write(frame)
                written += 1
            rest = t0 + written / FPS - time.time()
            if rest > 0:
                stop_ev.wait(rest)
    except Exception as e:
        _mine["error"] = str(e)
    finally:
        if out is not None:
            out.release()
        ready.set()


def _stop_frames():
    t, ev = _mine["thread"], _mine["stop"]
    if ev is not None:
        ev.set()
    if t is not None:
        t.join(15)
    _mine.update({"thread": None, "stop": None})
    path = (_load().get("handle") or {}).get("path", "")
    return bool(path) and os.path.exists(path) and os.path.getsize(path) > 0
