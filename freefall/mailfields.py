"""Filling out an email by voice, by rules (no AI): who it is to, the subject, the words, Cc and Bcc, moving between the
fields, attaching a file, reading it all back, and sending only after a yes.

    "new email" / "compose an email to sam at gmail dot com"
    "to randotechnerd at gmail dot com"  "send it to ..."  "put ... in the to field"  ("two field" is heard for "to field")
    "subject is lunch, no wait, make it dinner"  "the subject should say ..."  "change the subject to ..."
    "the body says ..."  "the message is ..."  "write ..." (in an open message)  "add a line that says ..."
    "add a cc to ..."  "cc ..."  "bcc ..."
    "go to the subject / the body / the to line"
    "attach C:\\...\\file.txt" / "attach the file called notes"
    "read it back"   "send it" (asks first, and says who it goes to)

Fields are found by their accessibility names and focused directly (no Tab counting, no mouse guessing). A recipient is
typed and committed with a comma, so Gmail keeps exactly the typed address instead of the top autocomplete suggestion.
"""
import difflib
import re

import edits

_LEAD = r"^(?:(?:ok|okay|alright|so|now|and|then|please|can you|could you|will you|would you|hey bubbl|bubbl|bubble|uh|um)[,.!]?\s+)*"
# "subject is lunch, no wait, make it dinner": the last version counts
_CORRECT = re.compile(r"[,.;]?\s*\b(?:no,? wait|no,? no|wait,? no|actually|i mean|sorry|scratch that|correction|no)\b[,.]?\s+(?:make (?:it|that)|change (?:it|that) to|it'?s|it should be|it should say|say|instead)?[,:]?\s*", re.I)

NEW = re.compile(_LEAD + r"(?:(?:compose|write|start|draft|create|make|open|begin)(?: me)?(?: a| an)?(?: new| quick)? (?:e-?mail|mail|message)|new (?:e-?mail|mail|message))"
                 r"(?: (?:to|for) (?P<to>.+?))?(?:[,.]? (?:about|with the subject|subject(?: is)?) (?P<subject>.+?))?(?:[,.]? (?:that says|saying|and say|body says) (?P<body>.+))?$", re.I)
TO = re.compile(_LEAD + r"(?:(?:send|address) (?:it|this|that|the (?:e-?mail|message)) to|(?:it'?s|this is) (?:going )?to|(?:put|type|add|enter) (?P<who1>.+?) (?:in|into|on|as) the (?:to|two|too|recipient)(?: field| line| box)?|(?:put|type|enter|fill) (?:in|into) the (?:to|two|too|recipient) (?:field|line|box)"
                r"|(?:the |in the )?(?:to|two|too|recipient) (?:field|line|box)(?: is| should be| says|,)?|(?:add|put) (?:a )?(?:recipient|to)|to|two|recipient(?: is)?)\s*[:,]?\s+(?P<who>.+)$", re.I)
CC = re.compile(_LEAD + r"(?:add (?:a |an )?(?P<k1>cc|bcc|blind (?:carbon )?copy|carbon copy|copy)(?: (?:to|for))?|(?P<k2>cc|bcc|see see|bee see see)(?: (?:it |this )?to)?|(?:copy|cc) in) (?P<who>.+)$", re.I)
SUBJECT = re.compile(_LEAD + r"(?:(?:the |make the |set the |change the |put the )?subject(?: line)?(?: (?:is|to|should be|should say|says|say|reads|will be|as|of))?|(?:make|set|change) (?:the )?subject(?: line)? (?:to|as|into)|title(?: is)?)\s*[:,]?\s+(?P<text>.+)$", re.I)
BODY = re.compile(_LEAD + r"(?:(?:the )?(?:body|message|email|e-mail|note)(?: text)? (?:says|should say|is|will say|reads|to say)|(?:make |set |change )(?:the )?(?:body|message)(?: to| say)?|write|dictate)\s*[:,]?\s+(?P<text>.+)$", re.I)
TYPE = re.compile(_LEAD + r"type\s+(?P<text>.+)$", re.I)
ADD_LINE = re.compile(_LEAD + r"(?:add|append|tack on) (?:a |another |one more )?(?:line|sentence|bit)?(?: at the end)? ?(?:that says|saying|:)\s*(?P<text>.+)$", re.I)
GO = re.compile(_LEAD + r"(?:go|jump|move|skip|switch|take me)(?: back)? (?:to|into) (?:the )?(?P<field>to|two|too|recipient|cc|bcc|subject|body|message|email body|message body)(?: line| field| box| part)?$"
                r"|^(?:click|focus|select)(?: on| in)? (?:the )?(?P<field2>to|subject|body|message|cc|bcc)(?: line| field| box)$", re.I)
READ = re.compile(_LEAD + r"(?:read (?:it|that|this|the (?:e-?mail|message|draft)|me (?:the |my )?(?:e-?mail|message|draft)|(?:it|that) all) ?(?:back|out|over|to me)?|what does (?:it|the (?:e-?mail|message)) say|check (?:it|the (?:e-?mail|message))(?: for me)?|read back)$", re.I)
ATTACH = re.compile(_LEAD + r"(?:attach|add (?:an |the )?attachment|add the file|attach the file)(?: (?:called|named))? (?P<what>.+?)(?: to (?:it|this|the (?:e-?mail|message)))?$", re.I)
SEND = re.compile(_LEAD + r"(?:send it|send that|send this|send the (?:e-?mail|message|mail|draft)|go ahead and send(?: it)?|hit send|press send|click send)$", re.I)
DISCARD = re.compile(_LEAD + r"(?:discard|delete|throw away|bin|scrap|get rid of) (?:the |this |that )?(?:draft|e-?mail|message)$", re.I)

FIELD_NAMES = {"to": ("to recipients", "to"), "cc": ("cc recipients", "cc"), "bcc": ("bcc recipients", "bcc"),
               "subject": ("subject", "add a subject"), "body": ("message body", "message", "page 1 content", "body")}
FIELD_WORDS = {"two": "to", "too": "to", "recipient": "to", "message": "body", "email body": "body", "message body": "body"}


def last_version(text):
    """Self-corrections: "lunch, no wait, make it dinner" -> "dinner"."""
    parts = [x for x in _CORRECT.split(text.strip()) if x is not None]
    new = (parts[-1] if parts[-1].strip() else text).strip().strip(" ,.")
    if len(parts) > 1:
        old = parts[-2].strip().strip(" ,.")
        if len(new.split()) == 1 and len(old.split()) > 2:
            return old.rsplit(" ", 1)[0] + " " + new          # "meet at 5, actually make it 6": only the last word changes
    return new


def address(spoken, known=()):
    """A spoken recipient as an address. Close to a known address (the account, earlier recipients) -> that one, so
    "random tech nerd at gmail" is randotechnerd@gmail.com. A plain name is left as a name for the contact list."""
    s = last_version(spoken).strip().strip(".,")
    s = re.sub(r"^(?:the |to |two )", "", s, flags=re.I)
    s = re.sub(r"\b(?:at gmail)\s*$", "at gmail dot com", s, flags=re.I)        # "at gmail": gmail.com is meant
    out = edits.addresses(s)
    if "@" not in out:
        out = re.sub(r"\s+at\s+", "@", s.lower()) if re.search(r"\s+at\s+\w", s, re.I) else s
        out = re.sub(r"\s+(?:dot|period|point)\s+", ".", out, flags=re.I)
    if "@" in out:
        out = re.sub(r"\s+", "", out).lower().strip(".")
        local, _, dom = out.partition("@")
        if "." not in dom and dom:
            dom += ".com"
        out = local + "@" + dom
        spelled = re.search(r"\b(?:dot|period|point|underscore|under score|dash|hyphen|minus|plus)\b.*\bat\b", s, re.I) or re.search(r"[._-]", local)
        best = None if spelled else max(known, key=lambda k: difflib.SequenceMatcher(None, out, k.lower()).ratio(), default=None)
        if best and out != best.lower() and difflib.SequenceMatcher(None, out, best.lower()).ratio() >= 0.86 and out.split("@")[1] == best.lower().split("@")[1]:
            return best.lower()
        return out
    squashed = re.sub(r"\s+", "", s.lower())
    for k in known:                                              # "random tech nerd": a name that sounds like a known address's name
        if difflib.SequenceMatcher(None, squashed, k.lower().split("@")[0]).ratio() >= 0.86:
            return k.lower()
    return s


def valid(addr):
    return bool(re.fullmatch(r"[a-z0-9._%+'-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", addr or "", re.I))


def subject_text(t):
    t = last_version(t).strip().strip("\"'").rstrip(".")
    return t[:1].upper() + t[1:]


def body_text(t, marks=None):
    t = last_version(t).strip().strip("\"'")
    # Said in one go ("hi Sam period my email is ... period see you soon period"): every spoken full stop is one, mid-text
    # too, except where "period" is a word ("the period of", "a period").
    t = re.sub(r"(?<!\bthe )(?<!\ba )\b(?:period|full stop)\b(?! of\b)(?=\s+\w|\s*$)", "period_mark_", t, flags=re.I)
    t = t.replace("period_mark_", "period") if t.count("period_mark_") < 2 else re.sub(r"\s*period_mark_\s*", ". ", t).strip()
    t = edits.dictated(t, marks) if marks else edits.addresses(t)
    t = re.sub(r"([.!?]\s+)([a-z])", lambda x: x.group(1) + x.group(2).upper(), t)          # a capital after each full stop
    t = t[:1].upper() + t[1:]
    return t if re.search(r"[.!?]$", t) else t + "."


def parse(plain, composing):
    """(kind, value). Kinds: new, to, cc, bcc, subject, body, add, go, read, attach, send, discard. Field commands only
    count while a message is being written (composing), except "new email"."""
    p = plain.strip(" .!?")
    m = NEW.match(p)
    if m:
        return "new", {"to": m.group("to"), "subject": m.group("subject"), "body": m.group("body")}
    if not composing:
        return None, None
    if SEND.match(p):
        return "send", None
    if READ.match(p):
        return "read", None
    if DISCARD.match(p):
        return "discard", None
    m = GO.match(p)
    if m:
        f = (m.group("field") or m.group("field2")).lower()
        return "go", FIELD_WORDS.get(f, f)
    m = CC.match(p)
    if m:
        k = (m.group("k1") or m.group("k2") or "cc").lower()
        return ("bcc" if k.startswith(("bcc", "blind", "bee")) else "cc"), m.group("who")
    m = SUBJECT.match(p)
    if m:
        return "subject", m.group("text")
    m = ATTACH.match(p)
    if m:
        return "attach", m.group("what").strip().strip("\"'")
    m = ADD_LINE.match(p)
    if m:
        return "add", m.group("text")
    m = TO.match(p)
    if m:
        who = (m.group("who1") or m.group("who") or "").strip()
        if re.search(r"@|\bat\b.*\b(?:dot|com|gmail|outlook|yahoo|hotmail|icloud)\b|^[a-z]+(?: [a-z]+)?$", who, re.I) and not re.match(r"^(?:the )?(?:subject|body|end|start|top|bottom|inbox)\b", who, re.I):
            return "to", who
    m = TYPE.match(p)
    if m:
        return "type", m.group("text")
    m = BODY.match(p)
    if m and not re.search(r"\b(?:on (?:the |my )?screen|in (?:a |the )?(?:note|notepad|sticky note))$", p, re.I) and not re.match(r"^(?:write|type|dictate|say)\s+(?:a|an|some|me a)\s+(?:paragraph|poem|story|summary|list|note|reply|email|message)\b", p, re.I):
        return "body", m.group("text")
    return None, None


# ---------------------------------------------------------------- the message on screen, through accessibility
class Compose:
    """The newest message being written in a mail window: its fields by name, focused directly, read back."""
    CHIP = "press delete to remove this chip"

    def __init__(self, hwnd, els):
        self.hwnd, self.els = hwnd, els

    @classmethod
    def find(cls, hwnd):
        from platforms import P
        if P.name == "mac":
            from platforms.mac.mailbox import MacCompose
            try:
                return MacCompose.find(hwnd, FIELD_NAMES)
            except Exception:
                return None
        try:
            import ctypes, screen
            from comtypes.gen import UIAutomationClient as UIA
            uia = screen._client(); root = uia.ElementFromHandle(ctypes.c_void_p(hwnd))
            cond = uia.CreateOrCondition(uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_EditControlTypeId),
                                         uia.CreateOrCondition(uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_ComboBoxControlTypeId),
                                                               uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_DocumentControlTypeId)))
            found = root.FindAll(UIA.TreeScope_Descendants, cond); els = []
            groups = root.FindAll(UIA.TreeScope_Descendants, uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_GroupControlTypeId))
            for i in range(groups.Length):                         # Outlook: the To, Cc and Bcc lines are groups by those names
                g = groups.GetElement(i)
                try:
                    if (g.CurrentName or "").strip().lower() in ("to", "cc", "bcc"):
                        r = g.CurrentBoundingRectangle
                        if r.right - r.left > 40:
                            els.append((g, (g.CurrentName or "").strip().lower(), (r.left, r.top, r.right, r.bottom)))
                except Exception:
                    continue
            for i in range(found.Length):
                e = found.GetElement(i)
                try:
                    r = e.CurrentBoundingRectangle
                    if r.right - r.left > 0:
                        els.append((e, (e.CurrentName or "").strip().lower(), (r.left, r.top, r.right, r.bottom)))
                except Exception:
                    continue
            bodies = [x for x in els if x[1].startswith(FIELD_NAMES["body"][:3]) and x[1] not in ("message", "body") or x[1] in ("message body",)]
            if not bodies:
                return None
            body = max(bodies, key=lambda x: x[2][0])                        # Gmail opens a new message on the right
            l, r = body[2][0] - 80, body[2][2] + 80
            mine = [x for x in els if x[2][0] >= l and x[2][2] <= r]
            c = cls(hwnd, mine); c.body_rect = body[2]; c.uia = uia; c.root = root
            return c
        except Exception:
            return None

    def field(self, which):
        names = FIELD_NAMES[which]
        for n in names:
            hit = [x for x in self.els if x[1] == n or (len(n) > 3 and x[1].startswith(n))]
            if hit:
                return hit[0][0]
        return None

    def focus(self, which):
        """Put the cursor in the field, and check it is there (a line that has only just opened can refuse it at first)."""
        import time
        for attempt in range(4):
            if attempt:
                time.sleep(0.3)
                fresh = Compose.find(self.hwnd)
                if fresh:
                    self.els, self.body_rect = fresh.els, fresh.body_rect
            e = self.field(which)
            if e is None:
                continue
            try:
                e.SetFocus(); time.sleep(0.05)
                f = self.uia.GetFocusedElement()
                if self.uia.CompareElements(f, e) or (f.CurrentName or "").strip().lower() in FIELD_NAMES[which]:
                    return True
                r, fr = e.CurrentBoundingRectangle, f.CurrentBoundingRectangle
                if r.left <= fr.left <= r.right and r.top <= fr.top <= r.bottom:
                    return True                                  # the cursor is in a box inside the line
            except Exception:
                continue
        return False

    def value(self, which):
        e = self.field(which)
        if e is None:
            return ""
        try:
            from comtypes.gen import UIAutomationClient as UIA
            try:
                t = e.GetCurrentPattern(UIA.UIA_TextPatternId).QueryInterface(UIA.IUIAutomationTextPattern).DocumentRange.GetText(-1)
                if t is not None and (t.strip() or which == "body"):
                    t = t.replace("\r\n", "\n").replace("\r", "\n").strip()
                    return "" if t.lower() in FIELD_NAMES[which] or t.lower() == (e.CurrentName or "").lower() else t      # the empty box's own hint
            except Exception:
                pass
            return str(e.GetCurrentPropertyValue(30045) or "").strip()
        except Exception:
            return ""

    def chips(self, which="to", expand=True):
        """The recipients shown as chips on the To (or Cc, Bcc) line: their names as the page shows them. Gmail folds the
        lines into one summary when the cursor is elsewhere, so the line is opened first when nothing shows."""
        out = self._chips(which)
        if out or not expand:
            return out
        import time
        if self.field("to") is None and self.open_recipients():
            fresh = Compose.find(self.hwnd)
            if fresh:
                self.els, self.body_rect = fresh.els, fresh.body_rect
            if which != "to" and self.field(which) is None:
                return self._chips(which)                       # opened: no such line means nobody on it
        if self.focus(which):
            time.sleep(0.4)
            fresh = Compose.find(self.hwnd)
            if fresh:
                self.els, self.body_rect = fresh.els, fresh.body_rect
            return self._chips(which)
        return out

    def open_recipients(self):
        """The folded recipients line (plain text just above Subject, like "RandoTechNerd (gmail.com)"): a click on that
        exact text opens the To, Cc and Bcc lines again."""
        try:
            from comtypes.gen import UIAutomationClient as UIA
            import time, hands
            subj = self.field("subject")
            if subj is None:
                return False
            sr = subj.CurrentBoundingRectangle
            found = self.root.FindAll(UIA.TreeScope_Descendants, self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_TextControlTypeId))
            for i in range(found.Length):
                e = found.GetElement(i)
                try:
                    rr = e.CurrentBoundingRectangle; nm = (e.CurrentName or "").strip()
                    if nm and abs(rr.left - sr.left) < 40 and 0 < sr.top - rr.top < 120:
                        hands.glide_to(rr.left + 20, (rr.top + rr.bottom) // 2, 0.1); hands.click(); time.sleep(0.5); return True
                except Exception:
                    continue
        except Exception:
            pass
        return False

    def _chips(self, which):
        e = self.field(which)
        if e is None:
            return []
        try:
            from comtypes.gen import UIAutomationClient as UIA
            if e.CurrentControlType == UIA.UIA_GroupControlTypeId:          # Outlook: each recipient is a group inside the line
                kids = e.FindAll(UIA.TreeScope_Descendants, self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_GroupControlTypeId))
                return [k.CurrentName for k in (kids.GetElement(i) for i in range(kids.Length)) if (k.CurrentName or "").strip() and k.CurrentName.strip().lower() != which]
        except Exception:
            pass
        try:
            from comtypes.gen import UIAutomationClient as UIA
            r = e.CurrentBoundingRectangle; top, bottom = r.top - 20, r.bottom + 20
            items = self.root.FindAll(UIA.TreeScope_Descendants, self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_ListItemControlTypeId))
            out = []
            for i in range(items.Length):
                it = items.GetElement(i)
                try:
                    rr = it.CurrentBoundingRectangle
                    if self.body_rect[0] - 80 <= rr.left <= self.body_rect[2] and self.CHIP in str(it.GetCurrentPropertyValue(30159) or "").lower():
                        cy = (rr.top + rr.bottom) // 2
                        lines = [(x[2][3] - cy, x[1]) for x in self.els if x[1].endswith("recipients") and x[2][3] - cy >= -6]
                        if lines and min(lines)[1].startswith(which + " "):          # a chip belongs to the nearest line at or below it
                            out.append(it.CurrentName)
                except Exception:
                    continue
            return out
        except Exception:
            return []

    def button(self, *names, exact=False):
        """A button of this message (Send, Attach files, Discard draft, Add Cc recipients) to press without the mouse."""
        try:
            from comtypes.gen import UIAutomationClient as UIA
            cond = self.uia.CreateOrCondition(self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_ButtonControlTypeId),
                                              self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_HyperlinkControlTypeId))
            found = self.root.FindAll(UIA.TreeScope_Descendants, cond); best = None
            for i in range(found.Length):
                b = found.GetElement(i)
                try:
                    nm = (b.CurrentName or "").lower(); rr = b.CurrentBoundingRectangle
                    if any((nm == n) if exact else nm.startswith(n) for n in names) and self.body_rect[0] - 120 <= rr.left <= self.body_rect[2] + 40:
                        if best is None or abs(rr.left - self.body_rect[0]) < abs(best[1] - self.body_rect[0]):
                            best = (b, rr.left)
                except Exception:
                    continue
            return best and best[0]
        except Exception:
            return None

    @staticmethod
    def press(el):
        from comtypes.gen import UIAutomationClient as UIA
        try:
            el.GetCurrentPattern(UIA.UIA_InvokePatternId).QueryInterface(UIA.IUIAutomationInvokePattern).Invoke(); return True
        except Exception:
            try:
                el.GetCurrentPattern(UIA.UIA_LegacyIAccessiblePatternId).QueryInterface(UIA.IUIAutomationLegacyIAccessiblePattern).DoDefaultAction(); return True
            except Exception:
                return False


def find_file(what, roots):
    """A path said aloud or a file's name: the path when it exists, else the newest file whose name has those words."""
    import os
    w = what.strip().strip("\"'")
    if os.path.isfile(w):
        return w
    words = [x for x in re.split(r"[\s_.-]+", w.lower()) if x and x not in ("the", "file", "called", "named", "my")]
    best = None
    for root in roots:
        try:
            for name in os.listdir(root):
                p = os.path.join(root, name)
                if os.path.isfile(p) and all(x in name.lower() for x in words):
                    if best is None or os.path.getmtime(p) > os.path.getmtime(best):
                        best = p
        except Exception:
            continue
    return best


def suggestion_for(c, which, addr):
    """Is there a suggestion right under the field that shows exactly this address? (Then Enter picks the same one.)"""
    if hasattr(c, "suggests"):                         # a Mac (platforms/mac/mailbox.py)
        return c.suggests(which, addr)
    try:
        from comtypes.gen import UIAutomationClient as UIA
        f = c.field(which); r = f.CurrentBoundingRectangle
        found = c.root.FindAll(UIA.TreeScope_Descendants, c.uia.CreateTrueCondition())
        for i in range(found.Length):
            e = found.GetElement(i)
            try:
                rr = e.CurrentBoundingRectangle
                if r.bottom - 10 <= rr.top <= r.bottom + 260 and rr.left >= r.left - 40 and addr.lower() in (e.CurrentName or "").lower() \
                        and e.CurrentControlType != UIA.UIA_ComboBoxControlTypeId:
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False
