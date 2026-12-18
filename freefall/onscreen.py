"""Words on the screen: what a window says, a region of it ("the second paragraph"), and text near the pointer."""
import re
import screen
import freefall as ff


_SEEN_WORDS = {}     # hwnd -> (when, actions so far, OCR lines with words): what is on the window, as it looks


def words_on_screen(hwnd, asked):
    """Where the words asked for are on screen, as tight as the words themselves: a run of words in one line, or carried over onto the
    next line. (rect, score) or (None, 0)."""
    norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    want = [norm(w) for w in asked.split() if norm(w) and norm(w) not in ("the", "a", "an")]
    if not want:
        return None, 0.0
    if len(want) > 1:                                        # "open source" is often one word on the page: "open-source"
        joined = words_on_screen(hwnd, "".join(want))
        if joined[1] >= 0.99:
            return joined
    flat = []                                                # every word on the window, in reading order, with its line number
    for n, line in enumerate(ff.window_words(hwnd)):
        for text, rect in line.get("words", []):
            if norm(text):
                flat.append((norm(text), rect, n))
    best = (0.0, None)
    def like(a, b):
        return 1.0 if a == b else 0.75 if len(a) > 3 and len(b) > 3 and (a.startswith(b) or b.startswith(a)) else 0.6 if len(a) > 4 and screen._bones(a) == screen._bones(b) else 0.0
    for i in range(len(flat)):
        if like(flat[i][0], want[0]) == 0 and (len(want) < 2 or like(flat[i][0], want[1]) == 0):
            continue
        got, j, used = 0.0, i, []
        for w in want:                                       # the asked words in order, allowing one skipped word between them
            for k in (j, j + 1):
                if k < len(flat) and like(flat[k][0], w) > 0:
                    got += like(flat[k][0], w); used.append(k); j = k + 1; break
        if used and flat[used[-1]][2] - flat[used[0]][2] <= 1:
            score = got / len(want)
            if score > best[0]:
                rs = [flat[k][1] for k in used]
                best = (score, (min(r[0] for r in rs) - 6, min(r[1] for r in rs) - 4, max(r[2] for r in rs) + 6, max(r[3] for r in rs) + 4))
    return (best[1], best[0]) if best[0] >= 0.6 else (None, 0.0)


_ORDINAL = {"first": 0, "1st": 0, "top": 0, "opening": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4,
            "last": -1, "bottom": -1, "final": -1}


_COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "couple of": 2, "few": 3}


REGION_ASK = re.compile(r"^(?:the |that |this )?(?:(?P<ord>first|1st|top|opening|second|2nd|third|3rd|fourth|4th|fifth|5th|last|bottom|final) )?(?:(?P<n>\d+|two|three|four|five|six|couple of|few) )?"
                        r"(?P<kind>lines?|paragraphs?|para|headings?|headers?|titles?|images?|pictures?|photos?|logos?|icons?|graphics?|banners?)"
                        r"(?: (?:of|in|on|under|below|from|inside) (?:the |this |that |my )?(?P<anchor>.+?))?$", re.I)


def region_on_screen(hwnd, asked):
    """A part of the window described by where it is or what it is, not by its words: "the first paragraph of the README", "the last line",
    "the first three lines", "the logo", "the second image". (rect, what) or (None, "")."""
    m = REGION_ASK.match(asked.strip(" .?!"))
    if not m:
        return None, ""
    kind = m.group("kind").lower().rstrip("s"); kind = {"para": "paragraph", "header": "heading", "title": "heading", "picture": "image", "photo": "image", "graphic": "image", "banner": "image", "icon": "logo"}.get(kind, kind)
    pick = _ORDINAL.get((m.group("ord") or "first").lower(), 0); n = m.group("n"); count = int(n) if n and n.isdigit() else _COUNT.get((n or "").lower(), 1)
    win = screen._window_rect(hwnd)
    area = list(win)
    anchor = (m.group("anchor") or "").strip()
    if anchor and not re.match(r"^(?:page|screen|window|document|site|web ?page|article|post|text|it|this)$", anchor, re.I):
        spot, score = words_on_screen(hwnd, anchor)
        if spot is None:
            return None, ""
        area = [max(win[0], spot[0] - 60), spot[1], win[2], win[3]]          # the part of the page that starts at that name
    if kind in ("image", "logo"):
        try:
            imgs = [e for e in screen.read(hwnd) if e.get("role") in ("image", "graphic", "picture") and e["rect"][2] - e["rect"][0] >= 16 and e["rect"][3] - e["rect"][1] >= 16
                    and e["rect"][1] >= area[1] - 4 and e["rect"][0] >= area[0] - 4 and e["rect"][3] <= area[3] + 4]
        except Exception:
            imgs = []
        if kind == "logo":
            named = [e for e in imgs if re.search(r"logo|brand|home", e.get("name") or "", re.I)]
            imgs = named or [e for e in imgs if e["rect"][1] < area[1] + (area[3] - area[1]) * 0.3]
        imgs.sort(key=lambda e: (e["rect"][1] // 20, e["rect"][0]))
        if not imgs:
            return None, ""
        e = imgs[pick] if -len(imgs) <= pick < len(imgs) else imgs[-1]
        return tuple(e["rect"]), kind
    lines = [l for l in ff.window_words(hwnd) if l.get("text", "").strip() and l["rect"][1] >= area[1] - 2 and l["rect"][0] >= area[0] - 4 and l["rect"][3] <= area[3] + 2]
    if anchor:
        lines = [l for l in lines if l["rect"][1] > area[1] + 4]                 # below the name itself
        lines = [l for l in lines if l["rect"][0] < area[0] + (win[2] - win[0]) * 0.55]   # in its column, not the sidebar
    lines.sort(key=lambda l: (l["rect"][1], l["rect"][0]))
    if not lines:
        return None, ""
    heights = sorted(l["rect"][3] - l["rect"][1] for l in lines); usual = heights[len(heights) // 2] or 12
    def union(ls):
        return (min(l["rect"][0] for l in ls) - 8, min(l["rect"][1] for l in ls) - 6, max(l["rect"][2] for l in ls) + 8, max(l["rect"][3] for l in ls) + 6)
    if kind == "line":
        body = [l for l in lines if len(l["text"]) > 2]
        if pick == -1:
            return union(body[-count:]), "line"
        return union(body[pick:pick + count]), "line"
    if kind == "heading":
        heads = [l for l in lines if (l["rect"][3] - l["rect"][1]) >= usual * 1.25 and len(l["text"]) < 90]
        if not heads:
            return None, ""
        return union([heads[pick if -len(heads) <= pick < len(heads) else -1]]), "heading"
    blocks, cur = [], []                                     # paragraphs: lines that sit close under each other, at about the same left edge
    for l in lines:
        if cur:
            last = cur[-1]; gap = l["rect"][1] - last["rect"][3]
            same_col = abs(l["rect"][0] - cur[0]["rect"][0]) < usual * 2.5 or (l["rect"][0] < last["rect"][2] and l["rect"][2] > last["rect"][0])
            if gap <= usual * 0.75 and same_col and (l["rect"][3] - l["rect"][1]) < usual * 1.25:
                cur.append(l); continue
            blocks.append(cur); cur = []
        cur.append(l)
    if cur:
        blocks.append(cur)
    paras = [b for b in blocks if sum(len(x["text"]) for x in b) >= 60 and max(x["rect"][3] - x["rect"][1] for x in b) < usual * 1.3]
    if not paras:
        return None, ""
    chosen = paras[pick:pick + count] if pick >= 0 else paras[pick - count + 1:len(paras) + pick + 1]
    return union([x for b in (chosen or [paras[-1]]) for x in b]), "paragraph"


def text_on_screen(hwnd, asked):
    """The place on this window whose words best fit what was asked for: read from the app itself, and failing that, by looking at it."""
    want = [w for w in re.findall(r"[a-z0-9]+", asked.lower()) if w not in ("the", "a", "an", "of", "that", "says", "text", "section", "part")]
    if not want:
        return None
    rect, score = words_on_screen(hwnd, " ".join(want))      # what is on screen, word by word: the tightest fit, and only what can be seen
    if rect and score >= 0.9:
        return rect
    def best(items):
        top = (0.0, None)
        for name, rect in items:
            have = re.findall(r"[a-z0-9]+", (name or "").lower())
            if not have or rect[2] - rect[0] < 6 or rect[3] - rect[1] < 6:
                continue
            hit = sum(1.0 if w in have else 0.6 if any(h.startswith(w) or w.startswith(h) for h in have if len(h) > 3 and len(w) > 3) else 0.0 for w in want) / len(want)
            score = hit - 0.004 * max(0, len(have) - len(want))          # of two that fit, the one that says little else
            if score > top[0]:
                top = (score, rect)
        return top
    try:
        found = best([(e.get("name") or e.get("value"), e["rect"]) for e in screen.read(hwnd) if e.get("role") not in ("window", "pane", "document", "group")])
    except Exception:
        found = (0.0, None)
    if found[0] < 0.75:
        try:
            import vision
            seen = best([(p["text"], p["rect"]) for p in vision.phrases(hwnd)])
            if seen[0] > found[0]:
                found = seen
        except Exception:
            pass
    return found[1] if found[0] >= 0.6 else None
