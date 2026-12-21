"""Map an app: click through its tiles and tabs, take a picture of each screen, and write up what is there.

"Map this app" (or "map Outlook") walks the window the way a person would to learn it: every tile and tab at the top
level, then the tabs that each of those reveals. For each screen it saves a screenshot and notes the tabs, the column
headings in the order they appear, and the buttons. The result is a folder of pictures plus map.md and map.json.

Nothing here uses an AI model and nothing leaves the PC. It only ever clicks things that move you around (tabs, tiles,
tree and list entries), never a button whose name suggests it does something (save, send, delete, print...), and it
types nothing. Moving the mouse or saying "stop" ends it, and what it has gathered so far is still written up.
"""
import json
import os
import re
import time

import hands
import screen
from platforms import P

NAV = ("tab", "treeitem", "listitem")                 # roles that take you somewhere rather than do something
SKIP = re.compile(r"\b(?:save|send|submit|delete|remove|erase|discard|print|pay|buy|order now|sign ?out|log ?out|exit|quit|close|cancel|ok|apply|"
                  r"new|add|create|edit|post|publish|approve|reject|release|finali[sz]e|verify|result|accept|run|start|stop|import|export|upload|"
                  r"minimi[sz]e|maximi[sz]e|restore|refresh|reset|clear)\b", re.I)
CHROME = ("minimize", "maximize", "close", "restore", "system", "back", "forward")


def _safe(name):
    return re.sub(r"[^\w.-]+", "_", name).strip("_")[:50] or "screen"


def _shot(hwnd, path):
    from PIL import ImageGrab
    l, t, r, b = screen._window_rect(hwnd)
    P.screen_grab(bbox=(l, t, r, b), all_screens=True).save(path)


def _wait_settled(hwnd, tries=8):
    """Give the screen a moment to finish changing: wait until two looks in a row find the same number of controls."""
    last = -1
    for _ in range(tries):
        time.sleep(0.35)
        els = screen.read(hwnd, rich=True)
        if len(els) == last:
            return els
        last = len(els)
    return screen.read(hwnd, rich=True)


def _stops(elements, tiles=True):
    """The things on a screen that lead somewhere, top to bottom then left to right: tabs, tree and list entries, and tiles
    (big buttons, which is what a tile is to Windows). Anything that sounds like it acts rather than navigates is left out."""
    out = []
    for e in elements:
        name = e["name"].strip()
        w, h = e["rect"][2] - e["rect"][0], e["rect"][3] - e["rect"][1]
        tile = tiles and e["role"] == "button" and w >= 70 and h >= 56 and w * h >= 7000
        if not name or name.lower() in CHROME or SKIP.search(name):
            continue
        if e["role"] in NAV or tile:
            out.append({"name": name, "kind": "tile" if tile else e["role"], "rect": e["rect"]})
    seen, keep = set(), []
    for s in sorted(out, key=lambda s: (s["rect"][1] // 24, s["rect"][0])):
        if (s["kind"], s["name"]) not in seen:
            seen.add((s["kind"], s["name"])); keep.append(s)
    return keep


def describe(elements):
    """What a screen holds, read off its controls: tabs and tiles in order, column headings left to right (a table per row
    of headings), and the buttons."""
    heads = sorted((e for e in elements if e["role"] == "header" and e["name"].strip()), key=lambda e: (e["rect"][1] // 14, e["rect"][0]))
    tables, row = [], None
    for e in heads:
        if row is None or e["rect"][1] // 14 != row:
            tables.append([]); row = e["rect"][1] // 14
        if e["name"].strip() not in tables[-1]:
            tables[-1].append(e["name"].strip())
    stops = _stops(elements)
    return {"tabs": [s["name"] for s in stops if s["kind"] == "tab"], "tiles": [s["name"] for s in stops if s["kind"] == "tile"],
            "entries": [s["name"] for s in stops if s["kind"] in ("treeitem", "listitem")][:60],
            "columns": [t for t in tables if len(t) >= 2],
            "buttons": sorted({e["name"].strip() for e in elements if e["role"] in ("button", "splitbutton", "menuitem") and e["name"].strip() and e["name"].lower() not in CHROME})[:80]}


def survey(hwnd, out_dir, halt=lambda: False, say=lambda text: None, depth=2, limit=120):
    """Walk the window and write the map. Returns (path to map.md, number of screens recorded)."""
    os.makedirs(out_dir, exist_ok=True)
    title = screen.window_title(hwnd)
    screens, visited, count = [], set(), [0]

    def record(path_names, elements):
        count[0] += 1
        file = f"{count[0]:03d}_{_safe('-'.join(path_names) or 'start')}.png"
        try:
            _shot(hwnd, os.path.join(out_dir, file))
        except Exception:
            file = ""
        info = describe(elements); info.update({"path": list(path_names), "picture": file})
        screens.append(info)
        return info

    def click(stop, elements):
        """Find this stop again on the screen as it is now (it may have moved) and click it. False if it has gone."""
        live = [e for e in elements if e["name"].strip() == stop["name"] and (e["role"] == stop["kind"] or (stop["kind"] == "tile" and e["role"] == "button"))]
        if not live:
            return False
        e = min(live, key=lambda e: abs(e["rect"][0] - stop["rect"][0]) + abs(e["rect"][1] - stop["rect"][1]))
        l, t, r, b = e["rect"]
        hands.glide_to((l + r) // 2, (t + b) // 2, 0.12); time.sleep(0.05); hands.click()
        return True

    def walk(path_names, level):
        elements = _wait_settled(hwnd)
        here = record(path_names, elements)
        if level >= depth:
            return
        for stop in _stops(elements, tiles=level == 0):
            key = (stop["kind"], stop["name"])
            if halt() or count[0] >= limit:
                return
            if key in visited or (path_names and stop["name"] == path_names[-1]):
                continue
            visited.add(key)
            if screen.foreground_window() != hwnd:
                screen.activate(hwnd); time.sleep(0.3)
            if path_names:                                       # get back to where this stop lives before clicking it
                now = screen.read(hwnd, rich=True)
                for name, kind in zip(path_names, here.get("_kinds", [])):
                    click({"name": name, "kind": kind, "rect": (0, 0, 0, 0)}, now); now = _wait_settled(hwnd, 4)
                elements = now
            else:
                elements = screen.read(hwnd, rich=True)
            say(f"{' > '.join(path_names + [stop['name']])}"[:90])
            if not click(stop, elements):
                continue
            after = _wait_settled(hwnd)
            front = screen.foreground_window()
            if front and front != hwnd and screen._pid(front) == screen._pid(hwnd):
                # It opened a window of its own: picture that, note it, and come back.
                count[0] += 1
                file = f"{count[0]:03d}_{_safe('-'.join(path_names + [stop['name']]))}_window.png"
                try:
                    _shot(front, os.path.join(out_dir, file))
                except Exception:
                    file = ""
                info = describe(screen.read(front, rich=True)); info.update({"path": path_names + [stop["name"]], "picture": file, "window": screen.window_title(front)})
                screens.append(info)
                hands.press("escape"); time.sleep(0.4)
                screen.activate(hwnd); time.sleep(0.3)
                continue
            sub = record(path_names + [stop["name"]], after)
            sub["_kinds"] = here.get("_kinds", []) + [stop["kind"]]
            if level + 1 < depth:
                for inner in _stops(after, tiles=False):
                    ikey = (stop["name"], inner["kind"], inner["name"])
                    if halt() or count[0] >= limit:
                        return
                    if inner["kind"] != "tab" or ikey in visited or (inner["kind"], inner["name"]) in visited:
                        continue
                    visited.add(ikey)
                    say(f"{' > '.join(path_names + [stop['name'], inner['name']])}"[:90])
                    if click(inner, screen.read(hwnd, rich=True)):
                        record(path_names + [stop["name"], inner["name"]], _wait_settled(hwnd))

    walk([], 0)
    for s in screens:
        s.pop("_kinds", None)
    return write(title, screens, out_dir), len(screens)


def write(title, screens, out_dir, how="from the app's own controls"):
    """The write-up of a walk: map.json, map.md and, when Word documents can be made here, map.docx with every picture in it.
    Returns the path to map.md."""
    with open(os.path.join(out_dir, "map.json"), "w", encoding="utf-8") as f:
        json.dump({"app": title, "when": time.strftime("%Y-%m-%d %H:%M"), "screens": screens}, f, indent=2)
    lines = [f"# Map of {title}", "", f"Made {time.strftime('%Y-%m-%d %H:%M')} by Bubbl, {how}. {len(screens)} screens. Pictures are in this folder.", ""]
    first = screens[0] if screens else {}
    if first.get("tiles"):
        lines += ["## Tiles, in order", ""] + [f"{n}. {t}" for n, t in enumerate(first["tiles"], 1)] + [""]
    if first.get("tabs"):
        lines += ["## Tabs on the first screen, in order", ""] + [f"{n}. {t}" for n, t in enumerate(first["tabs"], 1)] + [""]
    lines += ["## Every screen", ""]
    for s in screens:
        lines += [f"### {' > '.join(s['path']) or 'Start'}" + (f" (opens: {s['window']})" if s.get("window") else ""), ""]
        if s["picture"]:
            lines += [f"![{' > '.join(s['path']) or 'Start'}]({s['picture']})", ""]
        if s["tabs"]:
            lines += ["Tabs, in order: " + ", ".join(s["tabs"]), ""]
        for n, cols in enumerate(s["columns"], 1):
            lines += [f"Columns{' (table ' + str(n) + ')' if len(s['columns']) > 1 else ''}, left to right:", ""] + [f"{k}. {c}" for k, c in enumerate(cols, 1)] + [""]
        if s["entries"]:
            lines += ["List or tree entries: " + ", ".join(s["entries"][:40]), ""]
        if s["buttons"]:
            lines += ["Buttons: " + ", ".join(s["buttons"][:40]), ""]
    path = os.path.join(out_dir, "map.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    try:
        write_docx(title, screens, out_dir, how)
    except Exception as e:
        print(f"   (no Word document: {e})")
    return path


def write_docx(title, screens, out_dir, how=""):
    """The same map as a Word document: one heading a screen, its picture, its tabs and its columns in order."""
    import docx
    from docx.shared import Inches
    doc = docx.Document(); doc.add_heading(f"Map of {title}", 0)
    doc.add_paragraph(f"Made {time.strftime('%Y-%m-%d %H:%M')} by Bubbl{', ' + how if how else ''}. {len(screens)} screens.")
    first = screens[0] if screens else {}
    if first.get("tiles"):
        doc.add_heading("Tiles and menus, in order", 1)
        for t in first["tiles"]: doc.add_paragraph(t, style="List Number")
    doc.add_heading("Every screen", 1)
    for s in screens:
        doc.add_heading(" > ".join(s["path"]) or "Start", 2)
        pic = os.path.join(out_dir, s.get("picture") or "")
        if s.get("picture") and os.path.exists(pic):
            doc.add_picture(pic, width=Inches(6.3))
        if s.get("tabs"):
            doc.add_paragraph("Tabs, in order: " + ", ".join(s["tabs"]))
        for n, cols in enumerate(s.get("columns") or [], 1):
            doc.add_paragraph("Columns" + (f" (table {n})" if len(s["columns"]) > 1 else "") + ", left to right:")
            table = doc.add_table(rows=1, cols=2); table.style = "Light Grid Accent 1"; table.rows[0].cells[0].text = "#"; table.rows[0].cells[1].text = "Column"
            for k, c in enumerate(cols, 1):
                row = table.add_row().cells; row[0].text = str(k); row[1].text = c
        if s.get("entries"):
            doc.add_paragraph("List or tree entries: " + ", ".join(s["entries"][:40]))
    path = os.path.join(out_dir, "map.docx"); doc.save(path)
    return path
