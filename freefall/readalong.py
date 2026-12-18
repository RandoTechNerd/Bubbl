"""Read-along: a sentence Bubbl asked for ("say: Hey Bubbl, open my email and read the latest message") fills in, word by
word, as it is heard. Each requested word is "said" (heard, lit up), "missed" (passed over or heard as something else,
amber) or "todo" (not reached yet, dim). Under it, what the recogniser actually wrote, live and even when it is wrong,
each word "ok" (it matches) or "off" (it does not). The partial guesses change as the person talks; the final one replaces
them. No Qt here: the lens only paints what this works out (HomeBubble.show_read).
"""
import difflib
import re


def _norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower().replace("&", "and"))


def _close(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) <= 2 or len(b) <= 2:
        return False
    if a + "s" == b or b + "s" == a:                    # plurals
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.86       # "bubble" for "bubbl" yes; "gmail" for "email", "last" for "latest" no


def align(target, heard, final=False):
    """{"words": [[word, said|missed|todo]], "heard": [[word, ok|off]], "score": share of the sentence said, "done": bool}."""
    tw = [w for w in re.findall(r"\S+", target or "")]
    tn = [_norm(w) for w in tw]
    hw = [w for w in re.findall(r"\S+", heard or "")]
    hn = [_norm(w) for w in hw]
    # "e mail" for "email", "note pad" for "notepad": two heard words that make one asked-for word count as that word
    groups = []
    i = 0
    while i < len(hn):
        if i + 1 < len(hn) and hn[i] and hn[i + 1] and (hn[i] + hn[i + 1]) in tn and hn[i] not in tn:
            groups.append((hn[i] + hn[i + 1], [i, i + 1])); i += 2
        else:
            groups.append((hn[i], [i])); i += 1
    # each heard word becomes the asked-for word it sounds like, so small mishearings still line up
    mapped = []
    for g, _ in groups:
        hit = next((t for t in tn if t and _close(g, t)), None)
        mapped.append(hit if hit is not None else "\x00" + g)
    said, ok = set(), set()
    sm = difflib.SequenceMatcher(None, tn, mapped, autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            if tn[a + k]:
                said.add(a + k)
                ok.update(groups[b + k][1])
    reached = (max(said) + 1) if said else 0
    words = []
    for i, w in enumerate(tw):
        if not tn[i]:                                         # punctuation on its own takes the state of the word before it
            words.append([w, words[-1][1] if words else "todo"])
        elif i in said:
            words.append([w, "said"])
        elif i < reached or final:
            words.append([w, "missed"])
        else:
            words.append([w, "todo"])
    real = [i for i, t in enumerate(tn) if t]
    score = len([i for i in real if i in said]) / max(1, len(real))
    return {"words": words, "heard": [[w, "ok" if i in ok or not hn[i] else "off"] for i, w in enumerate(hw)],
            "score": round(score, 2), "done": bool(real) and all(i in said for i in real)}


def verdict(r):
    """A few words for the end of a read-along."""
    if r["done"]:
        return "Got every word."
    if r["score"] >= 0.75:
        return "Close enough. The amber words are the ones I heard differently."
    if r["score"] > 0:
        return "I got some of it. The amber words are where I heard something else."
    return "I didn't catch that one."
