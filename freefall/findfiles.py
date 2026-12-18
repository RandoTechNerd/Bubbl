"""Finding folders and files by name, the way people say them: the personal folders, the folder that is open,
recent files and the Windows search index. Local, no AI."""
import os
import re
import screen
import ctypes


# Folders and files, by name. Local: it looks in the folder that is open, then in Documents, Desktop and Downloads.
HOMES = {"documents": 5, "document": 5, "docs": 5, "desktop": 0, "music": 13, "videos": 14, "video": 14, "pictures": 39, "photos": 39, "downloads": None}


KINDS_OF_FILE = {"powerpoint": (".pptx", ".ppt"), "power point": (".pptx", ".ppt"), "word document": (".docx", ".doc"), "word doc": (".docx", ".doc"), "excel sheet": (".xlsx", ".xls", ".csv"), "excel file": (".xlsx", ".xls", ".csv"),
                 "deck": (".pptx", ".ppt", ".key", ".odp"), "presentation": (".pptx", ".ppt", ".odp"), "slides": (".pptx", ".ppt"), "slide show": (".pptx", ".ppt"), "slideshow": (".pptx", ".ppt"),
                 "document": (".docx", ".doc", ".odt", ".rtf", ".txt", ".md"), "doc": (".docx", ".doc", ".txt"), "letter": (".docx", ".doc"), "spreadsheet": (".xlsx", ".xls", ".csv"), "workbook": (".xlsx", ".xls"),
                 "pdf": (".pdf",), "picture": (".png", ".jpg", ".jpeg", ".gif", ".webp"), "photo": (".jpg", ".jpeg", ".png", ".heic"), "video": (".mp4", ".mov", ".mkv"), "model": (".stl", ".3mf", ".step", ".obj"), "file": ()}


def home_folder(name):
    """Where one of the personal folders really is on this PC (they are often moved, to OneDrive for one)."""
    code = HOMES.get(name.lower())
    if code is None:
        return os.path.join(os.path.expanduser("~"), "Downloads")
    buf = ctypes.create_unicode_buffer(260)
    return buf.value if ctypes.windll.shell32.SHGetFolderPathW(None, code, None, 0, buf) == 0 and buf.value else os.path.join(os.path.expanduser("~"), name.title())


def explorer_at(hwnd):
    """The File Explorer view for a window, and the folder it is showing: (view, path), or (None, None)."""
    try:
        import comtypes.client
        views = comtypes.client.CreateObject("Shell.Application").Windows()
        for i in range(int(views.Count)):
            try:
                view = views.Item(i)
                if view is not None and int(view.HWND) == int(hwnd):
                    import urllib.parse, urllib.request
                    url = str(view.LocationURL or "")
                    return view, (urllib.request.url2pathname(urllib.parse.urlparse(url).path) if url.startswith("file:") else None)
            except Exception:
                continue
    except Exception:
        pass
    return None, None


def _name_score(asked, name):
    """How well a spoken name fits a file or folder name: words in common, with a little room for how it was heard."""
    want = [w for w in re.findall(r"[a-z0-9]+", asked.lower()) if w not in ("the", "my", "a", "and", "of", "for")]
    have = re.findall(r"[a-z0-9]+", os.path.splitext(name)[0].lower())
    if not want or not have:
        return 0.0
    hit = sum(1.0 if w in have else 0.7 if any(h.startswith(w) or w.startswith(h) for h in have if len(h) > 2 and len(w) > 2) else 0.6 if screen._bones(w) in [screen._bones(h) for h in have] else 0.0 for w in want)
    return hit / len(want) - 0.03 * max(0, len(have) - len(want))


def find_place(asked, roots, folders=True, exts=(), depth=3, limit=6000):
    """The folder or file under these roots whose name best fits what was asked for. Nearest roots win ties."""
    best, seen = (0.0, None), 0
    for rank, root in enumerate(r for r in roots if r and os.path.isdir(r)):
        base = root.rstrip("\\/").count(os.sep)
        for here, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d.lower() not in ("node_modules", "appdata", "__pycache__", "venv", ".venv")]
            if here.count(os.sep) - base >= depth:
                dirs[:] = []
            for n in (dirs if folders else files):
                seen += 1
                if not folders and exts and not n.lower().endswith(exts):
                    continue
                sc = _name_score(asked, n) - 0.02 * rank - 0.01 * (here.count(os.sep) - base)
                if sc > best[0]:
                    best = (sc, os.path.join(here, n))
            if seen > limit:
                break
    return best[1] if best[0] >= 0.6 else None


def recent_file(asked, exts=()):
    """A file opened lately, wherever it lives: Windows keeps a shortcut to each one, so a deck in some far-off folder can still be found by name."""
    folder = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
    best = (0.0, None)
    try:
        names = [n for n in os.listdir(folder) if n.lower().endswith(".lnk")]
    except OSError:
        return None
    for n in names:
        real = n[:-4]
        if exts and not real.lower().endswith(exts) or not os.path.splitext(real)[1]:
            continue
        sc = _name_score(asked, real)
        if sc > best[0]:
            best = (sc, os.path.join(folder, n))
    if best[0] < 0.6:
        return None
    try:
        import win32com.client
        target = win32com.client.Dispatch("WScript.Shell").CreateShortcut(best[1]).TargetPath
        return target if target and os.path.isfile(target) else None
    except Exception:
        return None


def indexed_file(asked, exts=()):
    """A file anywhere in this person's folders, found through the Windows search index (the one the Start menu uses): no walking the disk.
    The best fit by name, the most recently changed first among equals. None when nothing fits well."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", asked) if w.lower() not in ("the", "my", "a", "and", "of", "for", "file")]
    if not words:
        return None
    try:
        import pythoncom, win32com.client
        pythoncom.CoInitialize()
        con = win32com.client.Dispatch("ADODB.Connection"); con.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
        home = os.path.expanduser("~").replace("\\", "/")
        like = " AND ".join(f"System.FileName LIKE '%{w.replace(chr(39), '')}%'" for w in words[:4] if len(w) > 1)
        kinds = (" AND (" + " OR ".join(f"System.FileExtension = '{e}'" for e in exts) + ")") if exts else ""
        rs = win32com.client.Dispatch("ADODB.Recordset")
        rs.Open(f"SELECT TOP 40 System.ItemPathDisplay, System.FileName FROM SystemIndex WHERE SCOPE='file:{home}' AND System.FileAttributes <> 16 AND {like}{kinds} ORDER BY System.DateModified DESC", con)
        found = []
        while not rs.EOF:
            found.append((rs.Fields.Item(0).Value, rs.Fields.Item(1).Value)); rs.MoveNext()
        rs.Close(); con.Close()
    except Exception:
        return None
    best = (0.0, None)
    for i, (path, name) in enumerate(found):
        if not path or "\\appdata\\" in path.lower() or "\\.git\\" in path.lower() or "node_modules" in path.lower():
            continue
        sc = _name_score(asked, name) - 0.002 * i
        if sc > best[0]:
            best = (sc, path)
    return best[1] if best[0] >= 0.6 and best[1] and os.path.exists(best[1]) else None
