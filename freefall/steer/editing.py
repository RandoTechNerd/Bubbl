"""Steerer: changing text in place. The focused box, a whole document, and YouTube comments."""
import re
import time
import hands
import screen
import clips
import textmove
import seek
import edits
import youtube


class EditingMixin:
    """Steerer: changing text in place. The focused box, a whole document, and YouTube comments."""

    def edit_box(self, p, command, hwnd, title):
        """"Delete the last word", "select the second sentence", "replace cactus with succulent", "move this sentence to the
        end", "new paragraph", "never mind": done on the focused text box by rules (edits.py). Changes are made by selecting
        the one stretch that differs and pasting over it, then read back; a wrong result is undone."""
        kind, m = edits.parse(p)
        if not kind:
            return False
        if kind == "soft_undo":
            last = getattr(self, "last_edit", None)
            if not last or time.monotonic() - last[0] > 120 or screen.foreground_window() != last[1]:
                return False                                   # "never mind" with no edit of ours just before: someone else's
            print(f"\n> {command}   (undo my last edit)")
            if not self.args.dry_run:
                screen.activate(last[1]); time.sleep(0.15); hands.press("ctrl+z"); self.acted = True
            self.last_edit = None; self.say("Undone.", "happy"); return True
        if self.args.dry_run and not re.search(r"notepad|textedit|wordpad|\.txt|\.md|compose|new message|reply", title, re.I):
            return False
        box = edits.Box.focused() if not self.args.dry_run else None
        if box is None and not self.args.dry_run:
            if kind == "keys" or not re.search(r"notepad|textedit|wordpad|\.txt|\.md", title, re.I):
                return False                                   # no text box has the keyboard: the usual handling decides
            screen.activate(hwnd); time.sleep(0.2); box = edits.Box.focused()
            if box is None:
                return False
        if kind == "keys" and m[0] == ["delete"] and (self.args.dry_run or not box.selected()):
            return False                                       # "delete that" with nothing selected: about something else
        print(f"\n> {command}   (edit: {kind} in {title[:40]!r})")
        if self.args.dry_run:
            return True
        if kind == "keys":
            keys, words = m
            for k in keys:
                hands.press(k); time.sleep(0.05)
            self.acted = True
            if keys[-1] in ("ctrl+z", "ctrl+y"):
                self.last_edit = None
            self.say(words, "happy"); return True
        text = box.text(); caret = box.caret()
        if kind in ("replace", "case") and not re.search(r"(?<![\w])" + re.escape((m.group("old") if kind == "replace" else m.group("lit")).strip()) + r"(?![\w])", text, re.I):
            return False                                       # not a word in this box: some other "change X to Y"
        if not text.strip():
            self.say("This box is empty, so there's nothing to change yet.", "heard"); return True
        plan = edits.plan(text, kind, m, caret)
        if plan.get("error"):
            self.say(plan["error"], "sad"); return True
        if plan.get("copy") is not None:
            hands._clip_set(hands.CF_TEXT, plan["copy"].replace("\r\n", "\n").replace("\n", "\r\n"), private=False)
            try:
                clips.remember(plan["copy"], source=title) if hasattr(clips, "remember") else None
            except Exception:
                pass
        if "text" not in plan:                                 # select / copy: only a selection
            ok = box.select(*plan["select"])
            self.acted = True
            self.say(plan["say"] + ("" if ok or plan.get("copy") is not None else " I couldn't highlight it in this app, though."), "happy" if ok or plan.get("copy") else "sad")
            return True
        ok = self.patch_box(box, text, plan["text"])
        if not ok:
            ok = self.patch_box(box, box.text(), plan["text"])  # once more, from what the box holds now
        if not ok and not screen.is_browser(hwnd) and not re.search(r"word|outlook|mail", title, re.I):
            ok = self.replace_box(box, plan["text"])           # plain text only (Notepad): the whole box in one paste, checked. Never
                                                               # in an email or a web box, where it would lose the formatting
        self.acted = True
        if ok:
            self.last_edit = (time.monotonic(), screen.foreground_window())
            self.say(plan["say"] + " Say never mind to take it back.", "happy")
        else:
            self.say("I couldn't make that change cleanly in this box, so I left it as it was.", "sad")
        return True

    def patch_box(self, box, text, new):
        """Select only the stretch that changes and paste over it (or delete it); read back; Ctrl+Z if it came out wrong."""
        flat = lambda t: re.sub(r"\s+", " ", t or "").strip()
        a, b, put = edits.diff(text, new)
        if not box.select(a, b):
            return False
        ok = hands.paste_text(put) if put else (hands.press("delete") or True)
        time.sleep(0.25)
        if ok and flat(box.text()) == flat(new):
            return True
        hands.press("ctrl+z"); time.sleep(0.2)
        return False

    def replace_box(self, box, new):
        flat = lambda t: re.sub(r"\s+", " ", t or "").strip()
        hands.press("ctrl+a"); time.sleep(0.1)
        if not hands.paste_text(new):
            return False
        time.sleep(0.3)
        if flat(box.text()) == flat(new):
            return True
        hands.press("ctrl+z"); time.sleep(0.2); return False

    def replace_doc(self, hwnd, new):
        """Put new words in place of the whole document in one paste, then read it back. A wrong result is undone."""
        flat = lambda t: re.sub(r"\s+", " ", (t or "")).strip()
        for attempt in range(2):
            screen.activate(hwnd); time.sleep(0.25)
            hands.press("ctrl+a"); time.sleep(0.12)
            if not hands.paste_text(new.rstrip("\n") + ("\n" if new.endswith("\n") else "")):
                return False
            time.sleep(0.4)
            if flat(textmove.uia_text(hwnd)) == flat(new):
                return True
            hands.press("ctrl+z"); time.sleep(0.3)                            # not what was meant: take it back and try once more
        return False

    def yt_comments(self, hwnd, p, command):
        """Comments read straight off the YouTube page: go to them, read them, copy or paste one, sort them."""
        print(f"\n> {command}   (YouTube comments)")
        if self.args.dry_run:
            return True
        screen.activate(hwnd); self.forced = hwnd; time.sleep(0.2)
        m = youtube.SORT.match(p)
        if m:
            how = (m.group("how") or m.group("how2") or "").lower(); want = "newest" if how in ("newest", "latest", "new") else "top"
            for name in ("sort comments", want):
                els = screen.read(hwnd); el = next((e for e in els if e["name"].lower().startswith(name)), None)
                if not el:
                    self.go_to_comments(hwnd); els = screen.read(hwnd); el = next((e for e in els if e["name"].lower().startswith(name)), None)
                if not el and name == "sort comments":
                    try:                                       # the comments loaded, but the menu is off the screen: bring "Sort by" into view
                        seek.seek(hwnd, "Sort by", self.stopped, limit=15); time.sleep(0.4)
                    except Exception:
                        pass
                    els = screen.read(hwnd); el = next((e for e in els if e["name"].lower().startswith(name)), None)
                if not el:
                    self.say("I can't find the sort menu. Say go to the comments first.", "sad"); return True
                self.execute({"do": "click", "id": el["id"]}, els); time.sleep(0.8)
            self.acted = True; self.say(f"Comments sorted by {want}.", "happy"); return True
        items = self.go_to_comments(hwnd)
        if not items:
            self.say("I can't find any comments on this video. It may have them turned off.", "sad"); return True
        if youtube.COMMENTS.match(p):
            self.acted = True
            self.say(f"Here are the comments. The first is from {items[0]['author'].lstrip('@')}. Say read the comments, or copy the second comment.", "happy"); return True
        if youtube.READ.match(p):
            self.acted = True
            self.say(" ".join(f"{c['author'].lstrip('@')} said: {c['text'][:200]}" for c in items[:3]), "heard"); return True
        m = youtube.PICK.match(p)
        self.expand_comments(hwnd); items = youtube.comments(self.page_text(hwnd)) or items
        c = youtube.pick(items, m)
        if not c and (m.group("who") or m.group("who2")) and "top is selected" in self.page_text(hwnd).lower() and not getattr(self, "_yt_resorted", False):
            # YouTube's Top sort shows only "featured" comments (2 of 10 on 2026-12-18): someone else's comment is only there
            # sorted by Newest. That, not loading, is why a fresh window seemed to have just two.
            self._yt_resorted = True
            try:
                said_before = getattr(self, "last_said", "")
                self.yt_comments(hwnd, "sort the comments by newest", "sort the comments by newest"); time.sleep(1.5)
                self.last_said = said_before
                self.expand_comments(hwnd); items = youtube.comments(self.page_text(hwnd)) or items; c = youtube.pick(items, m)
            finally:
                self._yt_resorted = False
        for _ in range(4):                                   # only a few comments load at first: scroll on for more before giving up
            if c or not (m.group("who") or m.group("who2") or m.group("ord") or m.group("num")):
                break
            l, t, r, b = screen._window_rect(hwnd); hands.glide_to((l + r) // 2, (t + b) // 2, 0.1); hands.scroll(-10); time.sleep(1.2)
            items = youtube.comments(self.page_text(hwnd)) or items; c = youtube.pick(items, m)
        if not c and (m.group("who") or m.group("who2")):
            first = re.sub(r"^@", "", (m.group("who") or m.group("who2")).strip().split()[0])
            if len(first) >= 3:                                # let the page-search scroller hunt for the name: it waits for lazy loading
                try:
                    ok, _, _ = seek.seek(hwnd, first, self.stopped, limit=25)
                    if ok:
                        time.sleep(0.6); items = youtube.comments(self.page_text(hwnd)) or items; c = youtube.pick(items, m)
                except Exception:
                    pass
        if not c and (m.group("who") or m.group("who2")) and not getattr(self, "_yt_resorted", False):
            self._yt_resorted = True                          # top comments can leave one out: newest first shows them all
            try:
                said_before = getattr(self, "last_said", "")
                screen.activate(hwnd); hands.press("home"); time.sleep(1.0); self.go_to_comments(hwnd)       # back to the comments (scrolling on went past them)
                self.yt_comments(hwnd, "sort the comments by newest", "sort the comments by newest"); time.sleep(1.5)
                self.last_said = said_before
                items = youtube.comments(self.page_text(hwnd)) or items; c = youtube.pick(items, m)
            finally:
                self._yt_resorted = False
        if not c:
            who = m.group("who") or m.group("who2")
            names = ", ".join(dict.fromkeys(x["author"].lstrip("@") for x in items[:8]))
            self.say((f"I can't see a comment by {who}." if who else "There aren't that many comments showing.") + f" I can see comments from {names}.", "sad"); return True
        verb = m.group("verb").lower()
        if verb in ("find", "show me"):
            ok, secs, why = seek.seek(hwnd, c["author"], self.stopped)
            print(f"   (seek: {'found' if ok else 'not found'} in {secs:.1f} s)")
            self.acted = True; self.say((f"Here: {c['author'].lstrip('@')} said: {c['text']}") if ok else (why or "I couldn't get it into view."), "heard" if ok else "sad"); return True
        if verb == "read":
            self.acted = True; self.say(f"{c['author'].lstrip('@')} said: {c['text']}", "heard"); return True
        textmove.keep(c["text"], f"YouTube comment by {c['author']}"); textmove.to_clipboard(c["text"])
        if m.group("target"):
            tgt = textmove.resolve(m.group("target"))
            problem = textmove.deliver(self, tgt, c["text"], bool(m.group("new"))) if tgt else f"I don't know where {m.group('target')} is."
            self.acted = True; self.say(problem or f"Copied {c['author'].lstrip('@')}'s comment and pasted it into {m.group('target')}.", "sad" if problem else "happy"); return True
        self.acted = True
        self.say(f"Copied {c['author'].lstrip('@')}'s comment, {len(c['text'].split())} words. Say paste it, or paste it into a new notepad.", "happy"); return True

    def go_to_comments(self, hwnd, tries=10):
        """Scroll a YouTube video page until its comments have loaded (they only load once scrolled to). Their list, or []."""
        items = youtube.comments(self.page_text(hwnd))
        if items:
            return items
        l, t, r, b = screen._window_rect(hwnd); hands.glide_to((l + r) // 2, (t + b) // 2, 0.1)
        for _ in range(tries):
            hands.scroll(-8); time.sleep(0.9)
            items = youtube.comments(self.page_text(hwnd))
            if items:
                return items
        return []

    def expand_comments(self, hwnd):
        """Press each comment's Read more, so a long comment is copied whole."""
        try:
            els = screen.read(hwnd); heads = [e for e in els if e["name"].lower().startswith("sort comments")]
            below = heads[0]["rect"][1] if heads else 0
            for e in [e for e in els if e["role"] == "button" and e["name"].strip().lower() == "read more" and e["rect"][1] > below][:12]:
                l, t, r, b = e["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.05); hands.click(); time.sleep(0.25)
            time.sleep(0.4)
        except Exception as ex:
            print(f"   (read more: {ex})")
