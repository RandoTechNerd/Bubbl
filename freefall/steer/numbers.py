"""Steerer: sums of the numbers on screen and Windows Calculator, all without AI (2026-12-20)."""
import os
import re
import subprocess
import time
import edits
import hands
import numbersum
import screen
import zoomer
from platforms import P
import freefall as ff

# "open the calculator and do 45 times 12", "use the calculator to work out 3 plus 3", "on the calculator, 100 divided by 8"
CALCULATOR = re.compile(r"^(?:(?:please|can you|could you)\s+)*(?:(?:open|use|start|launch|get)\s+(?:the |windows )?calculator(?:\s+app)?(?:,?\s+and)?\s*(?:then\s+)?"
                        r"(?:to\s+)?(?:do|work out|calculate|compute|figure out|type|enter|put in|add up|find)?\s*|(?:on|in|with)\s+(?:the )?calculator,?\s+"
                        r"(?:do|work out|calculate|compute|figure out)?\s*|(?:do|work out|calculate|compute|figure out)\s+(?P<expr2>.+?)\s+(?:on|in|with)\s+(?:the )?calculator$)"
                        r"(?P<expr>.*?)[\s.!?]*$", re.I)
TYPE_RESULT = re.compile(r"^(?:type|put|paste|enter|write)\s+(?:it|that|the (?:total|answer|result|number|sum|average))(?:\s+(?:here|in|there|in here))?[\s.!?]*$", re.I)


class NumbersMixin:
    """Steerer: "add up the numbers in this line", "average these", "open the calculator and do 45 times 12"."""

    def sum_on_screen(self, req, command):
        """The numbers in the selection, the caret's line or paragraph, a column of a text table, or all the text in front;
        added (or averaged, counted...) with the working shown. Nothing is typed unless asked ("type it")."""
        text, sel, caret = "", "", None
        box = edits.Box.focused()
        if box is not None:
            try:
                text, sel, caret = box.text() or "", box.selected() or "", box.caret()
            except Exception:
                pass
        if not text.strip():
            text = screen.focused_text(200000) or ""
        if not text.strip():
            hwnd = self.window()
            try:
                text = "\n".join(e.get("name") or "" for e in (screen.read(hwnd, rich=True) if hwnd else []) if e.get("role") in ("text", "ocr", "edit", "document"))
            except Exception:
                text = ""
        part, which = numbersum.pick(text, caret, req["scope"], sel)
        vals, skipped = numbersum.numbers(part)
        value, line, say = numbersum.work(req, vals, skipped)
        print(f"\n> {command}   (numbers on screen: {req['op']} of {which}: {line[:160]})")
        self.last_number = (value, time.monotonic()) if value is not None else None
        if value is None:
            self.say(say, "sad"); return
        try:
            zoomer.answer(f"Numbers in {which}", line, f"On this {P.computer}", "", "", ttl=45)
        except Exception:
            pass
        self.say(say + " Say type it to put it here.", "happy")

    def type_result(self, command):
        """"type it": the last answer, typed at the cursor. Only when asked, and only for a minute or two after the answer."""
        last = getattr(self, "last_number", None)
        if not last or time.monotonic() - last[1] > 120:
            return False
        print(f"\n> {command}   (type the answer: {numbersum.fmt(last[0])})")
        hands.type_text(numbersum.fmt(last[0]).replace(",", ""))
        self.say("Typed.", "happy")
        return True

    def on_calculator(self, expr, command):
        """Windows Calculator, opened, the sum entered with keys, and the result read back from its display."""
        import common
        keys = common.calc_keys(expr)
        value = common.calc(expr)
        if keys is None or value is None:
            self.say("I couldn't make that into a sum for the calculator. Try: open the calculator and do 45 times 12.", "sad"); return
        print(f"\n> {command}   (calculator: {keys})")
        if self.args.dry_run:
            self.say(f"I'd open the calculator and enter {keys}. It's {common.fmt(value)}.", "heard"); return
        hwnd = self._calculator()
        if not hwnd:
            self.say(f"I couldn't open the calculator. {common.cap(expr.strip())} is {common.fmt(value)}.", "sad"); return
        screen.activate(hwnd); time.sleep(0.25)
        if screen.foreground_window() != hwnd:
            self.say(f"The calculator didn't come to the front, so I didn't type into it. It's {common.fmt(value)}.", "sad"); return
        hands.press("escape"); time.sleep(0.05)
        for ch in keys:
            hands.type_text(ch); time.sleep(0.03)
        hands.press("enter"); time.sleep(0.4)
        shown = self._calculator_display(hwnd)
        got = shown if shown is not None else common.fmt(value)
        line = f"{common.pretty(expr)} = {got}" + ("" if shown is not None else " (worked out here; I couldn't read the calculator)")
        try:
            zoomer.answer("Calculator", line, "Calculator" if shown is not None else f"On this {P.computer}", "", "", ttl=30)
        except Exception:
            pass
        self.last_number = (float(str(got).replace(",", "")), time.monotonic()) if re.fullmatch(r"-?[\d,]*\.?\d+", str(got)) else None
        self.say(f"{got}.", "happy")

    def _calculator(self):
        h = screen.find_window("Calculator")
        if h:
            return h
        try:
            if P.name == "win": subprocess.Popen(["calc.exe"], creationflags=0x08000000)
            else: os.startfile("calc.exe")                         # a Mac's own Calculator (platforms/mac/opener.py)
        except OSError:
            return None
        for _ in range(40):
            time.sleep(0.15)
            h = screen.find_window("Calculator")
            if h:
                return h
        return None

    def _calculator_display(self, hwnd):
        """What the calculator shows: its display is named "Display is 540" for screen readers. A Mac's has no name: its
        numbers are plain text, the answer under the sum."""
        if P.name != "win":
            for _ in range(6):
                shown = [re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\s]", "", e.get("name") or "") for e in screen.read(hwnd, rich=True) if e.get("role") in ("text", "ocr")]
                shown = [t.replace("\u2212", "-") for t in shown if re.fullmatch(r"[-\u2212]?[\d,]*\.?\d+(?:e[+-]?\d+)?", t, re.I)]
                if shown: return shown[-1]
                time.sleep(0.2)
            return None
        for _ in range(6):
            try:
                for e in screen.read(hwnd):
                    m = re.match(r"^display is\s+(.+)$", (e.get("name") or "").strip(), re.I)
                    if m:
                        return m.group(1).strip().replace("‭", "").replace("‬", "")
            except Exception:
                pass
            time.sleep(0.2)
        return None
