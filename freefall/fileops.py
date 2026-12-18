"""File Explorer jobs by voice, through Explorer's own shell objects (no clicking about): a new folder, renaming, deleting
to the Recycle Bin (asked first, by the caller), zipping and extracting. Only in the folder the Explorer window shows."""
import os
import re
import zipfile

_L = r"^(?:(?:ok|okay|please|now|and|then|can you|could you|will you|would you|just)[,]?\s+)*"
NEW_FOLDER = re.compile(_L + r"(?:make|create|add|start)? ?(?:a )?new folder(?: (?:called|named|and call it|for))?\s*(?P<name>.*)$", re.I)
RENAME = re.compile(_L + r"rename (?:the (?:file|folder) )?(?P<old>this|it|that|the selected (?:file|folder|one)|.+?)(?: (?:file|folder))? (?:to|as)\s+(?P<new>.+)$"
                    r"|" + _L + r"rename (?P<only>this|it|that)(?: (?:file|folder))?$", re.I)
DELETE = re.compile(_L + r"(?:delete|remove|trash|bin|throw away|get rid of) (?:the )?(?:file|folder)?\s*(?P<name>this|it|that|the selected (?:file|folder|one)|.+?)(?: (?:file|folder))?$", re.I)
ZIP = re.compile(_L + r"(?:zip(?: up)?|compress|make a zip(?: file)? (?:of|from)) (?:the )?(?:file|folder)?\s*(?P<name>this|it|that|.+?)(?: (?:file|folder))?$", re.I)
UNZIP = re.compile(_L + r"(?:extract|unzip|unpack|open up) (?:the )?(?:zip(?: file)?|file|folder)?\s*(?P<name>this|it|that|.+?)(?: (?:zip(?: file)?|file))?$", re.I)
THIS = re.compile(r"^(?:this|it|that|the selected (?:file|folder|one))$", re.I)


def _items(view):
    try:
        f = view.Document.Folder
        return [f.Items().Item(i) for i in range(f.Items().Count)]
    except Exception:
        return []


def selected(view):
    try:
        s = view.Document.SelectedItems()
        return [s.Item(i) for i in range(s.Count)]
    except Exception:
        return []


def find(view, said, zip_only=False):
    """The item in this folder the words name ("the bubbl r5 file"), or the selected one for "this". zip_only: only .zip files
    ("extract r5 drop.zip" is the zip, not the folder of the same name)."""
    if THIS.match(said.strip()):
        sel = selected(view)
        return sel[0] if sel else None
    words = [w for w in re.findall(r"[a-z0-9]+", said.lower()) if w not in ("the", "file", "folder", "zip", "my")]
    best = None
    for it in _items(view):
        if zip_only and not str(it.Path).lower().endswith(".zip"):
            continue
        n = str(it.Name).lower(); score = sum(w in n for w in words) / max(1, len(words))
        if score >= 0.99 and (best is None or len(n) < len(str(best.Name))):
            best = it
    return best


def select(view, item):
    """Make it the one selected (and in view), as if clicked."""
    try:
        view.Document.SelectItem(item, 1 | 4 | 8 | 16)       # select, deselect the others, make visible, focus
        return True
    except Exception:
        return False


def new_folder(path, name):
    name = (name or "New folder").strip().strip(".\"'") or "New folder"
    name = re.sub(r'[<>:"/\\|?*]+', "", name)
    target = os.path.join(path, name); n = 2
    while os.path.exists(target):
        target = os.path.join(path, f"{name} ({n})"); n += 1
    os.makedirs(target)
    return target


def zip_item(item_path):
    base = item_path.rstrip("\\/"); out = base + ".zip"; n = 2
    while os.path.exists(out):
        out = f"{base} ({n}).zip"; n += 1
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if os.path.isdir(base):
            for root, _, files in os.walk(base):
                for f in files:
                    full = os.path.join(root, f); z.write(full, os.path.relpath(full, os.path.dirname(base)))
        else:
            z.write(base, os.path.basename(base))
    return out


def unzip_item(zip_path):
    base = re.sub(r"\.zip$", "", zip_path, flags=re.I); out = base; n = 2
    while os.path.exists(out):
        out = f"{base} ({n})"; n += 1
    with zipfile.ZipFile(zip_path) as z:
        for m in z.namelist():                                   # nothing may land outside the new folder
            if os.path.isabs(m) or ".." in m.replace("\\", "/").split("/"):
                raise ValueError("unsafe path in the zip")
        z.extractall(out)
    return out
