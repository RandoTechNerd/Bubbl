"""Pictures on request: "make me a picture of a red fox in the snow", then "now make it night time".

A Google Gemini key (it starts AIza or AQ.) is used for this one job, apart from whichever model is the main brain, so each job
can have its own service: Claude for the work on screen, a fast model for quick replies, Jev for quick decisions, Gemini
for pictures. Bubbl asks Gemini which of its models can make images and picks one. The picture opens in the Make a
picture window (save, copy, open), is saved to Pictures\\Bubbl, and lands in My clips, ready to paste or drag into any
app. A follow-up within a few minutes ("make it night time", "change the picture so the fox is sleeping") sends the last
picture back with the change, so it is edited rather than started again.

A picture can start from a reference: what is on the screen ("make a picture from my screen as a watercolour"), the
webcam ("use my webcam to make me an astronaut"), or a file (copied, picked or dropped into the window). The words and
the reference go to Gemini together.

This module stands on its own (no brain, no freefall import), so the lens process can use it too for the window.

Settings: image_key (stored protected with Windows DPAPI), image_model (picked automatically). Environment: GEMINI_API_KEY
or GOOGLE_API_KEY.
"""
import base64
import io
import json
import os
import re
import tempfile
import time

API = "https://generativelanguage.googleapis.com/v1beta"
# Google's image models, best first (Dec 2026 docs: gemini-nano-banana-3 is the recommended one, gemini-3.1-flash-image
# and gemini-nano-banana-2.1 stable, gemini-3-pro-image the slower pro, gemini-2.5-flash-image legacy). Whatever the key
# can use is read from /models, so a renamed or newer model is still found by the plain "image" match at the end.
PREFER = ("nano-banana-3", "3.1-flash-image", "nano-banana", "flash-image", "pro-image", "image-preview", "image")
OUT = os.path.join(os.path.expanduser("~"), "Pictures", "Bubbl")
REF_DIR = os.path.join(tempfile.gettempdir(), "Bubbl pictures")     # references (screen, webcam): temporary, never kept with the pictures
MAX_SIDE = 1600                                                     # references are shrunk to this, well inside Gemini's 20 MB request
last = {"path": "", "prompt": "", "at": 0.0, "mime": "image/png"}
NO_KEY = "Making pictures needs a Google Gemini key. Paste it in Settings, under AI services, Images key. You can get one free at aistudio.google.com."

MAKE = re.compile(r"^(?:(?:can you|could you|please|now)\s+)*(?:make|create|generate|draw|paint|render|design|imagine|show) (?:me |us )?(?:an? |some |the |another )?"
                  r"(?:picture|image|photo|illustration|drawing|painting|logo|icon|poster|wallpaper|sticker|cartoon|sketch|render|artwork|pic)s? "
                  r"(?:of |showing |with |for |that shows |where )?(?P<what>.+)$"
                  r"|^(?:a |an )?(?:picture|image|photo|illustration) of (?P<what2>.+)$", re.I)
EDIT = re.compile(r"^(?:(?:now|and|then|okay|ok)\s+)*(?:make it|make the (?:picture|image|photo)|change (?:it|the (?:picture|image|photo))(?: so)?(?: that)?|"
                  r"edit (?:it|the (?:picture|image|photo))(?: so)?|turn it into|give it|redo it|try again)\b(?P<what>.*)$"
                  r"|^(?:(?:now|and|then)\s+)*(?:add|put) (?P<w2>.+?) (?:to|in|on|into) (?:it|the (?:picture|image|photo))$"
                  r"|^(?:(?:now|and|then)\s+)*(?:remove|take out|get rid of) (?P<w3>.+?) from (?:it|the (?:picture|image|photo))$", re.I)
SET_KEY = re.compile(r"^(?:set up|use|add|save|take) (?:the |my )?(?:key|api key)(?: (?:that )?(?:i|i've|i have) (?:just )?copied)? (?:for|as) (?:the )?(?:images?|pictures?|photos?|image generation|gemini images?)$"
                     r"|^(?:use|add|save) (?:the |my )?(?:copied )?(?:image|picture|gemini image) key$", re.I)
STATUS = re.compile(r"^(?:can you |are you able to )?(?:make|create|generate) (?:pictures|images)$|^(?:is|are) (?:the )?(?:image|picture)s? (?:key|making|generation) (?:on|set up|working)$", re.I)
OPEN = re.compile(r"^(?:open|show)(?: me)? (?:the )?(?:picture|image) (?:maker|window|generator|studio)$|^(?:make|create|generate) (?:me )?(?:an? )?(?:picture|image)$", re.I)

# Where a reference picture comes from, for a spoken or typed request. "A picture of my screen" alone stays a screenshot;
# FROM, USING, BASED ON or TURN ... INTO make it a reference.
_ASK = r"^(?:(?:hey |ok )?(?:can you|could you|please|now|and)\s+)*(?:make|create|generate|draw|paint|render|design|imagine|turn|transform|redraw|reimagine|restyle|use|take)\b"
_VIA = r"(?:from|using|use|with|based on|off|out of|via)"
SRC = (("screen", re.compile(rf"\b{_VIA} (?:what(?:'s| is) on )?(?:my |the |this )(?:screen|desktop|window|monitor)\b|\bwhat(?:'s| is) on (?:my |the )?screen\b|\b(?:turn|transform|redraw|reimagine|restyle) (?:my |the |this )(?:screen|desktop|window)\b|\bscreen ?shot (?:as|into)\b", re.I)),
       ("camera", re.compile(rf"\b{_VIA} (?:my |the |a )?(?:web ?cam|camera)\b|\bweb ?cam\b", re.I)),
       ("file", re.compile(rf"\b{_VIA} (?:this|that|a|the|my) (?:file|image file|picture file|photo file|copied (?:picture|image|photo)|(?:picture|image|photo) i (?:copied|picked|chose))\b|\b(?:the |this |my )?(?:picture|image|photo|file) i (?:copied|picked|chose)\b|\b(?:turn|transform|redraw|restyle) (?:this|that|the|my) (?:file|picture file|image file)\b", re.I)))
_NOUN = re.compile(r"\b(?:picture|image|photo|illustration|drawing|painting|logo|icon|poster|wallpaper|sticker|cartoon|sketch|render|artwork|pic|version|portrait|avatar|meme|comic|watercolou?r|anime|pixel art|oil painting)s?\b|\binto\b|\bas an?\b|\bme (?:as|an?|into)\b", re.I)


def reference(plain):
    """For a request with a reference: 'screen', 'camera' or 'file'. Else ''."""
    p = plain.strip(" .!?")
    if not re.match(_ASK, p, re.I) or not _NOUN.search(p):
        return ""
    if re.match(r"^take (?:a |an )?(?:picture|photo|screenshot|screen shot)\b", p, re.I) and not re.search(r"\b(?:as|into|in the style)\b", p, re.I):
        return ""                                        # "take a picture with my webcam" is a photo, not a made picture
    for name, rx in SRC:
        if rx.search(p):
            return name
    return ""


def wanted(plain):
    """Is this asking for a picture to be made (not a shape in the drawing bubble, not a screenshot)?"""
    if reference(plain):
        return True
    p = plain.strip(" .!?")
    m = MAKE.match(p)
    if not m:
        return False
    what = (m.group("what") or m.group("what2") or "").strip()
    if not what or re.match(r"^(?:my |the |this )?(?:screen|window|page|desktop)\b", what, re.I):
        return False                                    # "make a picture of my screen" is a screenshot
    return True


def subject(plain):
    m = MAKE.match(plain.strip(" .!?"))
    return ((m.group("what") or m.group("what2")) if m else plain).strip()


def editing(plain, window=150.0):
    """A change to the last picture, said within a few minutes of it."""
    return bool(last["path"]) and time.monotonic() - last["at"] < window and bool(EDIT.match(plain.strip(" .!?")))


def latest(max_age=1800.0):
    """The last picture Bubbl made: this run's, else the newest one in Pictures\\Bubbl made in the last half hour (so "that
    picture" still means it after Bubbl restarts, as it does on every code change in dev mode). '' when there is none."""
    if last.get("path") and os.path.exists(last["path"]):
        return last["path"]
    try:
        files = [os.path.join(OUT, f) for f in os.listdir(OUT) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and "brepcode model" not in f.lower()]
    except OSError:
        return ""
    files = [f for f in files if time.time() - os.path.getmtime(f) < max_age]
    return max(files, key=os.path.getmtime) if files else ""


def ref_prompt(plain, src):
    """The words sent beside a reference picture."""
    what = {"screen": "a screenshot of my screen", "camera": "a photo from my webcam", "file": "a picture I chose"}.get(src, "a picture")
    return f"The attached image is {what}. Use it as the reference for this request and reply with the new picture: {plain.strip()}"


# ---- settings and the key

# Google's key shapes: the older AIza... keys and the newer AQ.... ones from aistudio.google.com/api-keys.
GEMINI_PREFIXES = ("AIza", "AQ.")


def _dir():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl")


def _settings():
    try:
        with open(os.path.join(_dir(), "settings.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _unprotect(hexed):
    """Read back a secret stored with Windows DPAPI (only this Windows account can)."""
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    try:
        raw = bytes.fromhex(hexed)
        src = BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char))); out = BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
            return ""
        data = ctypes.string_at(out.pbData, out.cbData); ctypes.windll.kernel32.LocalFree(out.pbData)
        return data.decode("utf-8")
    except (ValueError, OSError, AttributeError):
        return ""


def key(cfg=None):
    cfg = cfg if cfg is not None else _settings()
    k = _unprotect(cfg["image_key"]) if cfg.get("image_key") else ""
    return (k or os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")).strip()


def ready(cfg=None):
    cfg = cfg if cfg is not None else _settings()
    return bool(key(cfg)) and cfg.get("images", True)


def _http(method, url, body=None, headers=None, timeout=120.0):
    """(status, bytes). Raises OSError when nothing answers. Never logs the key (it travels in a header, not the URL)."""
    import http.client
    import ssl
    import urllib.parse
    u = urllib.parse.urlsplit(url)
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    data = None if body is None else json.dumps(body).encode("utf-8")
    if u.scheme == "https":
        conn = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=timeout, context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    try:
        conn.request(method, path, body=data, headers=dict(headers or {}))
        r = conn.getresponse()
        return r.status, r.read()
    except (http.client.HTTPException, ValueError) as e:
        raise OSError(str(e))
    finally:
        conn.close()


def pick_model(k):
    """The best image-making model this key may use, or ''."""
    try:
        status, out = _http("GET", f"{API}/models?pageSize=200", headers={"x-goog-api-key": k}, timeout=12.0)
        if status != 200:
            return ""
        models = json.loads(out.decode("utf-8")).get("models") or []
    except (OSError, ValueError):
        return ""
    can = [m["name"] for m in models if re.search(r"image|nano-banana", m.get("name", "")) and "generateContent" in (m.get("supportedGenerationMethods") or [])
           and not re.search(r"embed|imagen", m.get("name", ""))]
    for want in PREFER:
        hit = sorted((n for n in can if want in n), key=len)
        if hit:
            return hit[0]
    return can[0] if can else ""


def test_key(k):
    """(ok, words, model) for a key, without saving anything."""
    k = (k or "").strip()
    if not k:
        return False, "No key to test. Paste one first.", ""
    if not k.startswith(GEMINI_PREFIXES):
        return False, "That doesn't look like a Gemini key. They start with AIza or AQ.; you get one free at aistudio.google.com.", ""
    try:
        status, out = _http("GET", f"{API}/models?pageSize=200", headers={"x-goog-api-key": k}, timeout=12.0)
    except OSError as e:
        return False, f"Couldn't reach Gemini ({str(e)[:60]}).", ""
    if status != 200:
        try:
            msg = (json.loads(out.decode("utf-8")).get("error") or {}).get("message", "")
        except ValueError:
            msg = ""
        return False, "Gemini didn't accept that key" + (f": {msg[:120]}" if msg else ".") , ""
    model = pick_model(k)
    if not model:
        return False, "The key works, but it has no picture-making model.", ""
    return True, f"Key works. Pictures will use {model.split('/')[-1]}.", model


def setup(k, save):
    """Check a key and pick the model. Returns (ok, words)."""
    ok, words, model = test_key(k)
    if not ok:
        if words.startswith("Gemini didn't accept") or words.startswith("The key works"):
            words = "Gemini didn't accept that key, or it has no picture-making model on this key."
        return False, words
    save({"image_model": model, "images": True})
    return True, f"Pictures are on, with {model.split('/')[-1]}."


# ---- references

def _png_or_jpeg(img):
    """(mime, bytes) of a PIL image, shrunk to MAX_SIDE; JPEG for photos, PNG when there is transparency."""
    from PIL import Image
    im = img.copy()
    im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    b = io.BytesIO()
    if im.mode in ("RGBA", "LA", "P"):
        im.save(b, "PNG"); return "image/png", b.getvalue()
    im.convert("RGB").save(b, "JPEG", quality=90); return "image/jpeg", b.getvalue()


def load_ref(path):
    """(mime, bytes) of a picture file, ready to send, or raises ValueError with a reason."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            im.load()
            return _png_or_jpeg(im)
    except (OSError, ValueError) as e:
        raise ValueError(f"that file isn't a picture I can read ({type(e).__name__})")


def save_ref(img, name):
    os.makedirs(REF_DIR, exist_ok=True)
    path = os.path.join(REF_DIR, f"{name} {time.strftime('%Y-%m-%d %H.%M.%S')}.png")
    img.save(path, "PNG")
    return path


def grab_screen():
    """The monitor the mouse is on, as a saved picture. Returns the path, or ''."""
    try:
        import ctypes
        from ctypes import wintypes
        from PIL import ImageGrab
        pt = wintypes.POINT(); ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))

        class MI(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        mi = MI(); mi.cbSize = ctypes.sizeof(MI)
        mon = ctypes.windll.user32.MonitorFromPoint(pt, 2)
        bbox = None
        if mon and ctypes.windll.user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            r = mi.rcMonitor; bbox = (r.left, r.top, r.right, r.bottom)
        img = ImageGrab.grab(bbox=bbox, all_screens=True).convert("RGB")
        return save_ref(img, "screen")
    except Exception as e:
        print(f"   (screen grab failed: {type(e).__name__}: {e})")
        return ""


def grab_camera():
    """One frame from the default webcam, saved. Returns (path, '') or ('', why not). The camera is closed again at once."""
    try:
        import cv2
    except Exception:
        return "", "the webcam add-on (opencv) isn't installed"
    from PIL import Image
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        if not cam.isOpened():
            return "", "I couldn't open a webcam. Is one plugged in, and is camera access on in Windows privacy settings?"
        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        frame = None
        for _ in range(10):                              # the first frames are often dark while the camera sets its exposure
            ok, f = cam.read()
            if ok:
                frame = f
            time.sleep(0.04)
        if frame is None:
            return "", "the webcam sent no picture"
        return save_ref(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), "webcam"), ""
    finally:
        cam.release()


def clipboard_picture():
    """A picture file copied in Explorer, or a copied picture itself. Returns a path, or ''."""
    try:
        from PIL import ImageGrab, Image
        got = ImageGrab.grabclipboard()
    except Exception:
        return ""
    if isinstance(got, list):
        for p in got:
            if os.path.splitext(str(p))[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif"):
                return str(p)
        return ""
    if got is not None:
        try:
            return save_ref(got.convert("RGBA" if got.mode in ("RGBA", "LA", "P") else "RGB"), "copied")
        except Exception:
            return ""
    return ""


# ---- making the picture

def generate(prompt, edit_from=None, save=None, timeout=150.0, refs=None):
    """(path to the saved picture, any words the model added) or (None, why not).
    edit_from: the last picture, sent back to be changed. refs: picture files to use as references."""
    cfg = _settings(); k = key(cfg)
    if not k:
        return None, "no key"
    model = cfg.get("image_model") or ""
    if not model:
        model = pick_model(k)
        if not model:
            return None, "no picture model on this key"
        if save:
            save({"image_model": model})
    parts = []
    for p in ([edit_from] if edit_from else []) + list(refs or []):
        if not p or not os.path.exists(p):
            continue
        try:
            mime, data = load_ref(p)
        except ValueError as e:
            return None, str(e)
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode("ascii")}})
    parts.append({"text": prompt})
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}
    t0 = time.perf_counter()
    hdr = {"x-goog-api-key": k, "Content-Type": "application/json"}
    try:
        status, out = _http("POST", f"{API}/{model}:generateContent", body, hdr, timeout=timeout)
        if status == 400 and b"esponse" in out and b"odalit" in out:            # a model that makes pictures without being asked
            body.pop("generationConfig", None)
            status, out = _http("POST", f"{API}/{model}:generateContent", body, hdr, timeout=timeout)
    except OSError as e:
        return None, f"couldn't reach Gemini ({str(e)[:60]})"
    try:
        data = json.loads(out.decode("utf-8"))
    except ValueError:
        data = {}
    if status >= 400:
        msg = ((data.get("error") or {}).get("message") or "")[:160]
        if status in (401, 403) or "API key not valid" in msg:
            return None, "Gemini didn't accept the key"
        if status == 404 and save:
            save({"image_model": ""})                   # the model was retired: pick again next time
        if status == 429:
            return None, "Gemini says the key is out of picture quota for now" + (f" ({msg[:80]})" if msg else "")
        return None, f"Gemini said: {msg or status}"
    words, img, mime = [], None, "image/png"
    for cand in data.get("candidates") or []:
        for part in ((cand.get("content") or {}).get("parts") or []):
            if part.get("thought"):
                continue                                 # Gemini 3 image models think first, and may sketch while thinking
            blob = part.get("inlineData") or part.get("inline_data")
            if blob and blob.get("data"):
                img = base64.b64decode(blob["data"]); mime = blob.get("mimeType") or blob.get("mime_type") or mime     # the last one is the finished picture
            elif part.get("text"):
                words.append(part["text"].strip())
    if img is None:
        why = (data.get("promptFeedback") or {}).get("blockReason") or ((data.get("candidates") or [{}])[0].get("finishReason"))
        return None, ("Gemini wouldn't make that one" if why and why not in ("STOP",) else "Gemini sent words but no picture") + (f" ({why})" if why else "")
    os.makedirs(OUT, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", " ", prompt.lower().split(": ")[-1]).strip()[:40].replace(" ", "-") or "picture"
    path = os.path.join(OUT, f"{time.strftime('%Y-%m-%d %H.%M.%S')} {slug}" + (".jpg" if "jpeg" in mime else ".webp" if "webp" in mime else ".png"))
    with open(path, "wb") as f:
        f.write(img)
    last.update(path=path, prompt=prompt, at=time.monotonic(), mime=mime)
    print(f"   (picture made by {model.split('/')[-1]} in {time.perf_counter() - t0:.1f} s: {path})")
    return path, " ".join(words)[:300]
