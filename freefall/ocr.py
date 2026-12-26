"""Reads words straight off the pixels, for apps that don't describe themselves to Windows
(3D tools, some slicers, remote desktops, pictures of text). Uses the OCR engine built into Windows
or macOS, so nothing is downloaded and nothing leaves the PC."""
import asyncio
from platforms import P

_engine = None


def available():
    try:
        _get()
        return True
    except Exception:
        return False


def _mac_classes():
    """macOS's own text recognition (the Vision framework), loaded straight from the system: nothing to install."""
    global _engine
    if _engine is None:
        import objc
        space = {}
        objc.loadBundle("Vision", space, bundle_path="/System/Library/Frameworks/Vision.framework")
        objc.registerMetaDataForSelector(b"VNImageRequestHandler", b"performRequests:error:",
                                         {"retval": {"type": b"Z"}, "arguments": {3: {"type_modifier": b"o", "type": b"^@"}}})
        _engine = (space["VNRecognizeTextRequest"], space["VNImageRequestHandler"])
    return _engine


def _mac_read(rect, max_lines):
    import io
    from Foundation import NSData
    l, t, r, b = (int(v) for v in rect)
    if r - l < 20 or b - t < 20:
        return []
    Request, Handler = _mac_classes()
    img = P.screen_grab(bbox=(l, t, r, b), all_screens=True).convert("RGB"); buf = io.BytesIO(); img.save(buf, "PNG"); raw = buf.getvalue()
    req = Request.alloc().init(); req.setRecognitionLevel_(0); req.setUsesLanguageCorrection_(False)      # 0: accurate
    ok, _ = Handler.alloc().initWithData_options_(NSData.dataWithBytes_length_(raw, len(raw)), None).performRequests_error_([req], None)
    if not ok:
        return []
    w, h, out = r - l, b - t, []

    def place(box):                                      # fractions of the picture, measured up from its bottom left
        x, y = box.origin.x, 1.0 - box.origin.y - box.size.height
        return int(l + x * w), int(t + y * h), int(l + (x + box.size.width) * w), int(t + (y + box.size.height) * h)
    for ob in req.results() or []:
        best = ob.topCandidates_(1)
        text = str(best[0].string()).strip() if best else ""
        if not text:
            continue
        box = place(ob.boundingBox()); words, at, n = [], 0, max(1, len(text))
        for word in text.split():                        # each word's share of the line, by its letters: close enough to click
            i = text.index(word, at); at = i + len(word)
            words.append((word, (int(box[0] + (box[2] - box[0]) * i / n), box[1], int(box[0] + (box[2] - box[0]) * at / n), box[3])))
        out.append({"text": text, "rect": box, "words": words})
    out.sort(key=lambda o: (o["rect"][1] // 10, o["rect"][0]))
    return out[:max_lines]


def _get():
    global _engine
    if P.name == "mac":
        return _mac_classes()
    if _engine is None:
        from winrt.windows.media.ocr import OcrEngine
        _engine = OcrEngine.try_create_from_user_profile_languages()
        if _engine is None:
            raise RuntimeError("no OCR language installed")
    return _engine


async def _recognize(img):
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter
    w = DataWriter()
    w.write_bytes(img.tobytes())
    bmp = SoftwareBitmap.create_copy_from_buffer(w.detach_buffer(), BitmapPixelFormat.RGBA8, img.width, img.height, BitmapAlphaMode.PREMULTIPLIED)
    return await _get().recognize_async(bmp)


def read_rect(rect, max_lines=160):
    """Text lines inside a screen rectangle (left, top, right, bottom): [{"text", "rect"}], top to bottom.
    Runs on its own thread: the Windows OCR engine and the screen reader want different COM setups."""
    import threading
    box = []

    def work():
        try:
            box.append(_read_rect(rect, max_lines))
        except Exception:
            box.append([])
    th = threading.Thread(target=work)
    th.start()
    th.join(20)
    return box[0] if box else []


def _read_rect(rect, max_lines):
    if P.name == "mac":
        return _mac_read(rect, max_lines)
    import ctypes
    from PIL import ImageGrab
    u = ctypes.windll.user32
    vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)            # a maximised window hangs a few pixels off screen
    l, t = max(vx, int(rect[0])), max(vy, int(rect[1]))
    r, b = min(vx + u.GetSystemMetrics(78), int(rect[2])), min(vy + u.GetSystemMetrics(79), int(rect[3]))
    if r - l < 20 or b - t < 20:
        return []
    img = P.screen_grab(bbox=(l, t, r, b), all_screens=True).convert("RGBA")
    scale = 1.0
    limit = 4000                                     # keeps big screens quick; the engine's own cap is higher
    if max(img.size) > limit:
        scale = limit / max(img.size)
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    result = asyncio.run(_recognize(img))
    out = []
    for line in result.lines:
        words = list(line.words)
        if not words or not line.text.strip():
            continue
        x0 = min(w.bounding_rect.x for w in words); y0 = min(w.bounding_rect.y for w in words)
        x1 = max(w.bounding_rect.x + w.bounding_rect.width for w in words); y1 = max(w.bounding_rect.y + w.bounding_rect.height for w in words)
        out.append({"text": line.text.strip(), "rect": (int(l + x0 / scale), int(t + y0 / scale), int(l + x1 / scale), int(t + y1 / scale)),
                    "words": [(w.text, (int(l + w.bounding_rect.x / scale), int(t + w.bounding_rect.y / scale), int(l + (w.bounding_rect.x + w.bounding_rect.width) / scale),
                                        int(t + (w.bounding_rect.y + w.bounding_rect.height) / scale))) for w in words]})
        if len(out) >= max_lines:
            break
    return out
