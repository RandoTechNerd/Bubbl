"""Scroll with your eyes: an opt-in reading aid.

The webcam is opened only while this is switched on. Each frame goes to Google's MediaPipe face model on this PC, which
says where the eyes are looking (up or down) and how the head is tipped. When the eyes rest near the bottom of the window
for a moment, the page moves on a few lines, the way a person turns a page when they reach the end of it. Nothing is
recorded, saved or sent anywhere: frames are looked at and dropped.

It is not exact enough to pick a word, only the top, middle or bottom of the screen, which is all reading needs.
"""
import os
import threading
import time
import ctypes
import ctypes.wintypes

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
MODEL = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "models", "face_landmarker.task")

BOTTOM = 0.80        # past this far down (0 = top of the calibration, 1 = bottom), the reader has reached the end of what is shown
TOP = 0.10           # above this, they have gone back up to re-read
DWELL_DOWN = 0.9     # seconds the eyes must stay low before the page moves
DWELL_UP = 1.8       # going back up is asked for less often, so it waits longer
NOTCHES = 3          # how far one page turn moves (wheel notches, about 3 lines each in most apps)
HANDS_OFF = 1.5      # seconds after the last mouse move or key press before the eyes are listened to again


def fetch_model():
    """The face model, fetched once from Google's MediaPipe storage (about 4 MB). Returns the path, or None."""
    if os.path.exists(MODEL) and os.path.getsize(MODEL) > 1_000_000:
        return MODEL
    try:
        import urllib.request
        os.makedirs(os.path.dirname(MODEL), exist_ok=True)
        tmp = MODEL + ".part"
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, MODEL)
        return MODEL
    except Exception as e:
        print(f"   (eyes: could not fetch the face model: {type(e).__name__})")
        return None


def gaze_signal(result):
    """One number from a face reading: higher means looking further down. Eyes and head together, since people
    look down a page partly with their eyes and partly by tipping their head. None when there is no face."""
    if not result or not result.face_landmarks:
        return None
    score = {}
    if result.face_blendshapes:
        score = {c.category_name: c.score for c in result.face_blendshapes[0]}
    down = (score.get("eyeLookDownLeft", 0.0) + score.get("eyeLookDownRight", 0.0)) / 2.0
    up = (score.get("eyeLookUpLeft", 0.0) + score.get("eyeLookUpRight", 0.0)) / 2.0
    lm = result.face_landmarks[0]
    fore, nose, chin = lm[10], lm[1], lm[152]                # forehead, nose tip, chin
    span = max(1e-6, chin.y - fore.y)
    tip = (nose.y - (fore.y + chin.y) / 2.0) / span           # the nose drops toward the chin as the head tips down
    return (down - up) + 1.5 * tip


def place(signal, cal):
    """Where on the screen that is, 0 = top, 1 = bottom, from the two calibration readings. None without calibration."""
    if signal is None or not cal or len(cal) != 2 or abs(cal[1] - cal[0]) < 1e-3:
        return None
    return (signal - cal[0]) / (cal[1] - cal[0])


class Decider:
    """Turns a stream of (time, place) into page turns. Kept apart from the camera so it can be tested with made-up readings."""

    def __init__(self):
        self.low_since = None; self.high_since = None; self.smooth = None; self.last_turn = 0.0

    def feed(self, now, where, hands_busy=False):
        """Returns +1 (scroll down), -1 (scroll up) or 0."""
        if where is None or hands_busy:
            self.low_since = self.high_since = None
            if where is None: self.smooth = None
            return 0
        self.smooth = where if self.smooth is None else self.smooth * 0.7 + where * 0.3
        if now - self.last_turn < 1.0:                       # let the page settle and the eyes find their place again
            self.low_since = self.high_since = None
            return 0
        if self.smooth >= BOTTOM:
            self.high_since = None
            self.low_since = self.low_since or now
            if now - self.low_since >= DWELL_DOWN:
                self.low_since = None; self.last_turn = now
                return 1
        elif self.smooth <= TOP:
            self.low_since = None
            self.high_since = self.high_since or now
            if now - self.high_since >= DWELL_UP:
                self.high_since = None; self.last_turn = now
                return -1
        else:
            self.low_since = self.high_since = None
        return 0


def _idle_seconds():
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    lii = LII(); lii.cbSize = ctypes.sizeof(LII)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
    return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000.0


class Eyes:
    """The camera, the face model and the page turns, on their own thread. start() / stop(); calibrate() for the two readings."""

    def __init__(self, on_turn, ok_window=None, say=None):
        self.on_turn = on_turn                    # called with +1 or -1
        self.ok_window = ok_window or (lambda: True)   # False while Bubbl itself, or nothing readable, is in front
        self.say = say or (lambda text: None)
        self.cal = None; self.running = False; self.thread = None; self.last = None; self.seen_at = 0.0
        self._samples = None; self.problem = ""

    def start(self, cal=None):
        if self.running:
            return True
        try:
            import cv2, mediapipe  # noqa: F401  (optional: only eye scrolling needs them)
        except Exception:
            self.problem = "the camera libraries are not installed (pip install mediapipe)"; return False
        if not fetch_model():
            self.problem = "no face model"; return False
        self.cal = cal; self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True); self.thread.start()
        return True

    def stop(self):
        self.running = False

    def sample(self, seconds=2.0):
        """The middle reading over a couple of seconds, for calibration. None if no face was seen."""
        self._samples = []; time.sleep(seconds); got = self._samples; self._samples = None
        got = sorted(v for v in (got or []) if v is not None)
        return got[len(got) // 2] if len(got) >= 5 else None

    def _run(self):
        try:
            import cv2
            from mediapipe.tasks.python import vision, BaseOptions
            import mediapipe as mp
        except Exception as e:
            self.problem = f"missing library: {e}"; self.running = False; return
        cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cam.isOpened():
            self.problem = "no camera"; self.running = False
            self.say("I can't open a camera, so eye scrolling is off."); return
        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640); cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=MODEL), running_mode=vision.RunningMode.VIDEO, output_face_blendshapes=True, num_faces=1))
        decide = Decider(); t0 = time.monotonic()
        try:
            while self.running:
                ok, frame = cam.read()
                if not ok:
                    time.sleep(0.1); continue
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                now = time.monotonic()
                res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int((now - t0) * 1000))
                del frame, rgb                                   # looked at and dropped: nothing is kept
                sig = gaze_signal(res); self.last = sig
                if sig is not None: self.seen_at = now
                if self._samples is not None:
                    self._samples.append(sig); continue
                where = place(sig, self.cal)
                busy = _idle_seconds() < HANDS_OFF or not self.ok_window()
                turn = decide.feed(now, where, hands_busy=busy)
                if turn:
                    try: self.on_turn(turn)
                    except Exception: pass
                time.sleep(0.03)                                 # about 15 to 20 readings a second is plenty
        finally:
            cam.release(); lm.close()
