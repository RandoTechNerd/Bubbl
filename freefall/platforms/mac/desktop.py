"""The files on a Mac's desktop: moving one without ever replacing another, and seeing where their icons are.

renamex_np with RENAME_EXCL, which the system itself refuses when the name is taken (a plain rename replaces the
  other file without a word). A disk that cannot do that (some network ones) gets a look first, then a plain rename.
icons() reads Finder's desktop through Accessibility, which Bubbl already has. (Asking Finder itself would bring up another
  permission question.) Finder shows a moved file up to four seconds late, seen in a recording on 2026-12-22, so what is
  read here is what the person sees, not what is on the disk.
wallpaper() is the desktop picture's own window, photographed alone with macOS's screencapture.
"""
import ctypes
import ctypes.util
import errno
import os

_RENAME_EXCL = 0x4
_libc = None


def _renamex(src, dst):
    """0 when it was moved, else the error number."""
    global _libc
    if _libc is None:
        _libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
        _libc.renamex_np.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        _libc.renamex_np.restype = ctypes.c_int
    return 0 if _libc.renamex_np(os.fsencode(src), os.fsencode(dst), _RENAME_EXCL) == 0 else ctypes.get_errno()


def move(src, dst):
    try:
        err = _renamex(src, dst)
    except (AttributeError, OSError):
        err = errno.ENOTSUP
    if err in (errno.ENOTSUP, errno.EINVAL, errno.ENOSYS):
        if os.path.lexists(dst):
            err = errno.EEXIST
        else:
            os.rename(src, dst)
            return
    if err:
        raise OSError(err, os.strerror(err), src, None, dst)      # EEXIST arrives as FileExistsError, EPERM as PermissionError


# ------------------------------------------------------------------ where the icons are (looks only)
_ATTRS = ["AXRole", "AXTitle", "AXFilename", "AXDescription", "AXURL", "AXPosition", "AXSize", "AXChildren"]


def _all_of(el):
    import ApplicationServices as AX
    err, vals = AX.AXUIElementCopyMultipleAttributeValues(el, _ATTRS, 0, None)
    if err != 0 or vals is None:
        return None
    return {n: None if v is not None and type(v).__name__.startswith("AXValueRef") and AX.AXValueGetType(v) == AX.kAXValueAXErrorType else v
            for n, v in zip(_ATTRS, vals)}


def _label(a):
    url = a.get("AXURL")
    if url is not None:
        try:
            name = url.lastPathComponent() if hasattr(url, "lastPathComponent") else os.path.basename(str(url).rstrip("/"))
            if name:
                return str(name)
        except Exception:
            pass
    return next((v.strip() for v in (a.get("AXFilename"), a.get("AXTitle"), a.get("AXDescription")) if isinstance(v, str) and v.strip()), "")


def picture_part(l, t, r, b):
    """An icon's box may be the picture alone or have the name under it as well: the picture part of it, a square."""
    w, h = r - l, b - t; side = w
    if h > w * 1.2:
        side = min(w, h - 30)
    elif w > h * 1.15:
        side = h - 36 if h >= 76 else h
    x = (l + r) // 2
    return x - side // 2, t, x - side // 2 + side, t + side


def icons():
    import ApplicationServices as AX
    from AppKit import NSRunningApplication
    from platforms.mac import ax
    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.finder")
    if not apps:
        return []
    app = AX.AXUIElementCreateApplication(apps[0].processIdentifier()); AX.AXUIElementSetMessagingTimeout(app, 1.5)
    err, kids = AX.AXUIElementCopyAttributeValue(app, "AXChildren", None)
    pictures, others, seen = [], [], 0
    stack = [(k, 0) for k in (kids or [])] if err == 0 else []
    while stack and seen < 3000:
        el, depth = stack.pop(0); seen += 1
        a = _all_of(el)
        if not a:
            continue
        role = a.get("AXRole") or ""
        if depth == 0 and role != "AXScrollArea":                    # its windows and menus: the desktop is the one scroll area beside them
            continue
        box, name = ax._rect(a), _label(a)
        if depth and name and box and 12 <= box[2] - box[0] <= 400 and 12 <= box[3] - box[1] <= 400 and role not in ("AXScrollBar", "AXButton"):
            (pictures if role == "AXImage" else others).append((name, picture_part(*box)))
        if depth < 5:
            stack += [(k, depth + 1) for k in (a.get("AXChildren") or [])]
    return pictures or others


def changed(folders):
    try:
        from AppKit import NSWorkspace
        for f in folders:
            NSWorkspace.sharedWorkspace().noteFileSystemChanged_(f)
    except Exception:
        pass                                                         # only a nudge: Finder looks by itself a little later


# ------------------------------------------------------------------ pictures
def _wallpaper_window(rect):
    """The number of the desktop picture's window on the screen that rect is on, or 0."""
    import Quartz as Q
    from platforms.mac import windows as _w
    icons_at = Q.CGWindowLevelForKey(Q.kCGDesktopIconWindowLevelKey)
    for w in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID) or []:
        if w.get("kCGWindowLayer", 0) < icons_at and w.get("kCGWindowOwnerName") != "Finder":
            l, t, r, b = _w._rect_of(w)
            if l <= rect[0] and t <= rect[1] and r >= rect[2] and b >= rect[3]:
                return int(w["kCGWindowNumber"]), (l, t, r, b)
    return 0, None


def wallpaper(rect):
    import subprocess
    import tempfile
    from PIL import Image
    num, box = _wallpaper_window(rect)
    if not num:
        return None
    fd, path = tempfile.mkstemp(".png"); os.close(fd)
    try:
        subprocess.run(["screencapture", "-x", "-o", f"-l{num}", path], check=True, timeout=10, capture_output=True)
        with Image.open(path) as im:
            im.load(); img = im.convert("RGB")
    finally:
        try: os.remove(path)
        except OSError: pass
    if img.size != (box[2] - box[0], box[3] - box[1]):
        img = img.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
    return img.crop((rect[0] - box[0], rect[1] - box[1], rect[2] - box[0], rect[3] - box[1]))


def file_picture(path, size=256):
    """What Quick Look shows for it (a film's first frame, a document's first page): macOS's own qlmanage, on its own for each file."""
    import glob
    import shutil
    import subprocess
    import tempfile
    out = tempfile.mkdtemp(prefix="bubbl_ql_")
    try:
        subprocess.run(["qlmanage", "-t", "-s", str(int(size)), "-o", out, path], timeout=4, capture_output=True)
        got = glob.glob(os.path.join(glob.escape(out), "*.png"))
        if not got:
            return None
        with open(got[0], "rb") as f:
            return f.read()
    finally:
        shutil.rmtree(out, ignore_errors=True)
