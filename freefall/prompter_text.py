"""The prompter's words: a script taken out of a Word document, PDF or text file, and where in it the person has got to.

Follower hears what the microphone picked up, a few words at a time, and moves only when those words are the script's. Off
script it stays where it is, and carries on when the script is picked up again: further down, or back up for another go at a
line. Nothing here is written down or sent anywhere. No windows and no AI.
"""
import difflib
import html
import os
import re
import subprocess
import sys
import zipfile

KINDS = (".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".pdf", ".pages")
MOST = 400_000                                     # characters: about forty hours of talking
_DIGITS = dict(zip("0 1 2 3 4 5 6 7 8 9 10 11 12".split(), "zero one two three four five six seven eight nine ten eleven twelve".split()))


def tidy(text):
    """Paragraphs with one empty line between them, at most."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\xa0", " ").replace("\x00", "")
    text = "\n".join(re.sub(r"[ \t\f\v]+", " ", l).strip() for l in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:MOST]


def _part(path, name):
    with zipfile.ZipFile(path) as z:
        if z.getinfo(name).file_size > 60_000_000: raise ValueError("too big")
        return z.read(name).decode("utf-8", "replace")


def _docx(path):
    """What the page shows: not words struck out with Track Changes, not field codes, not the second copy Word keeps of a text box."""
    x = _part(path, "word/document.xml"); x = re.sub(r"<mc:Fallback\b.*?</mc:Fallback>", "", x, flags=re.S)
    for gone in ("del", "moveFrom"): x = re.sub(rf"<w:{gone}(?: [^>]*)?(?<!/)>.*?</w:{gone}>", "", x, flags=re.S)
    x = re.sub(r"<w:(?:instrText|delText)\b[^>]*>.*?</w:(?:instrText|delText)>", "", x, flags=re.S)
    out = []
    for p in re.split(r"</w:p>", x):
        p = re.sub(r"<w:(?:br|cr)\b[^>]*/>", "\n", re.sub(r"<w:tab/>", " ", p)); words = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r">\s*\n\s*<", "><", p)))
        out.append(words)
    return "\n\n".join(w for w in out if w.strip())


def _odt(path):
    x = re.sub(r"<text:tracked-changes\b.*?</text:tracked-changes>", "", _part(path, "content.xml"), flags=re.S)
    x = re.sub(r"<text:(?:line-break|tab)/>", " ", re.sub(r"<text:s\b[^>]*/>", " ", x))
    return "\n\n".join(html.unescape(re.sub(r"<[^>]+>", "", p)) for p in re.split(r"</text:(?:p|h)>", x))


def _rtf(raw):
    text = raw.decode("latin-1"); out = []; stack = []; skip = False; drop = 0
    for m in re.finditer(r"\\([a-z]{1,32})(-?\d{1,10})?[ ]?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|[\r\n]+|(.)", text, re.I | re.S):
        word, arg, hexed, sign, brace, ch = m.groups()
        if brace == "{": stack.append(skip)
        elif brace == "}": skip = stack.pop() if stack else False
        elif sign == "*" or word in ("fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "generator", "themedata", "datastore", "listtable", "listoverridetable"): skip = True
        elif skip: continue
        elif word in ("par", "line"): out.append("\n\n" if word == "par" else "\n")
        elif word == "u" and arg: out.append(chr(int(arg) % 65536)); drop = 1
        elif word == "tab": out.append(" ")
        elif hexed or ch:
            if drop: drop = 0; continue
            out.append(bytes([int(hexed, 16)]).decode("cp1252", "replace") if hexed else ch)
        elif sign in ("\\", "{", "}"): out.append(sign)
        elif sign == "~": out.append(" ")
    return "".join(out)


def read(path):
    """(the words, '') or ('', why not), said the way a person would."""
    name = os.path.basename(path); ext = os.path.splitext(path)[1].lower(); text = ""
    try:
        if ext == ".docx": text = _docx(path)
        elif ext == ".odt": text = _odt(path)
        elif ext in (".doc", ".rtf") and sys.platform == "darwin":
            text = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", path], capture_output=True, timeout=15).stdout.decode("utf-8", "replace")
        elif ext == ".rtf":
            with open(path, "rb") as f: text = _rtf(f.read(20_000_000))
        elif ext == ".doc": return "", f"{name} is in the old Word format. Open it in Word, save it as a .docx, and I can read it."
        elif ext == ".pages": return "", "I can't read Pages files. In Pages choose File, Export To, Word, and I can read that."
        elif ext == ".pdf":
            import source
            text = re.sub(r"\[page \d+\]\n", "", source.read_file(path, MOST)); text = re.sub(r"(?<![.!?:\n])\n(?=\S)", " ", text)
            if not text.strip(): return "", f"I can't read any words in {name}. It may be a scan."
        elif ext in (".txt", ".md"):
            with open(path, "rb") as f: raw = f.read(MOST * 4)
            text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")
        else: return "", f"I can't take the words out of {name}. Word, PDF and text files work."
    except PermissionError: return "", f"{name} is locked by another app. Close it there, or copy the words and say: put my clipboard in the prompter."
    except KeyError: return "", f"{name} doesn't look like a real Word document."
    except zipfile.BadZipFile: return "", f"{name} won't open. It may have a password, or be damaged."
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"   (prompter: {type(e).__name__}: {e})"); return "", f"I couldn't read {name}."
    text = tidy(text)
    return (text, "") if text else ("", f"{name} has no words in it.")


# ------------------------------------------------------------------ words, and which of them are said out loud
def words(text):
    """[(from, to, the word as heard, said out loud?)]. Directions in square brackets, [hold up the printer], are shown but not read."""
    out = []; deep = 0
    for m in re.finditer(r"\S+", text):
        w = m.group(0); aside = deep > 0 or w.startswith("["); deep = max(0, deep + w.count("[") - w.count("]"))
        plain = re.sub(r"[^a-z0-9]", "", w.lower().replace("&", "and").replace("%", "percent")); out.append((m.start(), m.end(), _DIGITS.get(plain, plain), not aside and bool(plain)))
    return out


def same(a, b):
    if a == b: return True
    if len(a) < 4 or len(b) < 4: return False
    return a.startswith(b) or b.startswith(a) if min(len(a), len(b)) >= 5 else difflib.SequenceMatcher(None, a, b).ratio() >= 0.8 if a[0] == b[0] else False


class Follower:
    AHEAD, BEHIND, TAIL = 40, 90, 9

    def __init__(self, text):
        self.all = words(text); self.said = [i for i, w in enumerate(self.all) if w[3]]; self.w = [self.all[i][2] for i in self.said]
        self.at = 0                                    # how many of the spoken words are done
        self.where = {}
        for i, w in enumerate(self.w): self.where.setdefault(w, []).append(i)
        self.lost = 0

    def word(self):
        """The next word to say, counted over everything shown."""
        return self.said[self.at] if self.at < len(self.said) else len(self.all)

    def go(self, word):
        """Put it at a word (the person scrolled there)."""
        self.at = next((n for n, i in enumerate(self.said) if i >= word), len(self.said)); self.lost = 0

    def _fit(self, heard, end):
        """How well the last words heard run up to the script's word `end`: (words that fit, slips)."""
        i, j, fit, slips = end, len(heard) - 1, 0, 0
        while i >= 0 and j >= 0 and slips <= 2:
            if same(self.w[i], heard[j]): fit += 1; i -= 1; j -= 1
            elif i > 0 and same(self.w[i - 1], heard[j]): i -= 1; slips += 1                     # a word left out
            elif j > 0 and same(self.w[i], heard[j - 1]): j -= 1; slips += 1                     # a word put in
            else: i -= 1; j -= 1; slips += 1                                                     # one heard wrong
        return fit, slips

    def hear(self, text, final=False):
        """Some words heard, the whole breath so far. True when the place moved."""
        heard = [_DIGITS.get(t, t) for t in (re.sub(r"[^a-z0-9]", "", w.lower().replace("&", "and").replace("%", "percent")) for w in (text or "").split()) if t][-self.TAIL:]
        if not heard or not self.w: return False
        best = (0.0, None); have = len(heard)
        for drop in (0, 1):                             # the last word may still be half heard
            h = heard[:have - drop]
            if not h: break
            near = range(max(0, self.at - self.BEHIND), min(len(self.w), self.at + self.AHEAD))
            for e in near:
                if not same(self.w[e], h[-1]): continue
                fit, slips = self._fit(h, e); step = e + 1 - self.at
                if 0 <= step <= 12: need = 2 if fit == len(h) or step <= 4 else 3
                elif step > 12: need = 4 if step <= 25 else 5
                else: need = 4 if step > -40 else 5     # back up the page: only for a line plainly being said again
                if step < 0 and fit < min(len(h), 5): continue
                if fit < need and not (fit == 1 and len(h) == 1 and step == 1 and len(h[0]) > 3): continue
                score = fit - 0.7 * slips - 0.25 * drop - (0.03 * step if step >= 0 else 0.4 + 0.02 * -step)
                if score > best[0]: best = (score, e + 1)
        if best[1] is None and have >= 6:               # nowhere near: did they skip to another part of the script?
            hits = []
            for w in self.where.get(heard[-1], ())[:4000]:
                fit, slips = self._fit(heard, w)
                if fit >= 6 and slips <= 1: hits.append((fit - slips, w + 1))
            hits.sort(reverse=True)
            if hits and (len(hits) == 1 or hits[0][0] > hits[1][0]): best = (1.0, hits[0][1])
        if best[1] is None: self.lost += 1; return False
        self.lost = 0; moved, self.at = best[1] != self.at, best[1]
        return moved
