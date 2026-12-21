"""Finding installed apps by the name someone says: Start menu shortcuts, Store apps, and the favourites they use most."""
import os
import re
import sys
import screen
import freefall as ff


FAVOURITES = []        # the apps this person said they use most (setup chat): the first place to look when a name is unclear


_installed = []


def installed_apps():
    """Names of the programs in the Start menu, read once."""
    if not _installed:
        for root in (os.path.join(os.environ.get("PROGRAMDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
                     os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")):
            for _, _, files in os.walk(root):
                for f in files:
                    name = os.path.splitext(f)[0]
                    if f.lower().endswith(".lnk") and not re.search(r"uninstall|readme|help|website|license|documentation", name, re.I) and name not in _installed:
                        _installed.append(name)
        for name in app_ids():           # Store apps (Claude, Teams, WhatsApp...) have no shortcut in those folders
            if name not in _installed:
                _installed.append(name)
        _installed.append("")           # looked, even if nothing was found
    return [n for n in _installed if n]


_APP_IDS = {}
import threading as _threading
_APP_LOCK = _threading.Lock()


def is_app_window(name, title):
    """Is this window title the app called `name`? "Claude" yes; "Claude Play - File Explorer" no."""
    n, t = name.lower().strip(), title.lower().strip()
    return t == n or any(t.endswith(sep + n) or t.startswith(n + sep) for sep in (" - ", " | ", " \u2013 ", " \u2014 "))      # "BREPcode | Type it..." puts its name first


def app_ids():
    """Every app Windows lists under All apps, Store apps included: {name: how to start it}. Read once (at start, in the
    background; a request that comes first waits for that read rather than seeing half of it)."""
    with _APP_LOCK:
        return _app_ids()


def _app_ids():
    if not _APP_IDS and sys.platform == "darwin":
        try:
            from platforms.mac import opener
            _APP_IDS.update(opener.apps())                       # the Applications folders: {name: the .app}
        except Exception as e:
            print(f"   (could not read the app list: {type(e).__name__})")
    if not _APP_IDS:
        try:
            import comtypes, comtypes.client
            try: comtypes.CoInitialize()
            except Exception: pass
            folder = comtypes.client.CreateObject("Shell.Application").NameSpace("shell:AppsFolder")
            for item in folder.Items():
                name, path = str(item.Name or ""), str(item.Path or "")
                if name and path and not re.search(r"uninstall|readme|help|website|license|documentation", name, re.I):
                    _APP_IDS.setdefault(name, path)
        except Exception as e:
            print(f"   (could not read the app list: {type(e).__name__})")
        _APP_IDS.setdefault("", "")
    return {k: v for k, v in _APP_IDS.items() if k}


def installed_id(spoken):
    """(name, start id) of the installed app someone named ("claude", "the claude app"), or None. Exact name first, then one
    whose name starts with it ("teams" -> "Microsoft Teams" counts too, as its last word)."""
    said = re.sub(r"\b(?:the|my|app|application|program|desktop|for me|please)\b", " ", spoken.lower())
    said = " ".join(said.split())
    if len(said) < 3:
        return None
    ids = app_ids()
    for name, aid in ids.items():
        if name.lower() == said or name.lower().replace(" ", "") == said.replace(" ", ""):
            return name, aid
    for name, aid in ids.items():
        words = name.lower().split()
        if name.lower().startswith(said + " ") or (len(words) == 2 and words[1] == said):
            return name, aid
    return None


def favourite(spoken):
    """The app this person uses that an unclear word most likely means ("cloud", "clod" -> Claude), or None."""
    import difflib
    said = [w for w in "".join(ch if ch.isalnum() else " " for ch in spoken.lower()).split() if len(w) >= 3]
    best, top = None, 0.0
    for name in FAVOURITES:
        first = name.lower().split()[0]; nb = screen._bones(first)
        for w in said:
            wb = screen._bones(w)
            s = 1.0 if w == first else max(difflib.SequenceMatcher(None, w, first).ratio(), difflib.SequenceMatcher(None, wb, nb).ratio() * 0.97 if min(len(wb), len(nb)) >= 2 else 0.0)
            if s > top:
                best, top = name, s
    return best if top >= 0.74 else None


def apps_named(answer):
    """The apps someone listed when asked what they use most: matched, by spelling or by sound, against what is installed and open."""
    said = [w for w in "".join(ch if ch.isalnum() else " " for ch in answer.lower()).split() if len(w) >= 3]
    known = []
    for _, group in ff.KINDS:
        known += [n.title() for n in group]
    pool = known + [t.split(" - ")[-1].strip() for _, t in screen.list_windows()] + installed_apps()
    out = []
    for name in pool:
        first = name.lower().split()[0] if name.strip() else ""
        if len(first) < 3 or any(o.lower().split()[0] == first for o in out):
            continue
        whole = name.lower() in answer.lower()
        sounds = any(w == first or (len(first) >= 4 and screen._bones(w) == screen._bones(first) and len(screen._bones(first)) >= 3) for w in said)
        if whole or sounds:
            out.append(name)
    return out[:10]


def find_app(name):
    """The open window someone named, allowing for the recogniser getting the name a little wrong ("cloud" for Claude).
    An app the person said they use a lot is tried before a guess from what merely happens to be open."""
    hit = screen.match_window(name)
    if hit:
        return hit
    fav = favourite(name)
    return (screen.match_window(fav) if fav else None) or screen.guess_window(name)
