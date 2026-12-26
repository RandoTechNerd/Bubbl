"""A Finder window's folder and files, read through Accessibility: no AppleScript, so nothing asks to control Finder.

View answers the few questions fileops.py asks of a File Explorer window on Windows (Document.Folder.Items(),
SelectedItems(), SelectItem()), so making, renaming, zipping and deleting files by voice is the same code on both.
Finder gives every file it shows as an element with a file name and an address; a file outside the visible part of a long
list is there too."""
import os
import time

import ApplicationServices as AX

from platforms.mac import windows as _w

SECONDS = 2.0
_WANT = ["AXRole", "AXFilename", "AXURL", "AXChildren", "AXDescription"]


class Item:
    def __init__(self, path, el=None, row=None, holder=None):
        self.Name, self.Path, self.el, self.row, self.holder = os.path.basename(path), path, el, row, holder


class _Items(list):
    @property
    def Count(self): return len(self)
    def Item(self, i): return self[i]


def _read(el):
    err, vals = AX.AXUIElementCopyMultipleAttributeValues(el, _WANT, 0, None)
    if err != 0 or vals is None: return dict.fromkeys(_WANT)
    return {k: None if type(v).__name__.startswith("AXValueRef") else v for k, v in zip(_WANT, vals)}


def _path(u):
    try:
        p = str((u.filePathURL() or u).path() or "")           # Finder gives file:///.file/id=...: the path it has now
    except Exception:
        return ""
    return p.rstrip("/") if p and os.path.lexists(p) else ""


def is_finder(hwnd):
    return (_w.klass(hwnd) or "").startswith("com.apple.finder")


def _shows(start, most, holder=None, named=None):
    """Files among these elements, in order: at most `most` of them, or only the one called `named`."""
    out, stack, end = _Items(), [(el, None, holder) for el in reversed(start)], time.monotonic() + SECONDS
    while stack and len(out) < most and time.monotonic() < end:
        el, row, holder = stack.pop(); a = _read(el); role = a["AXRole"]
        if role in ("AXToolbar", "AXScrollBar", "AXSplitter", "AXMenuButton", "AXColumn", "AXStaticText") or a["AXDescription"] == "sidebar": continue
        if a["AXFilename"]:
            if named and str(a["AXFilename"]) != named: p = ""
            else: p = _path(a["AXURL"])
            if p: out.append(Item(p, el, row if row is not None else el, holder))
            continue
        if role == "AXRow":
            row = el; kids = list(a["AXChildren"] or [])[:1]   # the name is in the first column
        else:
            kids = list(a["AXChildren"] or [])
            if role in ("AXOutline", "AXList", "AXTable"): holder = el
        for k in reversed(kids): stack.append((k, row, holder))
    return out


def _selected(hwnd):
    """The files selected in it: asked of the list itself, which knows without being walked."""
    stack, seen = [_w.ax_window(hwnd)], 0
    while stack and seen < 200:
        el = stack.pop(0); seen += 1; a = _read(el)
        if a["AXRole"] in ("AXToolbar", "AXScrollBar", "AXSplitter", "AXRow", "AXCell") or a["AXDescription"] == "sidebar": continue
        if a["AXRole"] in ("AXOutline", "AXList", "AXTable"):
            got = _w._attr(el, "AXSelectedRows") or _w._attr(el, "AXSelectedChildren")
            if got: return _shows(list(got), 500, holder=el)
            if a["AXRole"] != "AXList": continue
        stack += list(a["AXChildren"] or [])[:40]
    return _Items()


class _Folder:
    def __init__(self, hwnd): self.hwnd = hwnd

    def Items(self):
        """Everything in the folder, from the disk: a long folder isn't walked on screen."""
        here = folder_of(self.hwnd)
        try:
            if here: return _Items(Item(os.path.join(here, n)) for n in sorted(os.listdir(here)) if not n.startswith("."))
        except OSError: pass                                   # the Trash, or one this app may not look in: what is on screen
        return _shows([_w.ax_window(self.hwnd)], 300)          # a search, or Recents: files from all over


class _Document:
    def __init__(self, hwnd): self.hwnd = hwnd; self.Folder = _Folder(hwnd)
    def SelectedItems(self): return _selected(self.hwnd)

    def SelectItem(self, it, how=0):
        if it.el is None:
            it = next(iter(_shows([_w.ax_window(self.hwnd)], 1, named=it.Name)), None)
            if it is None: raise OSError("Finder isn't showing it")
        for name in ("AXSelectedRows", "AXSelectedChildren"):
            if it.holder is not None and _w._set(it.holder, name, [it.row]): break
        else:
            if not _w._set(it.row, "AXSelected", True): raise OSError("Finder would not select it")
        AX.AXUIElementPerformAction(it.el, "AXScrollToVisible")


class View:
    def __init__(self, hwnd): self.HWND = hwnd; self.Document = _Document(hwnd)


def folder_of(hwnd):
    """The folder it shows, from where its first files are, and only when its name is the window's (a search, Recents and
    tags show files from all over). None when that can't be told: never a guess, since files are made and deleted here."""
    title = _w.title(hwnd); named = lambda p: os.path.basename(p) == title or _shown(p) == title
    for it in _shows([_w.ax_window(hwnd)], 3):
        up = os.path.dirname(it.Path)
        for _ in range(4):                                     # a folder opened in place in list view shows its files too
            if named(up): return up
            up = os.path.dirname(up)
    home = os.path.expanduser("~")                             # an empty folder has no files to go by: one of theirs with that name
    empty = lambda p: os.path.isdir(p) and not [f for f in os.listdir(p) if not f.startswith(".")]
    for p in (os.path.join(home, x, title) for x in ("", "Desktop", "Documents", "Downloads")):
        try:
            if title and empty(p): return p
        except OSError: pass                                   # not one this app may look in
    return None


def _shown(path):
    from Foundation import NSFileManager
    return str(NSFileManager.defaultManager().displayNameAtPath_(path))
