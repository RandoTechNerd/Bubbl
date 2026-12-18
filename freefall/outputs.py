"""What kind of output a request wants. Four kinds, decided before Bubbl does the work:

  video    a NEW short video made by Gemini Omni Flash (paid tier; it asks first, with the price)
           "make a video of a fox running through snow", "animate that", "turn my screen into a video"
  image    a NEW picture made by Gemini from words (and maybe a reference)
           "make me a picture of a fox", "generate a logo for a bakery", "turn my screen into a watercolour"
  overlay  marks drawn ON the screen, over what is there now: arrows, circles, highlights, labels
           "draw an arrow on that button", "circle the total", "highlight the save button", "show me where the export button is"
  window   the result in a window of its own that can be moved, kept and closed
           "open that in a window", "show the weather in a separate window", "pop it out"
  answer   a normal reply: spoken, and in the answer card beside the bubble (and every ordinary command)
           "what time is it in Tokyo", "click save", "what's on my calendar"

WHERE A MADE PICTURE OR VIDEO SHOWS: inside the bubble itself (it grows round it, with save, copy, open in a window,
use as reference and close icons). Its own window only when one is asked for: "... in a new window", "open that in a
window", "pop it out", the bubble's open-in-a-window icon, or Make a picture in Settings. Window words win.

THE RULES (first match wins; tests\\output_checks.txt and tests\\outputs_check.py hold the examples):
  1. window   the words ask for a window: "in a (new|separate|its own|pop-up) window", "pop it out", "open that in a window".
              A window request may carry another one ("make a picture of a fox in a new window"): the window rule names
              where it goes, and the rest is decided again with the window words taken off.
  2. overlay  a mark (arrow, circle, box, highlight, underline, label, tick...) put ON, AT, AROUND or NEXT TO something,
              or the verbs highlight / underline / circle / point to / show me where, or drawing "on the screen".
  3a. video   videos.wanted() (video, clip, animation, movie... or "animate", "bring it to life", "turn X into a video").
  3. image    images.wanted() or images.editing() (picture words: picture, image, photo, logo, poster, watercolour...).
  4. answer   everything else. It is SURE unless the words are output-ambiguous (draw, sketch, paint, illustrate,
              visualise, show me, diagram, chart...): "draw a cat" could be a made picture or the drawing bubble.
  5. unsure   only then, and only with a decision model set up (Settings > AI services > Decision model), Jev or Clef
              is asked to choose among the four with the descriptions in KINDS. Its pick is used when its confidence is
              at least jev.sure() (0.75); else the fallback guess: draw/paint/sketch/illustrate -> image, otherwise answer.
The decision model never blocks anything: no model, no answer in time, or low confidence all fall back to the rules.

Compare mode: compare(request) asks every decision model that is set up (Jev on Cloudflare, Clef, Clef flash, Jev on
TypeSafe) the same routing question at the same time and returns each one's pick, confidence and latency.
Run from a terminal: python outputs.py "draw an arrow on that button"     (add --compare to ask the models)
"""
import re
import threading
import time

KINDS = {
    "video": "Make a NEW short video clip or animation with a video generator, from a description or from a picture.",
    "image": "Make a NEW picture or illustration with an image generator, from a description (and maybe a reference picture).",
    "overlay": "Draw or mark something directly ON the screen over what is there now: an arrow, a circle, a highlight, a label pointing at something.",
    "window": "Show the result in a separate window of its own that the person can move, keep and close.",
    "answer": "A normal reply or action: say or show a short answer beside the assistant, or just do what was asked.",
}
_MARK = r"(?:arrow|circle|box|rectangle|square|ring|outline|highlight|underline|line|mark|marker|label|note|callout|tick|check ?mark|cross|x|star|dot|pointer|spotlight|halo)"
WINDOW = re.compile(r"\b(?:in|into|on|to|as) (?:a |an |its own |their own |it'?s own |a new |a separate |another |a different |a pop-?up |a floating |a little |a big )+(?:\w+ )?(?:window|popup|pop-up|panel)\b"
                    r"|\bpop (?:it|that|this|them) (?:out|up)\b|\bpop-?out\b|\b(?:open|show|put) (?:it|that|this|them|the (?:answer|result|picture|image)) (?:up )?(?:in|into) (?:a |its own |a new |a separate )?window\b"
                    r"|\bin a pop-?up\b|\bseparate window\b|\bnew window\b", re.I)
_BROWSER_WINDOW = re.compile(r"\b(?:browser|chrome|edge|firefox|incognito|private|explorer|file explorer|terminal|command prompt|powershell|notepad|word|excel)\b.*\bwindow\b|\bwindow\b.*\b(?:browser|chrome|edge|firefox|incognito)\b|^(?:open|start|launch) (?:a )?new window$|\b(?:close|minimi[sz]e|maximi[sz]e|move|resize|snap|switch)\b.*\bwindows?\b", re.I)
THAT = re.compile(r"^(?:(?:can you|could you|please|now)\s+)*(?:open|show|put|pop|display)(?: me)? (?:it|that|this|them|the (?:answer|result|last answer|picture|image|last picture))(?: up| out)?$|^(?:pop (?:it|that|this) (?:out|up))$", re.I)
OVERLAY = (re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:draw|put|add|place|stick|show|make|give me|throw) (?:me )?(?:an? |some |the |a big |a little |a small |a red |a bright )?(?:\w+ )?{_MARK}e?s? (?:on|at|to|around|over|under|beside|next to|pointing (?:to|at)|by|onto|near|above|below)\b", re.I),
           re.compile(r"^(?:(?:can you|could you|please|now)\s+)*(?:highlight|underline|circle|outline|box in|point (?:to|at|out)|show me where(?! i'?m | i am | my eyes| you)|mark up|annotate|label|spotlight)\b(?!.*\b(?:picture|image|photo|illustration)s? (?:of|showing)\b)", re.I),
           re.compile(r"\b(?:draw|write|sketch|scribble|doodle) .*\b(?:on|over|across) (?:my |the |this )?(?:screen|desktop|page)\b", re.I))
AMBIGUOUS = re.compile(r"\b(?:draw|sketch|paint|illustrat\w*|visuali[sz]e|doodle|render|show me|diagram|chart|picture|image|overlay|on screen|on the screen|move|moving|motion|footage|scene)\b", re.I)
_GUESS_IMAGE = re.compile(r"^(?:(?:can you|could you|please|now)\s+)*(?:draw|paint|sketch|illustrate|render|doodle|imagine)\b", re.I)


def _strip_window(plain):
    """The request with its window words taken off: "make a picture of a fox in a new window" -> "make a picture of a fox"."""
    p = WINDOW.sub("", plain)
    return re.sub(r"\s{2,}", " ", re.sub(r"\s+(?:and|then)$", "", p.strip(" ,.!?"))).strip(" ,.!?")


def strip_window(plain):
    return _strip_window(plain)


def _rules(plain):
    """(kind, rule name) from the rules alone, or (None, '') when they cannot tell."""
    p = plain.strip(" .!?")
    if WINDOW.search(p) and not _BROWSER_WINDOW.search(p):
        return "window", "window words"
    editing = re.search(r"\b(?:paragraph|sentence|line|word|words|text|selection|everything|all of it|cell|row|column)s?\b|\b(?:copy|cut|paste|delete|bold|italic|select)\b", p, re.I)
    for i, rx in enumerate(OVERLAY):
        if rx.search(p) and not (editing and i == 1):          # "highlight the second paragraph" selects text, it draws nothing
            return "overlay", ("mark on something", "mark verb", "draw on the screen")[i]
    try:
        import videos
        if videos.wanted(p):
            return "video", "video words"
    except Exception:
        pass
    try:
        import images
        if images.wanted(p) or images.editing(p):
            return "image", "picture words"
    except Exception:
        pass
    if not AMBIGUOUS.search(p):
        return "answer", "nothing about pictures, marks or windows"
    return None, ""


_SAY = r"(?:,? (?:and )?(?:saying|that says|which says|with the words|labell?ed|reading)(?: that)? (?P<why>.+))?"
_TO_POINT = ((re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:draw|put|add|place|stick|show|make|give me|throw) (?:me )?(?:an? |some |the |a big |a little |a small |a red |a bright )?(?:\w+ )?(?:arrow|pointer|dot|marker)s? (?:on|at|to|pointing (?:to|at)|next to|by|near|above|below|onto) (?P<what>.+?){_SAY}$", re.I), "point to"),
            (re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:draw|put|add|place|stick|show|make|give me|throw) (?:me )?(?:an? |some |the |a big |a little |a small |a red |a bright )?(?:\w+ )?(?:label|note|callout)s? (?:on|at|to|next to|by|near|beside|onto) (?P<what>.+?){_SAY}$", re.I), "label"),
            (re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:draw|put|add|place|stick|show|make|give me|throw) (?:me )?(?:an? |some |the |a big |a little |a small |a red |a bright )?(?:\w+ )?(?:circle|box|rectangle|square|ring|outline|highlight|underline|line|mark|tick|check ?mark|cross|x|star|spotlight|halo)e?s? (?:on|at|to|around|over|under|beside|next to|by|onto|near) (?P<what>.+?){_SAY}$", re.I), "circle"),
            (re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:highlight|underline|outline|box in|spotlight|mark) (?P<what>.+?){_SAY}$", re.I), "circle"),
            (re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*show me where(?! i'?m | i am | my eyes| you) (?P<what>.+?)(?: is| are)?{_SAY}$", re.I), "point to"))


def to_overlay(plain):
    """An overlay request in the words Bubbl's screen marks already take ("point to X", "circle X", "label X, saying Y"), or ''."""
    p = plain.strip(" .!?")
    for rx, verb in _TO_POINT:
        m = rx.match(p)
        if m:
            what = re.sub(r"^(?:the |that |this |my )?", lambda mm: mm.group(0) if mm.group(0).strip() in ("that", "this") else "", m.group("what").strip())
            return f"{verb} {what}" + (f", saying {m.group('why').strip()}" if m.group("why") else "")
    return ""


def question(plain):
    """The routing question, as a decision model takes it."""
    return (f"A person said to the voice assistant on their computer: \"{plain}\"",
            "What kind of output should the assistant produce for this request?", dict(KINDS))


def decide(plain, model=True, cfg=None, via=None, timeout=3.0):
    """{"kind", "sure", "conf", "by", "rest"}. rest: the request to carry on with (window words taken off for a window)."""
    kind, why = _rules(plain)
    if kind == "window":
        rest = _strip_window(plain)
        inner = decide(rest, model, cfg, via, timeout)["kind"] if rest and not THAT.match(rest) else "answer"
        return {"kind": "window", "sure": True, "conf": 1.0, "by": f"rule: {why}", "rest": rest, "inner": inner}
    if kind:
        return {"kind": kind, "sure": True, "conf": 1.0, "by": f"rule: {why}", "rest": plain}
    guess = "image" if _GUESS_IMAGE.match(plain.strip()) and not re.search(r"\b(?:diagram|chart|graph|flow ?chart|map|table|plan)\b", plain, re.I) else "answer"
    if model:
        try:
            import jev
            c = via or jev.config(cfg)
            if c:
                state, instr, opts = question(plain)
                pick, conf = jev.choose(state, instr, opts, cfg, timeout=timeout, via=c)
                if pick and conf >= jev.sure(cfg):
                    return {"kind": pick, "sure": True, "conf": conf, "by": f"model: {c[0]}", "rest": plain}
                return {"kind": guess, "sure": False, "conf": conf, "by": f"fallback guess ({c[0]} said {pick or 'nothing'} at {conf:.2f})", "rest": plain}
        except Exception as e:
            return {"kind": guess, "sure": False, "conf": 0.0, "by": f"fallback guess (decision model failed: {type(e).__name__})", "rest": plain}
    return {"kind": guess, "sure": False, "conf": 0.0, "by": "fallback guess (no decision model)", "rest": plain}


def compare(plain, providers=None, cfg=None, timeout=8.0):
    """Every decision model that is set up, asked the same routing question at once.
    Returns [{"provider", "label", "kind", "conf", "ms", "error"}], one per provider, in PROVIDERS order."""
    import jev
    provs = providers or list(jev.PROVIDERS)
    state, instr, opts = question(plain)
    out = {p: {"provider": p, "label": jev.PROVIDERS.get(p, p), "kind": None, "conf": 0.0, "ms": 0.0, "error": ""} for p in provs}

    def run(p):
        c = jev.config_for(p, cfg)
        if not c:
            out[p]["error"] = "not set up (needs " + ("a TypeSafe key" if p == "typesafe" else "a Cloudflare token and account id") + ")"; return
        t0 = time.perf_counter()
        status, answers, err = jev._request(c[0], c[1], c[2], state, {"pick": {"type": "choice", "instructions": instr, "criteria": opts}}, timeout)
        out[p]["ms"] = (time.perf_counter() - t0) * 1000
        a = (answers or {}).get("pick") or {}
        if not a:
            out[p]["error"] = f"no answer ({status} {err})".strip()[:160]; return
        pick = a.get("choice"); conf = a.get("confidence")
        if conf is None and isinstance(a.get("probabilities"), dict):
            conf = a["probabilities"].get(pick)
        out[p]["kind"] = pick; out[p]["conf"] = float(conf or 0.0)
    threads = [threading.Thread(target=run, args=(p,), daemon=True) for p in provs]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout + 2)
    return [out[p] for p in provs]


# Said loosely, and often misheard: Jev as Jeff, Jev's, Jeb, chef; Clef as cleff, Cliff, klef. Checked on the raw words, FIRST,
# before anything else can take them: "compare Jev and Clef. Can you draw a sunset" compares "draw a sunset".
_NM = r"(?:jev'?s?|jeff'?s?|jeb|jab|chev|chef|j\.? ?e\.? ?v\.?|clef[- ]flash|clef'?s?|cleff|cliff'?s?|claf|klef|type ?safe)"
_MODELS = rf"(?:(?:the |both |all (?:the )?|your )?(?:decision |routing |two |three )?models?|{_NM}(?:\s*(?:,|and|&|with|against|vs\.?|versus|or|to)\s*{_NM})*(?: models?)?)"
_FILL = r"^\W*(?:(?:hey|ok|okay)\W+)?(?:(?:bubbl|bubble|bobble)\W+)?(?:(?:can you|could you|please|now|let'?s|go ahead and|i want to|try to)\s+)*"
_PAIR = rf"(?:(?:the |both |all (?:the )?|your )?(?:decision |routing |two |three )?models|{_NM}(?:\s*(?:,|and|&|with|against|vs\.?|versus|or|to)\s*{_NM})*(?: models?)?)"
_ASKS = (re.compile(_FILL + rf"(?:compare|race|pit)\s+{_MODELS}\b(?P<rest>.*)$", re.I),
         re.compile(_FILL + rf"(?:test|run)\s+{_PAIR}\b(?P<rest>.*)$", re.I),
         re.compile(_FILL + rf"{_NM}\s*(?:vs\.?|versus|or|against)\s*{_NM}\b(?P<rest>.*)$", re.I),
         re.compile(_FILL + r"which (?:decision |routing )?model\s+(?:is (?:better|right|best)|wins|would (?:pick|choose)|picks|is faster)\b(?P<rest>.*)$", re.I))


def compare_request(text):
    """(True, the request to compare on, '' if none was said) for a compare of the decision models, else None."""
    t = (text or "").strip()
    for rx in _ASKS:
        m = rx.match(t)
        if m:
            rest = m.group("rest")
            rest = re.sub(r"^[\s,.:;!?\-]*(?:(?:on|for|with|using|about|against)\b)?[\s,.:;]*(?:(?:the |this )?request\b|this\b(?=\s*:))?[\s,.:;\"']*", "", rest, flags=re.I)
            for _ in range(3):
                rest = re.sub(r"^(?:(?:hey|ok|okay)\W+)?(?:(?:bubbl|bubble)\W+)?(?:can you|could you|would you|will you|please|and|so|now|like|um|uh)\b[\s,]*", "", rest, flags=re.I)
            return True, rest.strip(" \t.!?\"'")
    return None


def compare_text(plain, rows):
    """The compare as plain lines, for a card or a terminal."""
    lines = [f"Which output for: \"{plain}\"", f"Rules alone: {(_rules(plain)[0] or 'unsure')}"]
    for r in rows:
        lines.append(f"{r['label']}: " + (f"{r['kind']} at {r['conf'] * 100:.0f}% in {r['ms']:.0f} ms" if r["kind"] else r["error"]))
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    args = [a for a in sys.argv[1:] if a != "--compare"]
    text = " ".join(args) or "draw an arrow on that button"
    print(decide(text, model="--compare" in sys.argv))
    if "--compare" in sys.argv:
        print(compare_text(text, compare(text)))
