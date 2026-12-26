"""The email being written in a window, on macOS, through Accessibility. It answers as mailfields.Compose does on Windows
(fields by name, focused directly, read back), so filling out, reading back and sending an email are the same code on both.

Each element is given the few names steer/mail.py reads off a Windows one: CurrentName, CurrentBoundingRectangle, SetFocus.
"""
import re
import time
import types

import ApplicationServices as AX

from platforms.mac import ax as _ax
from platforms.mac import textbox as _tb
from platforms.mac import windows as _w

NOT_PEOPLE = re.compile(r"^(?:to|cc|bcc|from|subject|recipients?|add .*|remove .*|delete .*|show .*|hide .*|expand.*|collapse.*|contacts?|press delete.*|\W*)$|recipients$", re.I)


class El:
    def __init__(self, el, a):
        self.el, self.a = el, a
        self.role = a.get("AXRole") or ""
        self.name = (_ax._name(a, "edit" if self.role in _tb.EDITABLE else "button") or _ax._words(a)).strip()
        self.rect = _ax._rect(a) or (0, 0, 0, 0)

    CurrentName = property(lambda self: self.name)
    CurrentBoundingRectangle = property(lambda self: types.SimpleNamespace(left=self.rect[0], top=self.rect[1], right=self.rect[2], bottom=self.rect[3]))

    def SetFocus(self):
        AX.AXUIElementSetAttributeValue(self.el, "AXFocused", True)


class MacCompose:
    def __init__(self, hwnd, names):
        self.hwnd, self.names, self.els, self.body_rect = hwnd, names, [], (0, 0, 0, 0)

    @classmethod
    def find(cls, hwnd, names):
        """names is mailfields.FIELD_NAMES. None when no message is being written in this window."""
        c = cls(hwnd, names)
        return c if c._look() else None

    def _look(self):
        root = _tb._web_area(self.hwnd) or _w.ax_window(self.hwnd)
        if root is None:
            return False
        every, stack, n, end = [], [root], 0, time.monotonic() + 3.0
        while stack and n < 6000 and time.monotonic() < end:
            el = stack.pop(); n += 1
            a = _ax._many(el)
            if not a or _tb._secret(a):
                continue
            e = El(el, a)
            if e.name and e.rect[2] > e.rect[0]:
                every.append(e)
            stack.extend(reversed(list(a.get("AXChildren") or [])))
        fields = [e for e in every if e.role in _tb.EDITABLE]
        low = lambda e: e.name.lower().rstrip(":")
        bodies = [e for e in fields if low(e).startswith(self.names["body"][:1]) or low(e) in ("message", "body", "page 1 content")]
        subjects = [e for e in fields if low(e) in self.names["subject"]]
        if not bodies or not subjects:                          # a reply box, a chat's "Message" box: no subject line means it is not an email
            bodies = [e for e in bodies if low(e).startswith("message body")]
        if not bodies:
            return False
        body = max(bodies, key=lambda e: e.rect[0])             # Gmail opens a new message on the right
        l, r = body.rect[0] - 80, body.rect[2] + 80
        self.body_rect = body.rect; self.near = [e for e in every if e.rect[0] >= l and e.rect[2] <= r]
        self.els = [e for e in self.near if e.role in _tb.EDITABLE]
        return True

    def field(self, which):
        for n in self.names[which]:
            hit = [e for e in self.els if e.name.lower().rstrip(":") == n or (len(n) > 3 and e.name.lower().startswith(n))]
            if hit:
                return hit[0]
        return None

    def focus(self, which):
        for attempt in range(4):
            if attempt:
                time.sleep(0.3); self._look()
            e = self.field(which)
            if e is None:
                continue
            e.SetFocus(); time.sleep(0.08)
            f = _ax._focused(); a = _ax._many(f) if f is not None else None
            r = _ax._rect(a) if a else None
            if r and e.rect[0] - 2 <= r[0] <= e.rect[2] and e.rect[1] - 2 <= r[1] <= e.rect[3] and a.get("AXRole") in _tb.EDITABLE:
                return True
        return False

    def focused_line(self):
        """Which recipient line the keyboard is in: "to", "cc", "bcc", or None."""
        f = _ax._focused(); a = _ax._many(f) if f is not None else None
        n = _ax._name(a, "edit").lower() if a else ""
        return next((k for k in ("to", "cc", "bcc") if n.startswith(k + " recipients") or n.rstrip(":") == k), None)

    def value(self, which):
        e = self.field(which)
        if e is None:
            return ""
        a = _ax._many(e.el) or {}
        t = _tb._whole(e.el, a).replace("\r\n", "\n").replace("\r", "\n").strip()
        if which == "body" and not t:
            t = _tb._page_text(e.el, 200000, seconds=1.0).strip()
        return "" if t.lower() in self.names[which] or t.lower() == e.name.lower() else t      # the empty box's own hint

    def _line(self, which):
        """The names shown on a recipient line."""
        f = self.field(which)
        if f is None:
            return []
        l, t, r, b = f.rect; out = []
        for e in self.near:
            cy = (e.rect[1] + e.rect[3]) / 2
            if e.role in _tb.EDITABLE or not (t - 6 <= cy <= b + 6) or e.rect[3] - e.rect[1] > 60 or NOT_PEOPLE.search(e.name):
                continue
            if e.name not in out:
                out.append(e.name)
        return [n for n in out if not any(n != o and n.casefold() in o.casefold() for o in out)]     # a chip and the words inside it

    def chips(self, which="to", expand=True):
        out = self._line(which)
        if out or not expand:
            return out
        if self.field("to") is None and self.open_recipients():
            self._look()
        return self._line(which)

    def open_recipients(self):
        """Gmail folds To, Cc and Bcc into one line of names above Subject. A click on it opens them again."""
        import hands
        s = self.field("subject")
        if s is None:
            return False
        up = [e for e in self.near if e.role not in _tb.EDITABLE and abs(e.rect[0] - s.rect[0]) < 40 and 0 < s.rect[1] - e.rect[1] < 120]
        if not up:
            return False
        e = max(up, key=lambda e: e.rect[1])
        hands.glide_to(e.rect[0] + 20, (e.rect[1] + e.rect[3]) // 2, 0.1); hands.click(); time.sleep(0.5)
        return True

    def button(self, *names, exact=False):
        best = None
        for e in self.near:
            nm = e.name.lower()
            if e.role in ("AXButton", "AXMenuButton", "AXLink") and any((nm == n) if exact else nm.startswith(n) for n in names):
                if best is None or abs(e.rect[0] - self.body_rect[0]) < abs(best.rect[0] - self.body_rect[0]):
                    best = e
        return best

    @staticmethod
    def press(e):
        return AX.AXUIElementPerformAction(e.el, "AXPress") == 0

    def suggests(self, which, addr):
        """Is there a suggestion right under the line that shows exactly this address?"""
        f = self.field(which)
        if f is None:
            return False
        l, t, r, b = f.rect
        return any(e.role not in _tb.EDITABLE and b - 10 <= e.rect[1] <= b + 260 and e.rect[0] >= l - 40 and e.rect[3] - e.rect[1] < 120
                   and addr.lower() in re.split(r"[\s<>(),;]+", e.name.lower()) for e in self.near)
