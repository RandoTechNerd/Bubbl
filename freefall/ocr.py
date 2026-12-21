"""Reads words straight off the pixels, for apps that don't describe themselves to Windows
(3D tools, some slicers, remote desktops, pictures of text). Uses the OCR engine built into Windows,
so nothing is downloaded and nothing leaves the PC."""
import asyncio
from platforms import P

_engine = None


def available():
    try:
        _get()
        return True
    except Exception:
        return False


def _get():
    global _engine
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
