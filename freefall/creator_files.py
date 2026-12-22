"""Video notes, written up for the editor: what each app can really read, made from one journal (videonotes.py).

  Notes.md                       to read: highlights, cuts, retakes, repeats, chapters, notes, and what to do with the files
  notes.csv                      the same list for a spreadsheet, or any app that takes one
  notes.json                     everything, for programs: times, stretches, the first cut, when someone was talking
  Chapters.txt                   ready to paste into a YouTube description
  Markers for Resolve.edl        DaVinci Resolve: Import, Timeline Markers from EDL
  Premiere and Resolve.xml       Final Cut 7 XML: the whole video with markers, a first cut and the highlights, as timelines
  Final Cut Pro.fcpxml           the same three as projects
  Notes as captions.srt          for editors that take no markers (CapCut...): the notes as captions on their own track
  VidHelm.json, VidHelm first cut.json    VidHelm projects, with the tags as its tag points

The video itself is only ever read. The first cut is by rule: cuts and retakes out, everything else in. Lines said twice are
marked and left in, because only the person can say which one was better. No AI here.
"""
import appdir
import csv
import io
import json
import os
import re
import struct
import time
import urllib.parse
from xml.sax.saxutils import escape, quoteattr

import videonotes as V

VIDEO = (".mp4", ".mov", ".mkv", ".m4v", ".webm", ".flv", ".avi", ".ts", ".mts")
COLOUR = {"keep": ("Green", "#4ade80"), "cut": ("Red", "#f87171"), "retake": ("Yellow", "#facc15"), "again": ("Purple", "#c084fc"), "chapter": ("Blue", "#60a5fa"), "note": ("Cyan", "#22d3ee"), "did": ("Cream", "#fb923c")}
PLURAL = {"keep": "highlight", "cut": "cut", "retake": "retake", "again": "line said twice", "chapter": "chapter", "note": "note", "did": "request to Bubbl"}


# ------------------------------------------------------------------ what a video file says about itself
def _boxes(f, a, b):
    while a + 8 <= b:
        f.seek(a); head = f.read(16)
        if len(head) < 8: return
        n, kind = struct.unpack(">I4s", head[:8]); skip = 8
        if n == 1 and len(head) == 16: n, skip = struct.unpack(">Q", head[8:])[0], 16
        elif n == 0: n = b - a
        if n < skip: return
        yield kind.decode("latin-1"), a + skip, min(b, a + n); a += n


def _full(f, a, size):
    """version and body of a box that starts with version and flags."""
    f.seek(a); d = f.read(size); return d[0], d[4:]


def _mp4(f, size):
    out = {"dur": None, "w": 0, "h": 0, "fps": 0.0, "audio": False, "whole": False}
    for kind, a, b in _boxes(f, 0, size):
        if kind != "moov": continue
        out["whole"] = True
        for k, x, y in _boxes(f, a, b):
            if k == "mvhd":
                v, d = _full(f, x, 40); scale, dur = struct.unpack(">IQ", d[16:28]) if v == 1 else struct.unpack(">II", d[8:16])
                if scale and dur: out["dur"] = dur / scale
            elif k == "trak":
                t = {"n": 0, "wh": (0, 0), "kind": "", "len": 0.0}
                for k2, x2, y2 in _boxes(f, x, y):
                    if k2 == "tkhd":
                        v, d = _full(f, x2, 100); off = 88 if v == 1 else 76
                        m = struct.unpack(">9i", d[off - 36:off]); w, h = (n / 65536 for n in struct.unpack(">II", d[off:off + 8])); t["wh"] = (int(h), int(w)) if m[0] == 0 and m[1] else (int(w), int(h))      # a phone held upright
                    elif k2 == "mdia":
                        for k3, x3, y3 in _boxes(f, x2, y2):
                            if k3 == "hdlr": _, d = _full(f, x3, 16); t["kind"] = d[4:8].decode("latin-1")
                            elif k3 == "mdhd":
                                v, d = _full(f, x3, 40); scale, dur = struct.unpack(">IQ", d[16:28]) if v == 1 else struct.unpack(">II", d[8:16]); t["len"] = dur / scale if scale else 0.0
                            elif k3 == "minf":
                                for k4, x4, y4 in _boxes(f, x3, y3):
                                    if k4 == "stbl":
                                        for k5, x5, y5 in _boxes(f, x4, y4):
                                            if k5 == "stsz": _, d = _full(f, x5, 12); t["n"] = struct.unpack(">I", d[4:8])[0]
                if t["kind"] == "soun": out["audio"] = True
                elif t["kind"] == "vide" and not out["w"]:
                    out["w"], out["h"] = t["wh"]
                    if t["n"] and t["len"]: out["fps"] = t["n"] / t["len"]
    return out


def _vint(f, keep=False):
    c = f.read(1)
    if not c: return None, 0
    n = c[0]; size = 1
    while size <= 8 and not n & (0x80 >> (size - 1)): size += 1
    if size > 8: return None, 0
    v = n if keep else n & (0xFF >> size); ones = v == (0xFF >> size) and not keep
    for x in f.read(size - 1): v = v << 8 | x; ones = ones and x == 0xFF
    return (-1 if ones else v), size


def _ebml(f, a, b):
    while a < b:
        f.seek(a); kind, n1 = _vint(f, True); size, n2 = _vint(f)
        if kind is None or size is None: return
        a += n1 + n2; end = b if size == -1 else min(b, a + size)
        yield kind, a, end; a = end


def _num(f, a, b, real=False):
    f.seek(a); d = f.read(b - a)
    if real: return struct.unpack(">d" if len(d) == 8 else ">f", d)[0] if len(d) in (4, 8) else 0.0
    return int.from_bytes(d, "big")


def _mkv(f, size):
    out = {"dur": None, "w": 0, "h": 0, "fps": 0.0, "audio": False, "whole": False}
    for kind, a, b in _ebml(f, 0, size):
        if kind != 0x18538067: continue
        for k, x, y in _ebml(f, a, b):
            if k == 0x1549A966:
                scale, dur = 1_000_000, 0.0
                for k2, x2, y2 in _ebml(f, x, y):
                    if k2 == 0x2AD7B1: scale = _num(f, x2, y2)
                    elif k2 == 0x4489: dur = _num(f, x2, y2, True)
                if dur: out["dur"], out["whole"] = dur * scale / 1e9, True
            elif k == 0x1654AE6B:
                for k2, x2, y2 in _ebml(f, x, y):
                    if k2 != 0xAE: continue
                    t = {k3: (x3, y3) for k3, x3, y3 in _ebml(f, x2, y2)}; what = _num(f, *t[0x83]) if 0x83 in t else 0
                    if what == 2: out["audio"] = True
                    elif what == 1 and not out["w"]:
                        if 0x23E383 in t: out["fps"] = 1e9 / max(1, _num(f, *t[0x23E383]))
                        if 0xE0 in t:
                            v = {k3: _num(f, x3, y3) for k3, x3, y3 in _ebml(f, *t[0xE0]) if k3 in (0xB0, 0xBA)}; out["w"], out["h"] = v.get(0xB0, 0), v.get(0xBA, 0)
            elif k == 0x1F43B675: return out                  # the pictures start here: what is wanted comes before
    return out


def probe(path):
    """{"dur" (None when it can't be told), "w", "h", "fps", "audio", "whole", "size", "made", "changed"} or None for no file."""
    try:
        st = os.stat(path); made = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else None); out = {}
        with open(path, "rb") as f:
            ext = os.path.splitext(path)[1].lower()
            try: out = _mp4(f, st.st_size) if ext in (".mp4", ".mov", ".m4v") else _mkv(f, st.st_size) if ext in (".mkv", ".webm") else {}
            except (struct.error, IndexError, ValueError, KeyError, OverflowError): out = {}
    except OSError:
        return None
    out = dict({"dur": None, "w": 0, "h": 0, "fps": 0.0, "audio": True, "whole": False}, **out)
    return dict(out, size=st.st_size, made=made, changed=st.st_mtime)


def began(p):
    """When a recording started, from its file. The last write less its length is right for anything recorded straight through; the
    day the file was made is right unless it is a copy. The second answer: was it paused (or trimmed), so times may slip."""
    by_end = p["changed"] - p["dur"] if p["dur"] else None; made = p["made"]
    if by_end is None: return (made or p["changed"]), False
    if made is None or made > p["changed"] - 1 or made < by_end - 6 * 3600: return by_end, False
    if by_end - made > 3.0: return made, True
    return (made if abs(by_end - made) < 1.5 else by_end), False


def newest(roots, a, b, deep=2, skip=()):
    """The video recorded while these notes were taken (a to b on the clock): (path, probe) of the best fit, or (None, None)."""
    best = (0.0, None, None); seen = set(skip)
    def look(d, n):
        nonlocal best
        try: got = list(os.scandir(d))
        except OSError: return
        for e in got:
            try:
                if e.is_dir(follow_symlinks=False):
                    if n and not e.name.startswith(".") and not e.name.lower().endswith((".app", ".fcpbundle", ".photoslibrary")): look(e.path, n - 1)
                    continue
                if not e.name.lower().endswith(VIDEO) or e.path in seen or e.stat().st_mtime < a + 2: continue
            except OSError: continue
            seen.add(e.path); p = probe(e.path)
            if not p: continue
            t0, _ = began(p); t1 = p["changed"]; both = min(b, t1) - max(a, t0)
            if both > 2 and both >= 0.4 * min(b - a, max(1.0, t1 - t0)):
                score = both / max(b - a, t1 - t0)
                if score > best[0] + 0.02 or (abs(score - best[0]) <= 0.02 and best[1] and e.name.lower().endswith((".mp4", ".mov"))): best = (score, e.path, p)
    for r in roots:
        if r and os.path.isdir(r): look(r, deep)
    return best[1], best[2]


# ------------------------------------------------------------------ the shape of the edit
def join(spans):
    out = []
    for a, b in sorted((a, b) for a, b in spans if b > a):
        if out and a <= out[-1][1] + 0.05: out[-1][1] = max(b, out[-1][1])
        else: out.append([a, b])
    return out


def first_cut(items, dur, least=0.4):
    """What stays when cuts and retakes go, and words said to the editor ("note: zoom in here"): [[from, to]]. A bit too short to see goes too."""
    out = []; at = 0.0
    for a, b in join([(i["from"], i["to"]) for i in items if i["kind"] in ("cut", "retake")] + [tuple(i["said"]) for i in items if i.get("said")]):
        if min(a, dur) - at >= least: out.append([round(at, 3), round(min(a, dur), 3)])
        at = max(at, b)
    if dur - at >= least: out.append([round(at, 3), round(dur, 3)])
    return out


def moved(t, keep):
    """Where a moment of the whole video is in the first cut, or None when it was cut."""
    at = 0.0
    for a, b in keep:
        if a - 0.001 <= t <= b: return at + t - a
        at += b - a
    return None


def chapters(items, dur, keep=None):
    """[(seconds, name)] the way YouTube wants them: from 0:00, in order, each ten seconds or more. The later of two that are
    closer than that stands: it was said to put the first one right."""
    got = []; n = 0
    for i in items:
        if i["kind"] != "chapter": continue
        n += 1; t = i["at"] if keep is None else moved(i["at"], keep)
        if t is None: t = next((moved(a, keep) for a, b in keep if a >= i["at"]), None)      # its first words were cut: where the video carries on
        if t is None: continue
        name = i.get("text") or f"Chapter {n}"
        while got and t - got[-1][0] < 10: t = got.pop()[0]
        got.append((t, name))
    if got and got[0][0] >= 10: got.insert(0, (0.0, "Intro"))
    elif got: got[0] = (0.0, got[0][1])
    if len(got) > 1 and dur - got[-1][0] < 10: got.pop()
    return got


def chapter_text(ch):
    long_ = ch and ch[-1][0] >= 3600
    def stamp(t):
        t = int(t); h, m, s = t // 3600, t % 3600 // 60, t % 60; return f"{h}:{m:02d}:{s:02d}" if long_ else f"{m:02d}:{s:02d}"
    return "\n".join(f"{stamp(t)} {name}" for t, name in ch)


def label(i):
    word = V.NAMES[i["kind"]]; return f"{word}: {i['text']}" if i.get("text") else word


# ------------------------------------------------------------------ frames
def rate(fps):
    """(frames a second as whole frames, NTSC?, frame length as a fraction) nearest to what the file says."""
    fps = fps if 5 <= (fps or 0) <= 480 else 30.0
    for base in (24, 30, 48, 60, 120):
        if abs(fps - base / 1.001) < abs(fps - base) and abs(fps - base / 1.001) < 0.02 * base: return base, True, (1001, base * 1000)
    n = max(1, int(round(fps))); return n, False, (1, n)


class Clip:
    """A video and its notes, with everything the writers below need."""

    def __init__(self, path, items, talk, info, dur, title):
        self.path, self.items, self.talk, self.info, self.title = path, items, talk, info or {}, title
        self.dur = max(float((info or {}).get("dur") or 0) or dur, 0.1); self.base, self.ntsc, self.frame = rate(self.info.get("fps")); self.fps = self.frame[1] / self.frame[0]
        self.w, self.h = self.info.get("w") or 1920, self.info.get("h") or 1080; self.keep = first_cut(items, self.dur) or [[0.0, self.dur]]
        self.best = [[max(0.0, a), min(self.dur, b)] for a, b in join([(i["from"], i["to"]) for i in items if i["kind"] == "keep"]) if a < self.dur]

    def f(self, sec): return max(0, int(round(sec * self.fps)))

    def timelines(self):
        out = [("Whole video with notes", [[0.0, self.dur]])]
        if self.keep != [[0.0, self.dur]]: out.append(("First cut", self.keep))
        if self.best: out.append(("Highlights", self.best))
        return out


def edl(c):
    """Timeline markers for Resolve. Its timelines start at 01:00:00:00."""
    def tc(sec):
        n = c.f(sec) + 3600 * c.base; s, f = divmod(n, c.base); return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}:{f:02d}"
    out = ["TITLE: " + re.sub(r"[^\x20-\x7e]", "", c.title)[:60], "FCM: NON-DROP FRAME", ""]
    for n, i in enumerate(sorted(c.items, key=lambda i: i["from"]), 1):
        a, b = i["from"], max(i["to"], i["from"] + 1 / c.fps); one = f"{tc(a)} {tc(a + 1 / c.fps)}"
        out += [f"{n % 1000:03d}  001      V     C        {one} {one}  ", f" |C:ResolveColor{COLOUR[i['kind']][0]} |M:{re.sub(r'[|\r\n]+', ' ', label(i))} |D:{max(1, c.f(b) - c.f(a))}", ""]
    return "\r\n".join(out) + "\r\n"


def _url(path):
    p = path.replace("\\", "/"); return "file://localhost/" + urllib.parse.quote(p.lstrip("/"), safe="/:")


def xmeml(c):
    r = f"<rate><timebase>{c.base}</timebase><ntsc>{'TRUE' if c.ntsc else 'FALSE'}</ntsc></rate>"; total = c.f(c.dur); name = escape(os.path.basename(c.path)); sound = c.info.get("audio", True); told = [False]
    def file_():
        if told[0]: return '<file id="file-1"/>'
        told[0] = True
        return (f'<file id="file-1"><name>{name}</name><pathurl>{escape(_url(c.path))}</pathurl>{r}<duration>{total}</duration><media><video><samplecharacteristics>{r}<width>{c.w}</width><height>{c.h}</height></samplecharacteristics></video>'
                + ("<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics><channelcount>2</channelcount></audio>" if sound else "") + "</media></file>")
    seqs = []
    for s, (title, keep) in enumerate(c.timelines(), 1):
        at = 0; v, a1, marks = [], [], []
        for n, (a, b) in enumerate(keep, 1):
            fa, fb = c.f(a), min(total, c.f(b)); ln = fb - fa
            if ln <= 0: continue
            link = "".join(f"<link><linkclipref>s{s}{k}{n}</linkclipref><mediatype>{t}</mediatype><trackindex>1</trackindex><clipindex>{len(v) + 1}</clipindex></link>" for k, t in (("v", "video"), ("a", "audio"))) if sound else ""
            piece = lambda k: (f'<clipitem id="s{s}{k}{n}"><name>{name}</name><duration>{total}</duration>{r}<start>{at}</start><end>{at + ln}</end><in>{fa}</in><out>{fb}</out>{file_()}'
                               + ("<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>" if k == "a" else "") + link + "</clipitem>")
            v.append(piece("v"))
            if sound: a1.append(piece("a"))
            for i in c.items:
                if i["kind"] in ("cut", "retake") and title != "Whole video with notes": continue
                x = i["from"] if title == "Whole video with notes" else i["at"]
                if fa <= c.f(x) < fb or (n == len(keep) and c.f(x) == fb):
                    m = min(at + c.f(x) - fa, at + ln - 1); e = min(at + ln, m + c.f(i["to"]) - c.f(i["from"])) if title == "Whole video with notes" else -1
                    marks.append(f"<marker><name>{escape(label(i)[:120])}</name><comment>{escape(i.get('text') or V.NAMES[i['kind']])}</comment><in>{m}</in><out>{e if e > m else -1}</out></marker>")
            at += ln
        seqs.append(f'<sequence id="seq-{s}"><name>{escape(c.title)}: {title}</name><duration>{at}</duration>{r}<timecode>{r}<string>01:00:00:00</string><frame>{3600 * c.base}</frame><displayformat>NDF</displayformat></timecode>'
                    f'<media><video><format><samplecharacteristics>{r}<width>{c.w}</width><height>{c.h}</height><pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format><track>{"".join(v)}</track></video>'
                    + (f"<audio><numOutputChannels>2</numOutputChannels><track>{''.join(a1)}</track></audio>" if sound else "") + f"</media>{''.join(marks)}</sequence>")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="5"><project><name>{escape(c.title)}</name><children>{"".join(seqs)}</children></project></xmeml>\n'


def fcpxml(c):
    num, den = c.frame; t = lambda frames: f"{frames * num}/{den}s" if frames else "0s"; total = c.f(c.dur); name = quoteattr(os.path.basename(c.path)); sound = c.info.get("audio", True)
    src = quoteattr("file:///" + urllib.parse.quote(c.path.replace("\\", "/").lstrip("/"), safe="/:")); projects = []
    for title, keep in c.timelines():
        at = 0; clips = []; whole = title == "Whole video with notes"
        for a, b in keep:
            fa, fb = c.f(a), min(total, c.f(b)); ln = fb - fa
            if ln <= 0: continue
            marks = []
            for i in c.items:
                if i["kind"] in ("cut", "retake") and not whole: continue
                x = min(c.f(i["from"] if whole else i["at"]), total - 1)
                if not fa <= x < fb: continue
                long_ = max(1, min(fb, c.f(i["to"])) - x) if whole else 1; head = f'start="{t(x)}" duration="{t(long_)}" value={quoteattr(label(i)[:120])}'
                marks.append(f"<chapter-marker start=\"{t(x)}\" duration=\"{t(1)}\" value={quoteattr((i.get('text') or 'Chapter')[:120])} posterOffset=\"0s\"/>" if i["kind"] == "chapter"
                             else f'<marker {head} completed="0"/>' if i["kind"] in ("cut", "retake", "note", "again") else f"<marker {head}/>")
            clips.append(f'<asset-clip ref="r2" name={name} offset="{t(at)}" start="{t(fa)}" duration="{t(ln)}" format="r1" tcFormat="NDF">{"".join(marks)}</asset-clip>'); at += ln
        projects.append(f'<project name={quoteattr(c.title + ": " + title)}><sequence format="r1" duration="{t(at)}" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>{"".join(clips)}</spine></sequence></project>')
    extra = ' hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"' if sound else ""
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.8"><resources><format id="r1" frameDuration="{num}/{den}s" width="{c.w}" height="{c.h}"/>'
            f'<asset id="r2" name={name} src={src} start="0s" duration="{t(total)}" hasVideo="1" format="r1"{extra}/></resources><library><event name={quoteattr("Bubbl: " + c.title)}>{"".join(projects)}</event></library></fcpxml>\n')


def srt(c):
    def tc(s): ms = int(round(s * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    items = sorted(c.items, key=lambda i: i["from"]); out = []
    for n, i in enumerate(items):
        a = i["from"]; b = max(min(max(i["to"], a + 3), a + 8), a + 1)
        if n + 1 < len(items): b = max(a + 0.5, min(b, items[n + 1]["from"]))
        out.append(f"{n + 1}\n{tc(a)} --> {tc(b)}\n{label(i).upper() if not i.get('text') else V.NAMES[i['kind']].upper() + ': ' + i['text']}\n")
    return "\n".join(out)


def vidhelm(c, cut=False):
    """A VidHelm project (its docs/PROJECT_FORMAT.md, version 2): the video on the timeline and the notes as tag points."""
    keep = c.keep if cut else [[0.0, c.dur]]; at = 0.0; clips = []; marks = []; soft = {"aFadeIn": 0.012, "aFadeOut": 0.012} if len(keep) > 1 else {}
    for n, (a, b) in enumerate(keep, 1):
        clips.append(dict({"id": f"bubbl-c{n}", "mediaId": "bubbl-m1", "type": "video", "trackId": "v1", "start": round(at, 3), "duration": round(b - a, 3), "sourceStart": round(a, 3), "volume": 1, "fadeIn": 0, "fadeOut": 0}, **soft)); at += b - a
    for i in c.items:
        t = moved(i["at"], keep)
        if t is not None and not (cut and i["kind"] in ("cut", "retake")): marks.append({"id": "bubbl-" + str(i.get("id")), "t": round(i["from"] if i["kind"] in ("cut", "retake", "again") and not cut else t, 3), "label": tag_label(i), "color": COLOUR[i["kind"]][1]})
    return {"version": 2, "orientation": "landscape" if c.w > c.h else "portrait" if c.h > c.w else "square", "resolution": next((n for h, n in ((2100, "4K"), (1400, "1440p"), (1000, "1080p")) if min(c.w, c.h) >= h), "720p"),
            "fps": min((24, 30, 60), key=lambda x: abs(x - c.fps)), "masterVolume": 1, "exportQuality": "high",
            "mediaBin": [{"id": "bubbl-m1", "name": os.path.basename(c.path), "path": c.path, "type": "video", "duration": round(c.dur, 3), "hasVideo": True, "hasAudio": bool(c.info.get("audio", True)), "fps": round(c.fps, 3), "width": c.w, "height": c.h}],
            "clips": clips, "texts": [], "markers": sorted(marks, key=lambda m: m["t"])}


def tag_label(i):
    """How a tag reads in VidHelm. A stretch says how long it is, so the person or an assistant there can cut it."""
    return label(i) + (f" ({i['to'] - i['from']:.1f} s from here)" if i["kind"] in ("cut", "retake", "again") else "")


def table(c, stream=None):
    f = io.StringIO(); w = csv.writer(f, lineterminator="\r\n"); w.writerow(["What", "Time", "From", "To", "Seconds", "From seconds", "To seconds", "Words"] + (["In the stream"] if stream else []))
    for i in c.items:
        words = i.get("text") or ""; words = "'" + words if words[:1] in "=+-@" else words          # a spreadsheet must not take a note for a sum
        w.writerow([V.NAMES[i["kind"]], V.clock(i["at"], True), V.clock(i["from"], True), V.clock(i["to"], True), i["at"], i["from"], i["to"], words] + ([V.clock(stream[i["id"]], True) if i.get("id") in stream else ""] if stream else []))
    return f.getvalue()


def counts(items):
    """"3 highlights, 2 cuts and 1 chapter"."""
    n = [(sum(1 for i in items if i["kind"] == k), PLURAL[k]) for k in ("keep", "cut", "retake", "again", "chapter", "note")]
    bits = [f"{x} {w if x == 1 else w.replace('line', 'lines') if 'line' in w else w + 's'}" for x, w in n if x]
    return ", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0] if bits else "nothing tagged"


def notes_md(c, made, extra=()):
    say = lambda i, r=True: f"- **{V.clock(i['from'])}" + (f" to {V.clock(i['to'])}" if r and int(i["to"]) > int(i["from"]) else "") + "**" + (f"  {i['text']}" if i.get("text") else "")
    out = [f"# Video notes: {c.title}", "", f"{counts(c.items)[:1].upper() + counts(c.items)[1:]}, in {V.clock(c.dur)} of video." + (f" The first cut is {V.clock(sum(b - a for a, b in c.keep))}." if c.keep != [[0.0, c.dur]] else ""), ""]
    out += [f"Video: {c.path}", ""] if c.path else ["I couldn't find the video itself, so times count from when the notes began. Say: match my notes to my video.", ""]
    out += [x for e in extra for x in (e, "")]
    for k, head, tell in (("keep", "Highlights", "Ready for clips and shorts."), ("cut", "Cut these", "Each goes back to where the talking began. Check the edges."), ("retake", "Retakes", "The go before \"take that again\"."),
                          ("again", "Said twice", "The first go of a line said again. Left in the first cut: pick the better one."), ("note", "Notes", ""), ("did", "What Bubbl was asked on camera", "")):
        got = [i for i in c.items if i["kind"] == k]
        if got: out += [f"## {head}", ""] + ([tell, ""] if tell else []) + [say(i, k not in ("note", "did")) for i in got] + [""]
    ch = chapters(c.items, c.dur)
    if ch: out += ["## Chapters", "", "To paste into a YouTube description:", "", "```", chapter_text(ch), "```", ""] + ([f"YouTube shows chapters only when there are three or more. You have {len(ch)}.", ""] if len(ch) < 3 else []) + ["If you cut the video, the times move. Chapters.txt has them for the first cut too.", ""]
    how = {"Markers for Resolve.edl": f"**DaVinci Resolve**: put the video on a {c.base if not c.ntsc else round(c.fps, 2)} fps timeline, right-click the timeline in the Media Pool, Timelines, Import, Timeline Markers from EDL, and pick `Markers for Resolve.edl`.",
           "Premiere and Resolve.xml": "**Premiere Pro** (or Resolve): File, Import, `Premiere and Resolve.xml`. It holds the whole video with markers, and the first cut and highlights when there are any.",
           "Final Cut Pro.fcpxml": "**Final Cut Pro**: File, Import, XML, `Final Cut Pro.fcpxml`.", "VidHelm.json": "**VidHelm**: Open, `VidHelm.json`, or `VidHelm first cut.json`. Or with VidHelm open, say: send my video notes to VidHelm.",
           "Notes as captions.srt": "**CapCut and others**: import `Notes as captions.srt` as captions. They sit over the video where each note is. Delete them before you export."}
    got = [how[k] for k in how if k in made]
    if got: out += ["## Open them in your editor", ""] + [f"- {g}" for g in got] + [""]
    if c.path.lower().endswith(".mkv"): out += ["This is an MKV file, which Premiere and Final Cut Pro can't open. In OBS: File, Remux Recordings makes an MP4 of it in seconds. Then say: update my video notes.", ""]
    return "\n".join(out)


def _save(path, text):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8", newline="") as f: f.write(text)
    appdir.swap_in(tmp, path)


def beside(path):
    """The folder that travels with a video: "<its name> - Bubbl notes", next to it."""
    return os.path.join(os.path.dirname(path), os.path.splitext(os.path.basename(path))[0] + " - Bubbl notes")


def remuxed(path):
    """OBS can leave an MP4 beside each MKV: that one opens everywhere."""
    alt = os.path.splitext(path)[0] + ".mp4"
    return alt if path.lower().endswith((".mkv", ".flv")) and os.path.isfile(alt) and (probe(alt) or {}).get("whole") else path


def write(where):
    """Write everything for the notes in this folder. [{"folder", "path", "items", "clip"}], one for each video."""
    events = V.read(where); done = []; got = V.resolve(events); many = sum(1 for r, _, _ in got if r["out"] != "stream") > 1
    streams = {i["id"]: i["at"] for r, items, _ in got if r["out"] == "stream" for i in items if i.get("id")} if any(r["out"] != "stream" for r, _, _ in got) else {}
    for n, (r, items, talk) in enumerate(got, 1):
        if r["out"] == "stream" and streams: continue                      # the stream was recorded too: its times go in a column of their own
        path = remuxed(r["path"]) if r["path"] and os.path.isfile(r["path"]) else ""; info = probe(path) if path else None
        dur = V.place(r, r["to"]); title = os.path.splitext(os.path.basename(path))[0] if path else os.path.basename(where) + (f" part {n}" if many else "")
        c = Clip(path, items, talk, info, dur, title); extra = []
        if r.get("loose"): extra.append("The recording looks paused or trimmed, so times after that point may be late. With OBS connected (Settings, Videos and streaming) pauses are followed exactly.")
        if r["out"] == "stream": extra.append("Times count from when the stream started, as on the replay.")
        files = {"notes.csv": table(c, streams), "Markers for Resolve.edl": edl(c), "Notes as captions.srt": srt(c)}
        ch, ch2 = chapters(items, c.dur), chapters(items, sum(b - a for a, b in c.keep), c.keep)
        if ch: files["Chapters.txt"] = chapter_text(ch) + ("\n\n\nFor the first cut:\n\n" + chapter_text(ch2) if ch2 != ch and ch2 else "") + "\n"
        if path:
            files.update({"Premiere and Resolve.xml": xmeml(c), "Final Cut Pro.fcpxml": fcpxml(c), "VidHelm.json": json.dumps(vidhelm(c), indent=1, ensure_ascii=False)})
            if len(c.keep) > 1 or c.keep != [[0.0, c.dur]]: files["VidHelm first cut.json"] = json.dumps(vidhelm(c, True), indent=1, ensure_ascii=False)
        files["notes.json"] = json.dumps({"format": "bubbl-video-notes", "version": 1, "made": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "video": {"path": path, "duration": round(c.dur, 3), "fps": round(c.fps, 3), "width": c.w, "height": c.h, "kind": r["out"]},
                                          "items": [dict(i, label=label(i)) for i in items], "first_cut": c.keep, "highlights": c.best, "chapters": [{"at": t, "name": x} for t, x in ch], "talking": talk}, indent=1, ensure_ascii=False)
        files["Notes.md"] = notes_md(c, files, extra)
        for out in ([beside(path)] if path else []) + [os.path.join(where, f"Part {n}") if many else where]:         # next to the video; where that can't be written, in the notes' own folder
            try:
                os.makedirs(out, exist_ok=True)
                for name, text in files.items(): _save(os.path.join(out, name), text)
                for old in ("Chapters.txt", "VidHelm first cut.json"):
                    if old not in files and os.path.exists(os.path.join(out, old)): os.remove(os.path.join(out, old))
                break
            except OSError as e: print(f"   (video notes: could not write in {out}: {e})"); out = ""
        if out: done.append({"folder": out, "path": path, "items": items, "clip": c})
    return done
