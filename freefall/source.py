"""What is behind a window, read directly instead of off the screen.

A browser tab hands over its address and the whole page's text in one call, including everything
below the fold, so nothing has to be scrolled and read a screenful at a time. A window showing a
file (a PDF, a Word document, a text file) is traced back to the file on disk and that is read.

Nothing here touches the network, and nothing is read that the person does not already have open.
"""
import ctypes
import html
import os
import re
import time
import urllib.parse
import zipfile

import screen
from platforms import P

if P.name == "win":
    import comtypes
    from platforms.win.uia import UIA
else:                       # a Mac reads pages through platforms/mac/textbox.py
    UIA = None

    class comtypes:         # a stand-in, so the except clauses below still make sense
        class COMError(Exception):
            pass

LIMIT = 200000          # characters of one page or file kept in memory
MAX_PDF = 80 * 1024 * 1024
TEXT_EXT = (".txt", ".md", ".csv", ".tsv", ".log", ".json", ".ini", ".yml", ".yaml", ".xml", ".py", ".js", ".scad")
FILE_EXT = TEXT_EXT + (".pdf", ".docx")
VIEWERS = ("acro", "sumatra", "foxit", "pdfx", "winword", "wordpad", "notepad", "okular", "evince")   # programs worth asking what they hold open
P_TYPE, P_VALUE, DOCUMENT, TEXT_PATTERN = 30003, 30045, 50030, 10014

_warm = set()           # windows already asked once
_files = {}             # path -> (mtime, text)
_paths = {}             # (hwnd, title) -> (when, path or "")


def clean(text):
    text = text.replace("￼", " ").replace("\xa0", " ").replace("\x00", "")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r" ?\n[ \n]*", "\n", text).strip()


# ---------------------------------------------------------------- pages (browsers, mail, chat apps, editors)

def page(hwnd, limit=LIMIT):
    """(address, text) of the main document in a window. Either may be empty.
    Browsers and web-based apps give the address of the tab and every word on the page, seen or not."""
    if P.name == "mac":
        from platforms.mac import textbox
        where, text = textbox.page(hwnd, limit)
        return where, clean(text)
    if UIA is None:
        return "", ""                           # a platform with nothing behind its windows yet: nothing read, never an error
    try:
        uia = screen._client()
        root = uia.ElementFromHandle(ctypes.c_void_p(hwnd))
        docs = root.FindAll(UIA.TreeScope_Descendants, uia.CreatePropertyCondition(P_TYPE, DOCUMENT))
    except comtypes.COMError:
        return "", ""
    web = local = loose = None
    for i in range(min(docs.Length, 12)):       # the page itself comes first; ads and embedded frames follow
        try:
            doc = docs.GetElement(i)
            where = str(doc.GetCurrentPropertyValue(P_VALUE) or "")
            pattern = doc.GetCurrentPattern(TEXT_PATTERN)
            text = clean(pattern.QueryInterface(UIA.IUIAutomationTextPattern).DocumentRange.GetText(limit)) if pattern else ""
        except (comtypes.COMError, ValueError, OSError):
            continue
        low = where.lower()
        if low.startswith(("http://", "https://")):
            if text:
                return where, text              # a real page with words: that is the one
            web = web or (where, "")
        elif low.startswith("file:///"):
            local = local or (where, text)      # a file shown in a browser, or the shell of a desktop app
        elif text and (loose is None or len(text) > len(loose[1])):
            loose = ("", text)
    return web or local or loose or ("", "")


def public_address(where):
    """An address without its query string, which is where sign-in tokens and search terms live."""
    if not where.lower().startswith(("http://", "https://")):
        return where
    u = urllib.parse.urlsplit(where)
    return f"{u.scheme}://{u.netloc}{u.path}"


# ---------------------------------------------------------------- files

def _resolve_recent(title):
    """A file named in the window title, found through Windows' own list of recently opened files."""
    recent = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
    low = title.lower()
    hits = []
    try:
        for name in os.listdir(recent):
            base = name[:-4] if name.lower().endswith(".lnk") else name
            stem, ext = os.path.splitext(base)
            if ext.lower() in FILE_EXT and len(stem) > 2 and (base.lower() in low or re.search(r"(?<![\w.-])" + re.escape(stem.lower()) + r"(?![\w-])", low)):
                hits.append(os.path.join(recent, name))
    except OSError:
        return ""
    hits.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    for link in hits[:3]:
        try:
            import comtypes.client
            target = comtypes.client.CreateObject("WScript.Shell").CreateShortcut(link).TargetPath
            if target and os.path.isfile(target):
                return target
        except Exception:
            continue
    return ""


def _from_process(hwnd, title):
    """A file the window's own program was started with or is holding open, if its name is in the title."""
    try:
        import psutil
        proc = psutil.Process(screen._pid(hwnd))
        exe = proc.name().lower()
    except Exception:
        return ""
    low = title.lower()

    def fits(path):
        base = os.path.basename(path).lower()
        return os.path.splitext(base)[1] in FILE_EXT and (base in low or os.path.splitext(base)[0] in low)

    try:
        for arg in proc.cmdline()[1:]:          # opened by double-click or "Open with": the path is right there
            if fits(arg) and os.path.isfile(arg):
                return os.path.abspath(arg)
    except Exception:
        pass
    path = _resolve_recent(title)               # opened from inside the app: Windows still noted it
    if path or not any(k in exe for k in VIEWERS):
        return path
    try:                                        # last resort, and slow (a few hundred ms): what a reader is holding open
        for p in [proc] + proc.children()[:4]:
            for f in p.open_files():
                if fits(f.path):
                    return f.path
    except Exception:
        pass
    return ""


def file_of(hwnd, where=""):
    """The file on disk a window is showing, or ""."""
    if where.lower().startswith("file:///"):
        path = urllib.parse.unquote(urllib.parse.urlsplit(where).path)
        path = path.lstrip("/").replace("/", os.sep) if os.name == "nt" else path      # "/C:/..." on Windows; "/Users/..." elsewhere
        return path if os.path.isfile(path) else ""
    if where:
        return ""                                # a web page: there is no local file
    title = screen.window_title(hwnd)
    if not re.search(r"\w", title):
        return ""
    key = (hwnd, title)
    hit = _paths.get(key)
    if hit and time.monotonic() - hit[0] < 20:
        return hit[1]
    path = _from_process(hwnd, title)
    if len(_paths) > 40:
        _paths.clear()
    _paths[key] = (time.monotonic(), path)
    return path


def _pdf(path, limit):
    if os.path.getsize(path) > MAX_PDF:
        return ""
    import pypdf
    reader = pypdf.PdfReader(path)
    if reader.is_encrypted:
        try:
            reader.decrypt("")                   # many PDFs are "protected" with an empty password
        except Exception:
            return ""
    out, size = [], 0
    for n, pg in enumerate(reader.pages, 1):
        try:
            words = clean(pg.extract_text() or "")
        except Exception:
            words = ""
        if words:
            out.append(f"[page {n}]\n{words}")
            size += len(words)
        if size >= limit:
            break
    return "\n\n".join(out)


def _docx(path, limit):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>|<w:br[^>]*/>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    return clean(html.unescape(re.sub(r"<[^>]+>", "", xml)))[:limit]


def read_file(path, limit=LIMIT):
    """The words in a PDF, Word document or text file. "" if it cannot be read (a scan, a locked file, an unknown type)."""
    ext = os.path.splitext(path)[1].lower()
    try:
        stamp = os.path.getmtime(path)
        hit = _files.get(path)
        if hit and hit[0] == stamp:
            return hit[1]
        if ext == ".pdf":
            text = _pdf(path, limit)
        elif ext == ".docx":
            text = _docx(path, limit)
        elif ext in TEXT_EXT:
            with open(path, "rb") as f:
                raw = f.read(limit * 4)
            text = clean(raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace"))[:limit]
        else:
            return ""
    except Exception:
        return ""
    if len(_files) > 8:
        _files.clear()
    _files[path] = (stamp, text)
    return text


# ---------------------------------------------------------------- the one call the rest of Bubbl uses

def behind(hwnd, limit=LIMIT):
    """What the window is showing, read from the source: {"kind", "where", "text"} or None.
    kind is "pdf", "docx", "text" (a file on disk), "web" (a page in a browser) or "app" (a document pane in some other program)."""
    if not hwnd:
        return None
    where, text = page(hwnd, limit)
    if hwnd not in _warm:
        # A browser only starts describing a page when first asked, and the first answer can be a fragment.
        # Ask once more, the first time we meet a window, and keep the fuller answer.
        if len(_warm) > 60:
            _warm.clear()
        _warm.add(hwnd)
        if screen._class(hwnd).startswith(("Chrome_", "Mozilla")):
            time.sleep(0.35)
            again = page(hwnd, limit)
            if len(again[1]) > len(text) or (again[0] and not where):
                where, text = again
    path = file_of(hwnd, where)
    if path:
        words = read_file(path, limit)
        if words:
            ext = os.path.splitext(path)[1].lower()
            return {"kind": ext[1:] if ext in (".pdf", ".docx") else "text", "where": path, "text": words}
    if len(text) >= 40:
        return {"kind": "web" if where else "app", "where": where, "text": text[:limit]}
    return None


_where = {}


def where(hwnd):
    """One short line saying what a window is showing, for a model: a page address or a file path. "" if neither."""
    if not hwnd:
        return ""
    key = (hwnd, screen.window_title(hwnd))
    hit = _where.get(key)
    if hit and time.monotonic() - hit[0] < 5:
        return hit[1]
    try:
        address, _ = page(hwnd, 1)
        path = file_of(hwnd, address)
    except Exception:
        return ""
    line = f"File open in it: {path}\n" if path else f"Page open in it: {public_address(address)}\n" if address.lower().startswith("http") else ""
    if len(_where) > 40:
        _where.clear()
    _where[key] = (time.monotonic(), line)
    return line


def excerpt(found, start=0, size=12000):
    """A slice of a page or file for a model, with a note saying how to get the rest."""
    if not found:
        return "Nothing readable is behind this window; use the controls list."
    text = found["text"]
    start = max(0, min(int(start), len(text)))
    part = text[start:start + size]
    more = len(text) - (start + len(part))
    head = f'{found["kind"]} {public_address(found["where"]) or "document"}, characters {start} to {start + len(part)} of {len(text)}'
    tail = f"\n[{more} more characters: read again with start={start + len(part)}]" if more > 0 else ""
    return f"[{head}]\n{part}{tail}"
