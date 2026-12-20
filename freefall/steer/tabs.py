"""Steerer: browser tabs by voice, no AI (tabs.py reads and matches; this acts). Every step stays in the browser window
that was in front when it was said, and nothing is done once that has changed or the request is old."""
import time
import screen
import tabs
import zoomer
import freefall as ff


class TabsMixin:
    def tab_intent(self, p, command, hwnd, title):
        """True when it was a tab request (done, asked about, or refused with a reason); False to let others have it."""
        if not hwnd or not screen.is_browser(hwnd):
            return False
        kind = None
        m = tabs.CLOSE_POS.match(p) or tabs.SWITCH_POS.match(p)
        if tabs.LIST.match(p): kind = "list"
        elif tabs.CLOSE_OTHERS.match(p): kind = "others"
        elif tabs.CLOSE_RIGHT.match(p): kind = "right"
        elif tabs.CLOSE_POS.match(p): kind = "close_pos"
        elif tabs.SWITCH_POS.match(p): return False          # "go to tab 2" / "the last tab": the browser's own keys (Ctrl+2, Ctrl+9) already do it
        named_close = tabs.CLOSE_NAMED.match(p); named_switch = tabs.SWITCH_NAMED.match(p)
        if kind is None and not (named_close or named_switch):
            return False
        try:
            elements = screen.read(hwnd)
        except Exception:
            elements = []
        strip = tabs.strip_of(elements)
        if not strip:
            return False if kind is None else self._tab_say("I can't read this browser's tabs.")
        if kind is None:
            what = (named_close.group("what") if named_close else (named_switch.group("what") or named_switch.group("what2"))).strip()
            hits = tabs.matches(strip, what)
            if not hits:
                return False                                             # not a tab name: "close notepad", "go to gmail.com" go on as before
            kind = "close_named" if named_close else "switch_named"
        sel = tabs.selected(strip, title)
        if kind == "list":
            print(f"\n> {command}   (tabs: {len(strip)})")
            listing = "; ".join(f"{i + 1} {t['title'][:38]}" for i, t in enumerate(strip))
            return self._tab_say(f"{len(strip)} tab{'s' if len(strip) != 1 else ''}: {listing}.", "happy")
        if tabs.OFF_LIMITS.search(title or ""):
            return self._tab_say("I leave the browser's own settings and profile pages alone.")
        why = self._tab_window_changed(hwnd)
        if why:
            return self._tab_say(why)
        if kind in ("close_pos", "switch_pos"):
            n = tabs.position(m)
            if n == -1: n = len(strip)
            if not 1 <= n <= len(strip):
                return self._tab_say(f"There are only {len(strip)} tabs.")
            return self._tab_do("close" if kind == "close_pos" else "switch", [n - 1], strip, elements, command, hwnd)
        if kind in ("close_named", "switch_named"):
            return self._tab_do("close" if kind == "close_named" else "switch", hits, strip, elements, command, hwnd)
        # several at once: always a yes or no first, naming how many
        if sel is None:
            return self._tab_say("I can't tell which tab is the current one, so I left them all.")
        doomed = [i for i in range(len(strip)) if i != sel] if kind == "others" else list(range(sel + 1, len(strip)))
        if not doomed:
            return self._tab_say("There are no other tabs to close." if kind == "others" else "There are no tabs to the right.")
        print(f"\n> {command}   ({kind}: {len(doomed)} tabs)")
        if self.args.dry_run:
            return True
        if not self.confirm(f"Close {len(doomed)} {'other ' if kind == 'others' else ''}tab{'s' if len(doomed) != 1 else ''}{' to the right' if kind == 'right' else ''}"):
            return self._tab_say("Okay, I left them.")
        gone = 0
        for _ in range(len(doomed)):
            if self._tab_window_changed(hwnd, fresh=True):
                break
            els = screen._read(hwnd, False); st = tabs.strip_of(els); cur = tabs.selected(st, screen.window_title(hwnd))
            if cur is None: break
            left = [i for i in range(len(st)) if (i != cur if kind == "others" else i > cur)]
            if not left: break
            i = left[-1]                                                  # from the right, so the rest stay where they are
            if not st[i]["close"]: break
            print(f"   -> closing tab {st[i]['title'][:60]!r}")
            if self.execute({"do": "click", "id": st[i]["close"]["id"], "risky": False}, els).startswith(("cancelled", "failed")): break
            gone += 1; time.sleep(0.25)
        return self._tab_say(f"Closed {gone} tab{'s' if gone != 1 else ''}." if gone else "I didn't close any.", "happy" if gone else "heard")

    def _tab_do(self, what, hits, strip, elements, command, hwnd):
        if len(hits) > 1:
            # Two tabs both called Docs: numbered on screen, and it asks. Never a silent pick.
            print(f"\n> {command}   ({len(hits)} tabs match: asking which)")
            targets = [(strip[i]["close"] if what == "close" else strip[i]["tab"]) for i in hits]
            if any(t is None for t in targets):
                return self._tab_say("I can't find those tabs' close buttons.")
            if not self.args.dry_run:
                zoomer.spot([{"rect": strip[i]["tab"]["rect"], "text": strip[i]["title"][:32], "n": k + 1} for k, i in enumerate(hits)], ttl=30)
            self.which = (time.monotonic(), targets, elements, hwnd)
            return self._tab_say(f"Which one, {', '.join(str(k + 1) for k in range(len(hits) - 1))} or {len(hits)}?")
        t = strip[hits[0]]
        if what == "close":
            if not t["close"]:
                return self._tab_say(f"I can't find the close button on {t['title'][:40]}.")
            print(f"\n> {command}   (close tab {hits[0] + 1}: {t['title'][:60]!r})")
            if ff.UNSENT.search(t["title"]) and not self.args.dry_run and not self.confirm(f"About to close the tab {t['title'][:40]}, which may lose what is in it"):
                return self._tab_say("Okay, I left it open.")
            result = self.execute({"do": "click", "id": t["close"]["id"], "risky": False}, elements)
        else:
            print(f"\n> {command}   (switch to tab {hits[0] + 1}: {t['title'][:60]!r})")
            result = self.execute({"do": "click", "id": t["tab"]["id"], "risky": False}, elements)
        if not result.startswith(("cancelled", "failed")):
            zoomer.bubble("", "happy", ttl=15)
        return True

    def _tab_window_changed(self, hwnd, fresh=False):
        """What to say when it is no longer safe to act on this browser window, or ""."""
        try:
            fg = screen.foreground_window()
        except Exception:
            return "I couldn't tell which window is in front, so I left it."
        if fg != hwnd:
            return "That window changed while I was busy, so I left the tabs alone. Say it again."
        tgt = getattr(self, "target_at_heard", None)
        if tgt and tgt[0] and tgt[0] != hwnd and getattr(self, "forced", None) != hwnd:
            return "That window changed while I was busy, so I left the tabs alone. Say it again."
        if tgt and not fresh and time.monotonic() - tgt[2] > 8.0:
            return "That took me too long, so I left the tabs alone. Say it again."
        return ""

    def _tab_say(self, text, mood="heard"):
        self.say(text, mood)
        return True
