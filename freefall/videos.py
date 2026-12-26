"""Videos on request: "make a video of a fox running through snow", "animate that", "turn my screen into a 5 second video".

Google shut Veo down on the Gemini API (Veo 3.1 preview ended 2026-10-22, Veo 3.0 and 2.0 on 2026-06-30). Its replacement
is Gemini Omni Flash (gemini-omni-1.2-flash, Nov 2026), called through the Interactions API:
    POST https://generativelanguage.googleapis.com/v1beta/interactions
    {"model": "gemini-omni-1.2-flash", "input": "<words>" or [{"type": "image", "data": b64, "mime_type": "image/png"}, {"type": "text", "text": ...}],
     "response_format": {"type": "video", "aspect_ratio": "16:9"|"9:16", "resolution": "360p"|"720p"|"1080p"|"4k", "duration": "3s".."15s"}}
The answer carries the MP4 as base64 (steps[] -> model_output -> content type "video", data), or a files/...:download uri.
Every video has SynthID. Audio is always made with it.

COST: the paid tier only (Google lists no free tier for Omni). About $0.07 a second at 720p ($0.70 for 10 s), $0.023 a
second at 360p, $0.104 at 1080p, $0.209 at 4k (5,792 output tokens a second at 720p, $12 per million). Bubbl says the
price and waits for a yes before every video.

The key: the Images key, else a Gemini key in the Turbo slot. Same inputs as pictures: words, the screen, a file, the
webcam, or the last picture Bubbl made ("animate that"). Videos go to Videos\\Bubbl.
"""
import base64
import json
import os
import re
import time

import images

API = images.API
OUT = os.path.join(os.path.expanduser("~"), "Videos", "Bubbl")
MODEL = "gemini-omni-1.2-flash"
PER_SECOND = {"360p": 0.023, "720p": 0.0695, "1080p": 0.104, "4k": 0.209}
last = {"path": "", "prompt": "", "at": 0.0}

_NOUN = r"(?:video|clip|animation|movie|film|short|cartoon clip|animated gif|gif|reel|teaser)"
WANT = re.compile(rf"^(?:(?:hey |ok )?(?:can you|could you|please|now|and)\s+)*(?:make|create|generate|render|produce|shoot|film|give me|show me|do) (?:me |us )?(?:an? |another |some |a short |a quick |a little )?(?:\d+[- ]second |\w+[- ]second |short |quick |little |vertical |portrait |landscape |widescreen )*{_NOUN}s?\b(?P<what>.*)$"
                  rf"|^(?:(?:can you|could you|please|now|and)\s+)*(?:animate|bring (?:it|that|this|the picture|the image|the photo) to life\b)(?P<what2>.*)$"
                  rf"|^(?:(?:can you|could you|please|now|and)\s+)*(?:turn|make|convert) (?P<what3>.+?) (?:into|to|as) (?:an? |the )?(?:\d+[- ]second |short |quick |vertical )*{_NOUN}\b(?P<rest>.*)$", re.I)
LAST = re.compile(r"\b(?:that|this|it|the (?:last )?(?:picture|image|photo|one you made|drawing))\b", re.I)
STATUS = re.compile(r"^(?:can you |are you able to )?(?:make|create|generate) (?:videos|video clips|animations)$|^(?:is|are) (?:the )?videos? (?:making |generation )?(?:on|set up|working|available)$", re.I)


def wanted(plain):
    return bool(WANT.match(plain.strip(" .!?")))


def source(plain):
    """Where the first frame comes from: 'screen', 'camera', 'file', 'last' (the last picture), or ''."""
    p = plain.strip(" .!?")
    for name, rx in images.SRC:
        if rx.search(p):
            return name
    if re.search(r"\b(?:turn|make|convert) (?:my |the |this )(?:screen|desktop|window)\b|\b(?:of|from) (?:my |the )screen\b", p, re.I):
        return "screen"
    m = WANT.match(p)
    tail = ((m.group("what2") or "") if m and m.group("what2") is not None else (m.group("what3") or "") if m and m.group("what3") is not None else "") if m else ""
    if m and (m.group("what2") is not None or m.group("what3") is not None) and (not tail.strip() or LAST.match(tail.strip())):
        return "last"
    return ""


def settings_from(plain):
    """(seconds, aspect, resolution) from the words, with Bubbl's defaults: 8 s, 16:9, 720p."""
    p = plain.lower()
    words = {"three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15}
    m = re.search(r"\b(\d{1,2}|" + "|".join(words) + r")[- ]?(?:seconds?|secs?|s)\b", p)
    secs = (int(m.group(1)) if m.group(1).isdigit() else words[m.group(1)]) if m else 8
    aspect = "9:16" if re.search(r"\b(?:vertical|portrait|9:16|phone|tiktok|reels?|shorts|youtube short)\b", p) else "16:9"
    res = "1080p" if re.search(r"\b(?:1080p?|full hd|hd)\b", p) else "4k" if re.search(r"\b4k\b", p) else "360p" if re.search(r"\b(?:360p?|low quality|cheap|draft)\b", p) else "720p"
    return max(3, min(15, secs)), aspect, res


def cost(seconds, resolution="720p"):
    return seconds * PER_SECOND.get(resolution, PER_SECOND["720p"])


def price_words(seconds, resolution="720p"):
    c = cost(seconds, resolution)
    return f"about {c * 100:.0f} cents" if c < 1 else f"about ${c:.2f}"


def key(cfg=None):
    """The Images key, else a Gemini key kept in the Turbo slot, else GEMINI_API_KEY."""
    cfg = cfg if cfg is not None else images._settings()
    k = images.key(cfg)
    if not k and cfg.get("turbo_key"):
        t = images._unprotect(cfg["turbo_key"]).strip()
        if t.startswith(images.GEMINI_PREFIXES):
            k = t
    return k


def pick_model(k):
    """The newest Omni video model this key can see, or ''."""
    try:
        status, out = images._http("GET", f"{API}/models?pageSize=300", headers={"x-goog-api-key": k}, timeout=12.0)
        names = [m["name"].split("/")[-1] for m in json.loads(out.decode("utf-8")).get("models") or []] if status == 200 else []
    except (OSError, ValueError):
        return ""
    omni = [n for n in names if re.match(r"gemini-omni-[\d.]+-flash$", n)]
    if omni:
        return sorted(omni, key=lambda n: [int(x) for x in re.findall(r"\d+", n)])[-1]
    return MODEL if MODEL in names else ""


def check(k=None):
    """(available, words) for a key, with nothing made and nothing charged: the model list, then a request Google turns
    down for its length (it checks the key and the model first). Billing itself only shows on a first real video."""
    k = (k if k is not None else key()) or ""
    if not k:
        return False, "No Gemini key yet. Paste it in Settings, under AI and API keys, Google Gemini API key."
    model = pick_model(k)
    if not model:
        return False, "This key can't see a video model. Google's video model is Gemini Omni Flash; it is for the paid tier only, so turn on billing for the key's project in Google AI Studio."
    try:
        status, out = images._http("POST", f"{API}/interactions", {"model": model, "input": "check", "response_format": {"type": "video", "duration": "99s"}},
                                   {"x-goog-api-key": k, "Content-Type": "application/json"}, timeout=30.0)
        msg = ((json.loads(out.decode("utf-8")).get("error") or {}).get("message") or "")
    except (OSError, ValueError) as e:
        return False, f"Couldn't reach Google ({str(e)[:60]})."
    if status == 400 and re.search(r"duration|exceeds", msg, re.I):
        return True, f"Videos look available with {model} (about 7 cents a second at 720p, paid tier). Google confirms billing on the first real video."
    if status in (401, 403):
        return False, "Google turned the key down for video" + (f": {msg[:140]}" if msg else ".") + " Video needs the paid tier: turn on billing in Google AI Studio."
    if status == 429:
        return False, "Google says this key has no video quota" + (f": {msg[:140]}" if msg else ".") + " Video needs the paid tier: turn on billing in Google AI Studio."
    return False, f"Google answered {status}" + (f": {msg[:160]}" if msg else ".")


def _find_video(data):
    """(bytes, '') or (None, uri) from an Interactions answer, wherever Google put it."""
    out = data.get("output_video") or {}
    if out.get("data"):
        return base64.b64decode(out["data"]), ""
    uri = out.get("uri", "")
    for st in data.get("steps") or []:
        for c in (st.get("content") or []) if isinstance(st.get("content"), list) else [st.get("content") or {}]:
            if isinstance(c, dict) and c.get("type") == "video":
                if c.get("data"):
                    return base64.b64decode(c["data"]), ""
                uri = uri or c.get("uri", "")
    for o in data.get("outputs") or []:
        if isinstance(o, dict) and o.get("type") == "video" and o.get("data"):
            return base64.b64decode(o["data"]), ""
    return None, uri


def make(prompt, ref=None, seconds=8, aspect="16:9", resolution="720p", timeout=900.0, progress=None):
    """(path to the saved MP4, '') or (None, why not). Takes minutes: call it on a thread. progress(seconds_waited) is
    called about every 5 seconds while Google works on it."""
    k = key()
    if not k:
        return None, "no key"
    model = pick_model(k) or MODEL
    fmt = {"type": "video", "aspect_ratio": aspect, "resolution": resolution, "duration": f"{max(3, min(15, int(seconds)))}s"}
    inp = prompt
    if ref and os.path.exists(ref):
        try:
            mime, data = images.load_ref(ref)
        except ValueError as e:
            return None, str(e)
        if mime not in ("image/png", "image/jpeg"):
            mime = "image/png"
        inp = [{"type": "image", "data": base64.b64encode(data).decode("ascii"), "mime_type": mime}, {"type": "text", "text": prompt}]
    body = {"model": model, "input": inp, "response_format": fmt}
    import threading
    box = {}

    def call():
        try:
            box["r"] = images._http("POST", f"{API}/interactions", body, {"x-goog-api-key": k, "Content-Type": "application/json"}, timeout=timeout)
        except OSError as e:
            box["e"] = str(e)
    t0 = time.monotonic(); th = threading.Thread(target=call, daemon=True); th.start()
    while th.is_alive():
        th.join(5.0)
        if progress and th.is_alive():
            try:
                progress(time.monotonic() - t0)
            except Exception:
                pass
    if "e" in box:
        return None, f"couldn't reach Google ({box['e'][:60]})"
    status, out = box["r"]
    try:
        data = json.loads(out.decode("utf-8"))
    except ValueError:
        data = {}
    if status >= 400:
        msg = ((data.get("error") or {}).get("message") or "")[:200]
        if status in (401, 403):
            return None, "Google turned the key down for video. Video needs the paid tier: turn on billing in Google AI Studio" + (f" ({msg[:100]})" if msg else "")
        if status == 429:
            return None, "Google says this key has no video quota right now. Video needs the paid tier" + (f" ({msg[:100]})" if msg else "")
        return None, f"Google said: {msg or status}"
    raw, uri = _find_video(data)
    if raw is None and uri:
        try:
            st2, raw = images._http("GET", uri if "alt=media" in uri else uri + ("&" if "?" in uri else "?") + "alt=media", headers={"x-goog-api-key": k}, timeout=300.0)
            raw = raw if st2 == 200 else None
        except OSError:
            raw = None
    if not raw:
        return None, "Google answered, but sent no video"
    os.makedirs(OUT, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", " ", prompt.lower().split(": ")[-1]).strip()[:40].replace(" ", "-") or "video"
    path = os.path.join(OUT, f"{time.strftime('%Y-%m-%d %H.%M.%S')} {slug}.mp4")
    with open(path, "wb") as f:
        f.write(raw)
    last.update(path=path, prompt=prompt, at=time.monotonic())
    print(f"   (video made by {model} in {time.monotonic() - t0:.0f} s: {path})")
    return path, ""


def latest(max_age=3600.0):
    """The last video Bubbl made: this run's, else the newest in Videos\\Bubbl within the hour. '' when none."""
    if last.get("path") and os.path.exists(last["path"]):
        return last["path"]
    try:
        files = [os.path.join(OUT, f) for f in os.listdir(OUT) if f.lower().endswith(".mp4")]
    except OSError:
        return ""
    files = [f for f in files if time.time() - os.path.getmtime(f) < max_age]
    return max(files, key=os.path.getmtime) if files else ""


def ref_prompt(plain, src):
    what = {"screen": "a screenshot of my screen", "camera": "a photo from my webcam", "file": "a picture I chose", "last": "the picture you made a moment ago"}.get(src, "a picture")
    return f"The attached image is {what}. Use it as the first frame or the reference for this video: {plain.strip()}"
