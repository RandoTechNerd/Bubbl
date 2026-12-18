"""Know me: small things about this person that help the AI understand what they mean ("open my budget sheet", "the
printing folder"). Every source is OFF until switched on in Settings, read only (never written), stays on this PC, and
is only sent along as context with AI-mode requests. Never passwords, cookies, history or autofill.
"""
import glob
import json
import os
import time
from urllib.parse import urlparse

SOURCES = [
    ("know_bookmarks", "Chrome and Edge bookmarks",
     "Reads the names and web addresses of your bookmarks from Chrome's and Edge's bookmark files. Not passwords, cookies, "
     "history or autofill. It stays on this PC and is only sent as context with AI-mode requests."),
    ("know_folders", "Recent folders",
     "Reads the names of folders you opened lately in File Explorer (from Windows' Recent list), so 'the invoices folder' "
     "means yours. Not what's in them. It stays on this PC and is only sent as context with AI-mode requests."),
    ("know_apps", "Apps you have",
     "Reads the names of the apps in your Start menu, so a name I mishear still finds the right app. Nothing else about "
     "them. It stays on this PC and is only sent as context with AI-mode requests."),
]
READS = []           # which sources were read this run (tests check nothing is read while everything is off)
_cache = {}


def _local(*parts):
    return os.path.join(os.environ.get("LOCALAPPDATA") or "", *parts)


def bookmarks(limit=40):
    """[(name, site)] from Chrome's and Edge's own bookmark files, newest profiles first. Read only."""
    READS.append("know_bookmarks")
    out = []
    for path in glob.glob(_local("Google", "Chrome", "User Data", "*", "Bookmarks")) + glob.glob(_local("Microsoft", "Edge", "User Data", "*", "Bookmarks")):
        try:
            with open(path, encoding="utf-8") as f:
                roots = json.load(f).get("roots", {})
        except Exception:
            continue
        def walk(node):
            if node.get("type") == "url":
                site = urlparse(node.get("url", "")).netloc.replace("www.", "")
                if site and not site.startswith(("localhost", "127.")):
                    out.append((str(node.get("name", ""))[:60], site))
            for ch in node.get("children", []) or []:
                walk(ch)
        for r in roots.values():
            if isinstance(r, dict):
                walk(r)
    seen, uniq = set(), []
    for name, site in out:
        if (name, site) not in seen:
            seen.add((name, site)); uniq.append((name, site))
    return uniq[:limit]


def recent_folders(limit=15):
    """Names of folders opened lately in File Explorer (the Recent list's shortcuts that point at folders)."""
    READS.append("know_folders")
    rec = os.path.join(os.environ.get("APPDATA") or "", "Microsoft", "Windows", "Recent")
    out = []
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        for lnk in sorted(glob.glob(os.path.join(rec, "*.lnk")), key=os.path.getmtime, reverse=True)[:120]:
            try:
                target = shell.CreateShortcut(lnk).TargetPath
            except Exception:
                continue
            if target and os.path.isdir(target) and target not in out:
                out.append(target)
            if len(out) >= limit:
                break
    except Exception:
        pass
    return out


def apps(limit=60):
    READS.append("know_apps")
    try:
        import freefall
        return freefall.installed_apps()[:limit]
    except Exception:
        return []


def context(cfg):
    """What the switched-on sources say, as a few lines for the AI. '' when every source is off: then nothing is read."""
    parts = []
    if cfg.get("know_bookmarks"):
        b = _cached("b", bookmarks)
        if b: parts.append("Their bookmarks (name, site): " + "; ".join(f"{n} ({s})" for n, s in b))
    if cfg.get("know_folders"):
        r = _cached("f", recent_folders)
        if r: parts.append("Folders they opened lately: " + "; ".join(r))
    if cfg.get("know_apps"):
        a = _cached("a", apps)
        if a: parts.append("Apps they have: " + ", ".join(a))
    return ("About this person (from sources they switched on in Settings, Know me):\n" + "\n".join(parts) + "\n") if parts else ""


def _cached(key, fn, ttl=300):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn(); _cache[key] = (time.time(), val)
    return val


MEMORY_HEAD = ("# What Bubbl remembers about you\n\n"
               "In AI mode, say \"remember that ...\" and Bubbl adds it here; it reads this before answering. Edit or delete lines any time.\n"
               "It stays on this PC.\n\n")
