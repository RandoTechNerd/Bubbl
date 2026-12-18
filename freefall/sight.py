"""Seeing: what the webcam shows, and where the eyes are looking.

Tagging things: "what can my camera see", "tag the things on my webcam", "label what's on screen", "keep tagging".
Google's MediaPipe object detector (EfficientDet-Lite0, about 4 MB, the 80 everyday COCO kinds: person, cup, phone,
laptop, book, bottle...) runs on this PC. From the camera itself, one picture is taken, boxed and labelled in a glass card,
and deleted when the card goes. From the screen (a camera app, a video call), labels are drawn over it, and "keep tagging"
redraws them about twice a second for a minute so they follow things as they move. Faces are boxed as "person" only:
nothing here can tell who anyone is.

Following the eyes: "follow my eyes" (the lens drifts to where you are reading), "show where I'm looking" (a soft dot),
"calibrate my eyes for following" (nine dots, about fifteen seconds), "stop following my eyes". Uses the same camera
permission as eye scrolling, and the same promise: frames are looked at on this PC and dropped.
"""
import json
import os
import re
import threading
import time

import zoomer

DET_URL = "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite"
DET_MODEL = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "models", "efficientdet_lite0.tflite")
CACHE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "cache", "sight")
CAMERA_APPS = re.compile(r"\b(?:camera|webcam|obs|zoom meeting|zoom workplace|microsoft teams|google meet|meet -|facetime|skype|discord|whereby|webex)\b", re.I)

TAG_CAM = re.compile(r"^(?:what (?:can|do) (?:you|my (?:camera|webcam|cam)) see|what(?:'s| is) (?:on|in front of) (?:my |the )?(?:camera|webcam|cam)"
                     r"|(?:tag|label|name|identify|spot|find|show me) (?:the |all the |everything |what'?s |things |objects |stuff )*(?:things |objects |stuff )?(?:on|in|in front of) (?:my |the )?(?:camera|webcam|cam)"
                     r"|look (?:through|with) (?:my |the )?(?:camera|webcam)(?: and tell me what you see)?)$", re.I)
TAG_SCREEN = re.compile(r"^(?:tag|label|name|identify|spot) (?:the |all the )?(?:things|objects|stuff|items|everything) (?:on|in) (?:my |the |this )?(?:screen|video|call|picture|image|photo|window)$"
                        r"|^what (?:things|objects) (?:are|can you see) (?:on|in) (?:my |the |this )?(?:screen|video|call|picture|image|photo)$", re.I)
TAG_LIVE = re.compile(r"^(?:keep|start|go on) (?:tagging|labelling|labeling)(?: (?:things|objects|everything))?(?: (?:on|in) (?:my |the )?(?:camera|webcam|screen|video|call))?$|^(?:tag|label) (?:things|objects) live$|^live (?:tags|tagging|labels)$", re.I)
TAG_STOP = re.compile(r"^(?:stop|quit|end|turn off) (?:the )?(?:tagging|labelling|labeling|live tags|live labels)$", re.I)
FOLLOW = re.compile(r"^(?:(?:can you |please )?(?:follow|track) my eyes|(?:let )?the (?:lens|zoom|magnifier) follow(?:s)? my eyes|(?:lens|zoom) follows? my eyes|(?:turn on |start )?(?:eye|gaze) following)$", re.I)
DOT = re.compile(r"^(?:show (?:me )?where i'?m looking|show (?:me )?my gaze|(?:show|draw) (?:a )?(?:gaze|eye) dot|where am i looking)$", re.I)
CAL = re.compile(r"^(?:re-? ?)?calibrat(?:e|ion) (?:my )?(?:eyes|gaze|eye tracking) for (?:following|the lens|tracking)$|^(?:re-? ?)?calibrat(?:e|ion) (?:the )?(?:eye|gaze) (?:following|tracking|pointer)$", re.I)
STOP = re.compile(r"^(?:stop|quit|end|turn off) (?:following|tracking) my eyes$|^(?:stop|turn off) (?:the )?(?:eye|gaze) (?:following|tracking|dot)$|^stop showing where i'?m looking$", re.I)


def wanted(plain):
    p = plain.strip(" .?!")
    return any(rx.match(p) for rx in (TAG_CAM, TAG_SCREEN, TAG_LIVE, TAG_STOP, FOLLOW, DOT, CAL, STOP))


save = lambda changes: None          # freefall sets this to its save_settings when it imports this module


# ------------------------------------------------------------------ objects
def det_model():
    if os.path.exists(DET_MODEL) and os.path.getsize(DET_MODEL) > 1_000_000:
        return DET_MODEL
    try:
        import brain
        status, data = brain.http("GET", DET_URL, timeout=30.0)
        if status != 200 or len(data) < 1_000_000:
            return None
        os.makedirs(os.path.dirname(DET_MODEL), exist_ok=True)
        with open(DET_MODEL + ".part", "wb") as f:
            f.write(data)
        os.replace(DET_MODEL + ".part", DET_MODEL)
        return DET_MODEL
    except Exception as e:
        print(f"   (sight: could not fetch the object model: {type(e).__name__})")
        return None


_DET = {}
def detector():
    """One detector, kept: building it takes about a quarter of a second."""
    if "d" not in _DET:
        model = det_model()
        if not model:
            return None
        from mediapipe.tasks.python import vision, BaseOptions
        _DET["d"] = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
            base_options=BaseOptions(model_asset_path=model), max_results=12, score_threshold=0.45))
    return _DET["d"]


def detect(rgb):
    """[(label, score, (left, top, right, bottom))] in the picture's pixels, best first. rgb: an H x W x 3 uint8 array."""
    import mediapipe as mp
    d = detector()
    if d is None:
        return None
    res = d.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    out = []; H, W = rgb.shape[:2]
    for det in res.detections or []:
        c = det.categories[0] if det.categories else None
        if c is None:
            continue
        b = det.bounding_box
        if b.width * b.height > 0.8 * W * H:
            continue                                        # a box round the whole picture is the detector guessing, not a thing
        out.append(((c.category_name or "thing").replace("_", " "), float(c.score or 0), (b.origin_x, b.origin_y, b.origin_x + b.width, b.origin_y + b.height)))
    return sorted(out, key=lambda t: -t[1])


def summary(found):
    """"a cup, two people and a phone" from the detections."""
    counts = {}
    for label, _, _ in found:
        counts[label] = counts.get(label, 0) + 1
    words = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}
    plural = lambda w: "people" if w == "person" else (w + "es" if w.endswith(("s", "sh", "ch")) else w + "s")
    parts = [(f"a {k}" if not k[0] in "aeiou" else f"an {k}") if n == 1 else f"{words.get(n, n)} {plural(k)}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1] if parts else "nothing I know the name of"


def camera_frame():
    """One picture from the default camera, as an RGB array, or None. The camera is opened and closed again at once."""
    try:
        import cv2
    except Exception:
        return None
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        if not cam.isOpened():
            return None
        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        frame = None
        for _ in range(8):                                   # the first frames are often dark while the camera sets its exposure
            ok, f = cam.read()
            if ok:
                frame = f
            time.sleep(0.04)
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame is not None else None
    finally:
        cam.release()


def boxed_picture(rgb, found, path):
    """Save the picture with glassy boxes and labels drawn on it, for the card. Returns the path."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.fromarray(rgb).convert("RGBA"); W, H = img.size
    scale = 960.0 / W if W > 960 else 1.0
    if scale != 1.0:
        img = img.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    try:
        font = ImageFont.truetype("segoeuib.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    rims = [(125, 211, 252), (196, 181, 253), (249, 168, 212), (253, 186, 116), (134, 239, 172)]
    for i, (label, score, (l, t, r, b)) in enumerate(found):
        l, t, r, b = [int(v * scale) for v in (l, t, r, b)]; col = rims[i % len(rims)]
        d.rounded_rectangle((l, t, r, b), radius=12, outline=col + (235,), width=3)
        text = f"{label}  {score * 100:.0f}%"; tw = d.textlength(text, font=font); y = max(0, t - 30)
        d.rounded_rectangle((l, y, l + tw + 22, y + 28), radius=14, fill=(8, 10, 16, 200), outline=col + (200,), width=1)
        d.text((l + 11, y + 4), text, font=font, fill=(238, 243, 249, 255))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.alpha_composite(img, layer).convert("RGB").save(path, quality=88)
    return path


def screen_region():
    """(left, top, right, bottom) of a camera or video-call window if one is showing, else None (the whole screen)."""
    try:
        import screen
        for h, title in screen.list_windows():
            if CAMERA_APPS.search(title or ""):
                r = screen._window_rect(h)
                if r and r[2] - r[0] > 200 and r[3] - r[1] > 150:
                    return tuple(r)
    except Exception:
        pass
    return None


def screen_objects(region=None):
    """Detections on the screen (or in region), in screen pixels."""
    import numpy as np
    from PIL import ImageGrab
    img = ImageGrab.grab(bbox=region, all_screens=region is None).convert("RGB"); arr = np.asarray(img)
    found = detect(arr)
    if found is None:
        return None
    ox, oy = (region[0], region[1]) if region else (0, 0)
    if region is None:
        try:
            import extras
            ms = extras.monitors(); ox, oy = min(m[0] for m in ms), min(m[1] for m in ms)
        except Exception:
            pass
    del arr, img
    return [(lab, sc, (l + ox, t + oy, r + ox, b + oy)) for lab, sc, (l, t, r, b) in found]


def annotate_found(found, ttl=45, title=""):
    items = [{"kind": "box", "rect": list(map(int, rect)), "text": f"{label} {score * 100:.0f}%", "n": 0} for label, score, rect in found[:12]]
    return zoomer._send({"cmd": "annotate", "items": items, "ttl": ttl, "title": title[:80]}, timeout=1.0)


_LIVE = {"on": False}


def live(st, seconds=60.0):
    """Redraw the tags about twice a second so they follow things as they move."""
    _LIVE["on"] = True; end = time.monotonic() + seconds; region = screen_region()
    try:
        while _LIVE["on"] and time.monotonic() < end:
            t0 = time.perf_counter()
            found = screen_objects(region) or []
            annotate_found(found, ttl=1.6, title="")
            time.sleep(max(0.05, 0.5 - (time.perf_counter() - t0)))
    finally:
        _LIVE["on"] = False
        zoomer._send({"cmd": "annotate", "clear": True})


# ------------------------------------------------------------------ eyes
def _settings():
    path = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "settings.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def calibrate(st):
    """Nine dots, one at a time; look at each. About fifteen seconds. Fits and saves the map; returns True when it worked."""
    import eyes
    e = st.eyes
    try:
        import extras
        ms = extras.monitors()
        import hands
        cx, cy = hands.cursor()
        l, t, r, b = next((m for m in ms if m[0] <= cx < m[2] and m[1] <= cy < m[3]), ms[0])
    except Exception:
        l, t, r, b = 0, 0, 1920, 1040
    pts = [(int(l + (r - l) * fx), int(t + (b - t) * fy)) for fy in (0.12, 0.5, 0.88) for fx in (0.1, 0.5, 0.9)]
    st.say("Quick setup: look at each dot until it moves. Keep your head about where it is.", "working"); time.sleep(1.6)
    feats, where = [], []
    for i, (x, y) in enumerate(pts, 1):
        zoomer.gaze("target", x, y, n=i, of=len(pts), text="Look at the dot")
        time.sleep(0.85)
        got = e.sample_features(0.8)
        feats += got; where += [(x, y)] * len(got)
    zoomer.gaze("clear")
    if len(set(where)) < 7:
        st.say("I couldn't see your eyes clearly enough. Face the camera in good light and say calibrate my eyes for following.", "sad")
        return False
    m = eyes.GazeMap(); err = m.fit(feats, where)
    e.gmap = m
    save({"gaze_map": m.to_json(), "gaze_err": round(err)})
    print(f"   (eyes: follow map fitted from {len(feats)} readings, about {err:.0f} px off on the dots)")
    st.say(f"Done. I'm good to about {int(round(err, -1))} pixels." if err < 200 else "Done, but it is rough. Better light and calibrating again will help.", "happy")
    return True


def start_follow(st, mode):
    """mode "lens" or "dot". Starts the camera (asking once, as eye scrolling does) and calibrates if needed."""
    import eyes
    cfg = _settings()
    if not cfg.get("eye_ok"):
        if not st.confirm("following your eyes: it uses your camera while it is on. Frames are looked at on this PC and dropped, never saved or sent"):
            st.say("Okay, the camera stays off.", "heard"); return
        save({"eye_ok": True})
    if getattr(st, "eyes", None) is None:
        st.eyes = eyes.Eyes(on_turn=st.eyes_turn, ok_window=st.eyes_window_ok, say=lambda text: st.say(text, "heard"))
    e = st.eyes
    if not e.start(cal=cfg.get("eye_cal")):
        st.say("I couldn't start the camera: " + (e.problem or "something is missing") + ".", "sad"); return
    e.gmap = e.gmap or eyes.GazeMap.from_json(cfg.get("gaze_map"))
    last = {"dot": 0.0}
    def on_point(pt, settled):
        if e.mode == "dot" and pt is not None and time.monotonic() - last["dot"] > 0.09:
            last["dot"] = time.monotonic(); zoomer.gaze("dot", pt[0], pt[1])
        if e.mode == "lens" and settled is not None:
            zoomer.focus(x=settled[0], y=settled[1], hold=2.8)
    e.on_point = on_point
    if e.gmap is None:
        time.sleep(1.0)                                   # let the camera wake up
        if not calibrate(st):
            return
    e.mode = mode
    st.say("The lens follows your eyes now. Move the mouse to take over; say stop following my eyes to end it." if mode == "lens"
           else "The dot shows where I think you're looking. Say stop following my eyes to end it.", "happy")


def stop_follow(st):
    e = getattr(st, "eyes", None)
    zoomer.gaze("clear")
    if e is None:
        return
    e.mode = "scroll"; e.on_point = None
    if not _settings().get("eye_scroll"):
        e.stop()                                          # the camera was only on for following


# ------------------------------------------------------------------ the voice commands
def cmd(st, plain, command):
    """True when this was a seeing command (handled here, no model)."""
    p = plain.strip(" .?!")
    if TAG_STOP.match(p):
        print(f"\n> {command}   (tagging off)"); _LIVE["on"] = False
        if not st.args.dry_run:
            zoomer._send({"cmd": "annotate", "clear": True})
        st.say("Stopped tagging.", "happy"); return True
    if STOP.match(p):
        print(f"\n> {command}   (eye following off)")
        if not st.args.dry_run:
            stop_follow(st)
        st.say("I've stopped following your eyes.", "happy"); return True
    if CAL.match(p):
        print(f"\n> {command}   (eye following: calibrate)")
        if not st.args.dry_run:
            def go():
                start_follow(st, "dot") if getattr(st, "eyes", None) is None or not st.eyes.running else calibrate(st)
            threading.Thread(target=go, daemon=True).start()
        return True
    for rx, mode in ((FOLLOW, "lens"), (DOT, "dot")):
        if rx.match(p):
            print(f"\n> {command}   (eye following: {mode})")
            if not st.args.dry_run:
                threading.Thread(target=start_follow, args=(st, mode), daemon=True).start()
            return True
    if TAG_CAM.match(p):
        print(f"\n> {command}   (tag what the camera sees)")
        if st.args.dry_run:
            return True
        if not _settings().get("eye_ok") and not st.confirm("a picture from your camera: it is looked at on this PC, shown to you, and deleted when the card closes"):
            st.say("Okay, the camera stays off.", "heard"); return True
        save({"eye_ok": True})
        st.say("Looking.", "working")
        rgb = camera_frame()
        if rgb is None:
            st.say("I can't open a camera.", "sad"); return True
        found = detect(rgb)
        if found is None:
            st.say("I need the object model for that, and couldn't load it.", "sad"); return True
        path = os.path.join(CACHE, f"camera_{int(time.time())}.jpg")
        boxed_picture(rgb, found, path); del rgb
        text = f"I can see {summary(found)}."
        zoomer.answer("What your camera sees", text, "On this PC. The picture is deleted when this closes.", "", path, ttl=30)
        threading.Timer(40.0, lambda: os.path.exists(path) and os.remove(path)).start()
        st.say(text, "happy"); return True
    if TAG_SCREEN.match(p) or TAG_LIVE.match(p):
        live_mode = bool(TAG_LIVE.match(p))
        print(f"\n> {command}   (tag things on screen{', live' if live_mode else ''})")
        if st.args.dry_run:
            return True
        if live_mode:
            if _LIVE["on"]:
                st.say("Already tagging.", "heard"); return True
            threading.Thread(target=live, args=(st,), daemon=True).start()
            st.say("Tagging for a minute. Say stop tagging to end it.", "happy"); return True
        found = screen_objects(screen_region())
        if found is None:
            st.say("I need the object model for that, and couldn't load it.", "sad"); return True
        if not found:
            st.say("I can't make out any everyday things on screen.", "heard"); return True
        annotate_found(found, ttl=45, title=f"I can see {summary(found)}")
        st.say(f"I can see {summary(found)}. Say clear the labels when you're done.", "happy"); return True
    return False
