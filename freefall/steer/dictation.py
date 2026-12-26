"""Steerer: dictation and live typing. Words said become words typed, fixed and sent."""
import os
import re
import time
import brain
import hands
import screen
import source
import zoomer
import turbo
import edits
import freefall as ff


class DictationMixin:
    """Steerer: dictation and live typing. Words said become words typed, fixed and sent."""

    # ---- dictation: "type into Claude" and then just talk
    def start_dictation(self, hwnd, first=""):
        """Go straight to the app's message box and type whatever is said, phrase by phrase, until "send it" or "done"."""
        elements = screen.read(hwnd)
        box = screen.main_textbox(elements)
        app = screen.window_title(hwnd)[:30]
        if box is None:
            self.say(f"I can't see anywhere to type in {app}.", "sad")
            return
        if self.args.dry_run:                                  # practice mode: says where, touches nothing
            print(f"   dictating into {app}"); return
        l, t, r, b = box["rect"]
        hands.glide_to((l + r) // 2, (t + b) // 2, 0.08); hands.click(); time.sleep(0.2)
        # The bubble will lie over the place the words go, and only that: pull its edges in from any button sitting in the box
        # (attach, send, microphone), so those stay in view and usable.
        mid = (l + r) / 2.0
        for e in elements:
            el, et, er, eb = e["rect"]
            if e["role"] in ("button", "splitbutton", "combobox", "link") and e is not box and min(eb, b) - max(et, t) > 4 and er > l and el < r and (er - el) < (r - l) * 0.4:
                if (el + er) / 2.0 > mid:
                    r = min(r, el - 8)
                else:
                    l = max(l, er + 8)
        if r - l < 120:
            l, t, r, b = box["rect"]
        self.acted = True
        where = app + " " + source.where(hwnd)
        whole = tuple(box["rect"])
        try:
            orig = screen.focused_text(limit=200000)                 # what the box held before any dictation: each phrase is checked against it
        except Exception:
            orig = None
        self.dictating = {"box": whole, "orig": orig, "pending": 0, "new": True, "hwnd": hwnd, "app": app, "at": ((l + r) // 2, t - 44), "rect": (l, t, r, b), "chunks": [], "live": "", "last": time.monotonic(), "shown": "", "clean": True,
                          "careful": bool(ff.CAREFUL_PLACES.search(where)), "hold": False, "warned": False,
                          # Sending by itself only makes sense where Enter sends: a chat or prompt box, not a document or a form.
                          "chatty": bool(ff.CHAT_PLACES.search(app) or ff.CHAT_PLACES.search(box["name"]))}
        if self.dictating["careful"]:
            print("   (mail or buying: nothing is sent here without a yes)")
        if self.listener:
            self.dictating["patience"] = getattr(self.listener, "patience", 1.0)
            self.listener.patience = 0.55                      # type at the first real pause instead of waiting to be sure
        try:
            # Context for the ears: the unusual words already on this page (names, products, terms) are the ones most likely
            # to come up in what is dictated next, so the recogniser is told to expect them. All of this stays on the PC.
            page = source.behind(hwnd)
            seen = {}
            for w in re.findall(r"\b[A-Z][A-Za-z0-9]{3,}\b|\b[a-z]+[A-Z][A-Za-z]+\b", (page or {}).get("text", "")[-6000:]):
                seen[w] = seen.get(w, 0) + 1
            common = {"This", "That", "With", "From", "Your", "There", "When", "What", "Have", "Will", "They", "Then", "Here", "Just", "Also", "Send", "Done"}
            terms = [w for w, n in sorted(seen.items(), key=lambda kv: -kv[1]) if w not in common][:24]
            if terms and self.listener is not None and getattr(self.listener, "whisper", None) is not None:
                self.dictating["terms"] = "Words in this conversation: " + ", ".join(terms) + ". "
                self.listener.whisper.prompt = self.dictating["terms"]
        except Exception:
            pass
        print(f"   dictating into {app}")
        self.show_dictation(f"Listening. Just talk, and I'll put it in {app.split(' - ')[-1][:24]}.")
        if first:
            self.dictate(first)
        if self.listener is None:                              # typed commands have no voice to carry on with
            self.end_dictation()

    def send_dictation(self, auto=False):
        """Press Enter on what was dictated. In mail, or anywhere to do with buying, only after a spoken yes; and never by itself."""
        d = self.dictating
        if d["careful"]:
            if auto:
                return
            if not self.confirm(f"Send this from {d['app'].split(' - ')[-1][:24]}"):
                self.show_dictation("Not sent. Keep going, or say send it.")
                return
        before = " ".join((screen.focused_text() or "").split())
        hands.press("enter")
        if before and not d["careful"] and not self.args.dry_run:
            time.sleep(0.35)
            after = " ".join((screen.focused_text() or "").split())
            if after and after == before:           # Enter only made a new line here: take it back and press the app's Send button
                hands.press("backspace")
                if not self._click_send(d["hwnd"]):
                    self.end_dictation("Enter makes a new line here, and I couldn't find a Send button. Click Send.", "sad"); return
        self.end_dictation("Sent.", "happy")

    def _click_send(self, hwnd):
        """The app's own Send button, found by name, clicked. False if there is none."""
        try:
            els = screen.read(hwnd)
        except Exception:
            return False
        named = [e for e in els if e.get("role") == "button" and re.fullmatch(r"(?:send|send message|send prompt|submit|send now)", (e.get("name") or "").strip(), re.I)]
        if not named:
            return False
        l, t, r, b = named[-1]["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.08); hands.click()
        return True

    def send_quick(self):
        """A send phrase at the end, in a chat box: the whole message shows in the bubble for a moment, then it goes."""
        d = self.dictating
        if d is None or d["careful"] or not d["chatty"]:
            return
        whole = " ".join((screen.focused_text() or "".join(d["chunks"])).split())
        self.show_dictation(("Sending: " + whole)[-200:]); time.sleep(0.9)
        if screen.foreground_window() != d["hwnd"]:
            self.end_dictation("Not sent: you moved to another window."); return
        self.send_dictation()

    def show_dictation(self, text, mood="heard"):
        d = self.dictating
        d["shown"] = text
        self.text_until = time.monotonic() + 3600              # the bubble stays on the box and the heartbeat leaves it alone
        self.show_words()

    def show_words(self):
        """The bubble over the box shows what has been heard so far, and a short hint or status beside it."""
        d = self.dictating
        if d is not None:
            # The words go straight into the box as they are said, so the bubble has nothing to repeat: a ring round the box says
            # "this is where it is going", with the way out written beside it. The bubble only speaks for something out of the ordinary.
            routine = d["shown"].startswith(("Listening.", "Keep going"))
            zoomer.frame(d["box"], ff.DICT_HINT if routine else d["shown"][:80], ttl=25, new=d.pop("new", False), below=screen._window_rect(d["hwnd"])[3])
            zoomer.bubble("" if routine else d["shown"], "heard", ttl=25)

    def end_dictation(self, line="", mood="heard"):
        d, self.dictating = self.dictating, None
        if self.listener and d and "patience" in d:
            self.listener.patience = d["patience"]
        self.text_until = 0.0
        zoomer.spot_clear()
        zoomer.bubble_home()
        if d and d["chunks"]:
            self.typed_at, self.typed_in = time.monotonic(), d["hwnd"]; ff.mark_heard("".join(d["chunks"]), "typed")
        if line:
            self.say(line, mood)
        else:
            zoomer.bubble("", "happy", ttl=15)

    def fix_dictation(self):
        """Have the model correct what speech recognition plainly got wrong. True if it changed the text, False if it was
        fine, None if it could not be checked safely (no model, or the box holds more than what was dictated)."""
        d = self.dictating
        typed = "".join(d["chunks"]).strip()
        cfg = ff.load_settings()
        plugged = ff.other_brain(cfg, self.args); tb = turbo.lane(cfg)
        if not typed or not cfg.get("ai", True) or (not plugged and not tb and cfg.get("key_ok") is not True):
            return None
        if " ".join(screen.focused_text().split()) != " ".join(typed.split()):
            return None                                        # something else is in the box too: replacing it all would lose that
        if not plugged and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg.get("claude_key", ""))
        zoomer.bubble("Checking the wording", "thinking", ttl=30)
        fast = (cfg.get("brain_fast_model") or plugged[1]) if plugged else brain.FAST_MODEL
        brain.used = {"in": 0, "out": 0, "model": fast}
        ask = (lambda q: turbo.ask(q, max_tokens=1200, cfg=cfg)) if tb else (lambda q: brain.ask_openai(q, plugged[0], fast, plugged[2])) if plugged else None
        fixed = brain.fix_text(typed, self.header(), ask=ask)      # the turbo model, when there is one: someone is waiting to press send
        ff.add_usage(brain.used)
        d["clean"] = True
        if not fixed or " ".join(fixed.split()) == " ".join(typed.split()) or len(fixed) > len(typed) * 1.5 + 20:
            return False
        hands.press("ctrl+a"); time.sleep(0.06); hands.type_text(fixed.strip())
        d["chunks"] = [fixed.strip()]
        print(f"   fixed the wording: {fixed.strip()[:100]!r}")
        return True

    def live_type(self, text, final=False):
        """Make the box read what has been heard so far of the phrase being spoken: type what is new, and take back only
        the letters the recogniser has changed its mind about. final=True settles the phrase."""
        d = self.dictating
        if d is None:
            return
        with self.type_lock:
            if self.dictating is not d or screen.foreground_window() != d["hwnd"]:
                return
            if not final and text.strip():
                text = text.strip().rsplit(" ", 1)[0] if " " in text.strip() else ""      # the newest word is the one the recogniser most often changes: wait for the next
                if not text:
                    return
            text = edits.dictated(text, ff.spoken_marks)
            if final and text and not text.strip() and "\n" in text:
                for _ in range(text.count("\n")):
                    hands.press("enter"); time.sleep(0.03)             # "new line": the Enter key, nothing typed
                d["chunks"].append(text); d["live"] = ""
                return
            joined = not d["chunks"] or d["chunks"][-1].endswith("\n") or text.lstrip()[:1] in ",.;:!?)\u201d"
            if d["chunks"] and re.search(r"[.!?]\s*$|\n$", d["chunks"][-1]) and text.strip()[:1].islower():
                text = text.strip()[:1].upper() + text.strip()[1:]                 # a new sentence starts with a capital
            want = (("" if joined else " ") + text.strip(" ")) if text.strip() else ""
            have = d["live"]; n = 0

            while n < min(len(have), len(want)) and have[n] == want[n]:
                n += 1
            if len(have) - n > 45 and not final:
                return                                         # a big change of mind mid-phrase: leave it until the phrase is done
            for _ in range(len(have) - n):
                hands.press("backspace"); time.sleep(0.006)    # given a moment each: sent in one burst, an editor drops some and the letters after land in the wrong place
            if len(have) > n:
                time.sleep(0.05)
            if want[n:]:
                hands.type_text(want[n:])
            d["live"] = want
            if final:
                orig = d.get("orig")
                if want and orig is not None:
                    # Read the box back: an app that is busy redrawing can drop a key now and then ("as I say" came out "as  say").
                    # If what is there is not what was heard, take back this phrase alone and type it again, steadily.
                    time.sleep(0.12)
                    try:
                        shown = screen.focused_text(limit=200000)
                    except Exception:
                        shown = None
                    before = orig + "".join(d["chunks"])                # the box as it was when this phrase began: what was there, and what was dictated
                    if shown is not None and shown.startswith(before) and shown[len(before):].strip() != want.strip() and len(shown) - len(before) < len(want) + 40:
                        print(f"   (the box shows {shown[len(before):].strip()[-60:]!r}: typing that phrase again)")
                        for _ in range(len(shown) - len(before)):
                            hands.press("backspace"); time.sleep(0.006)
                        time.sleep(0.05)
                        for ch in want:
                            hands.type_text(ch); time.sleep(0.01)
                if want:
                    d["chunks"].append(want); d["clean"] = False
                d["live"] = ""
        self.show_words()

    def dictate(self, text):
        d = self.dictating
        if d is None:
            return
        d["last"] = time.monotonic()
        import voice
        raw = text
        if text == ff.AUTO_SEND:
            if d["chunks"] and not d["hold"] and screen.foreground_window() == d["hwnd"]:
                print("   (you had finished: sending)")
                self.send_dictation(auto=True)
            return
        d["warned"] = False
        rest, woke = voice.strip_wake(text)
        if woke:
            # "Hey Bubbl": dictation is over. Anything said after it is a request like any other.
            self.live_type("", final=True)
            print(f"\n> {text}   (the wake phrase: dictation off)")
            self.end_dictation("" if rest.strip(" .,!?") else "Dictation off.")
            if rest.strip(" .,!?"):
                self.handle(rest)
            return
        # "send message", "end of message", "prompt now", "Bubbl enter" at the very end: the words go in, without it, then it's sent.
        # Chat and prompt boxes only. In mail or anything with buying it is never sent this way (the yes rule stays); elsewhere
        # (Notepad) Enter is only a new line, so the phrase is dropped with a hint.
        said = text.strip(); alone = ff.DICT_SAYSEND_ALONE.match(said.rstrip(".!?,").strip()) and not ff.DICT_SEND.match(said.rstrip(".!?,").strip())
        stail = None if alone else ff.DICT_SAYSEND_TAIL.match(said)
        quick = bool(alone or stail); not_here = quick and (d["careful"] or not d["chatty"])
        if stail:
            text = stail.group(1).strip(" ,")
        elif alone:
            self.live_type("", final=True); print(f"\n> {said}")
            if not_here:
                self.show_dictation("Not sent: in mail I only send after a yes. Say send it." if d["careful"] else "That only sends in a chat box. Say send it to press Enter.")
            elif not d["chunks"]:
                self.show_dictation("Nothing typed yet.")
            else:
                self.send_quick()
            return
        text = (voice.strip_wake(text, name=True)[0] or text).strip()
        if ff.DICT_HOLD.match(text.rstrip(".!?,").strip()):
            d["hold"] = True                                   # "wait": this message is not sent until you say so
            self.show_dictation("Holding. Say send it when you're ready.")
            return
        tail = ff.DICT_TAIL.match(text)
        send_after = bool(tail)                                # ended by telling me to send: put the words in, then send
        if tail:
            text = tail.group(1).strip()
        plain = text.rstrip(".!?,").strip()
        if screen.foreground_window() != d["hwnd"]:
            print("   (you moved to another window: dictation off)")
            self.end_dictation("Dictation off.")
            return
        if any(rx.match(plain) for rx in (ff.DICT_DONE, ff.DICT_SEND, ff.DICT_FIX, ff.DICT_SCRATCH, ff.DICT_CLEAR, ff.OUR_READBACK)):
            self.live_type("", final=True)                     # it was an instruction, not words for the box: take back what was typed of it
        if ff.DICT_DONE.match(plain):
            print(f"\n> {text}")
            self.end_dictation("Left it there for you, not sent." if d["chunks"] else "")
            return
        if ff.DICT_SEND.match(plain):
            print(f"\n> {text}")
            if not d["chunks"]:
                self.show_dictation("Nothing typed yet.")
                return
            self.send_dictation()                              # you said send: that is the go-ahead (mail and buying still ask)
            return
        if ff.DICT_FIX.match(plain):
            print(f"\n> {text}")
            result = self.fix_dictation()
            self.show_dictation("Fixed." if result else "It reads fine to me." if result is False else "I can't check that here.", "happy" if result else "heard")
            return
        if ff.DICT_SCRATCH.match(plain) and d["chunks"]:
            print(f"\n> {text}")
            gone = d["chunks"].pop()
            for _ in range(len(gone)):
                hands.press("backspace")
            self.show_dictation("Took that back. Keep going.")
            return
        if ff.DICT_CLEAR.match(plain):
            print(f"\n> {text}")
            if " ".join(screen.focused_text().split()) == " ".join("".join(d["chunks"]).split()):
                hands.press("ctrl+a"); time.sleep(0.05); hands.press("delete")
            d["chunks"] = []
            self.show_dictation("Cleared. Go ahead.")
            return
        if ff.OUR_READBACK.match(plain):
            self.show_dictation(" ".join(screen.focused_text().split())[-190:] or "The box is empty.")
            return
        fine = self.better(raw) if ff.load_settings().get("dictation_careful", False) else None      # off unless asked for: the second listen costs a second a phrase, and "fix that" is there for a slip
        if fine:
            fine = (voice.strip_wake(fine, name=True)[0] or fine).strip()
            again = ff.DICT_TAIL.match(fine)
            if again:
                fine = again.group(1).strip(); send_after = True
            elif send_after and ff.DICT_SEND.match(fine.rstrip(".!?").strip()):
                fine = ""
            if fine and fine != text:
                print(f"   (heard more carefully: {fine[:80]!r})")
                text = fine
        chunk = (" " if d["chunks"] else "") + text
        # The bubble has been showing the words as they were said. Now it carries them over to the box and leaves them there.
        self.live_type(text, final=True)                       # most of it is already there, typed as it was said: this settles the last few letters
        print(f"   typed {chunk.strip()[:80]!r}")
        if self.listener is not None and getattr(self.listener, "whisper", None) is not None:
            self.listener.whisper.prompt = d.get("terms", "") + "".join(d["chunks"])[-200:]     # the page's own terms, and what was just said, help it hear what comes next
        if quick and not_here:
            self.show_dictation("Typed, not sent: in mail I only send after a yes. Say send it." if d["careful"] else "Typed. That only sends in a chat box. Say send it to press Enter.")
            return
        if quick:
            print("   (ended with a send phrase: sending)")
            time.sleep(0.15); self.send_quick()
            return
        if send_after:
            print("   (ended with send: sending)")
            time.sleep(0.15); self.send_dictation()
            return
        auto = ff.load_settings().get("auto_send", True) and d["chatty"] and not d["careful"] and not d["hold"]
        self.show_dictation("Keep going. I'll send when you stop, or say wait." if auto else "Keep going, or say send it, or done.")

    def _app_then_text(self, rest):
        """'claude to update the readme' -> ('claude', 'update the readme') when the first words name an open window."""
        words = re.sub(r"[?!.,;:]+(?=\s|$)", "", rest).split()        # "into Clod? And..." is still "into Clod and..."
        if words and len(words) <= 3 and screen.match_window(" ".join(words)):
            return " ".join(words), ""                                  # just the app: "type into Claude", then talk
        # The app's name is however many of the first words fit a window's title best: "test pad" in "test pad dictated without
        # any AI", "claude" in "claude to update the readme". The rest is what to type.
        best, top = 0, 0.0
        for n in (1, 2, 3):
            if len(words) > n:
                score = screen.window_score(" ".join(words[:n]))[1]
                if score > top + (0.001 if n > 1 else 0):
                    best, top = n, score
        if best:
            text = re.sub(r"^[\s:,]*(?:to |that |this |saying |say )?", "", " ".join(words[best:]), flags=re.I)
            return " ".join(words[:best]), text
        return None

    def said_more(self, command, plain):
        """They were dictating, Bubbl typed it, and they kept talking: the next sentence is more of the same, not a new request."""
        since = time.monotonic() - getattr(self, "typed_at", -1e9)
        if not (self.unsure and since < 45 and len(plain.split()) >= 6 and not ff.ORDER.match(plain) and not ff.SAID_IT.match(plain)):
            return False
        # A request tucked in after a bit of chat ("Oh okay, it's right there. Click on...", "Hey prep code. Sorry... Go to the
        # video at the top") is a request, not more words for the page (typed into YouTube's search box once, 2026-12-17).
        if re.search(r"\b(?:click|tap|press|go to|go back|open|close|select|choose|scroll|play|pause|search for|find|show me|switch to|copy|paste|cut|undo|delete|highlight|sort"
                     r"|new (?:tab|window|note|notepad|document|doc)|notepad|hey (?:bubbl|bubble|prep code|brep ?code))\b", plain, re.I) \
                or any(ff.ORDER.match(part.strip()) for part in re.split(r"[.!?]+", plain) if part.strip()):
            return False
        if screen.foreground_window() != getattr(self, "typed_in", None):
            return False
        print(f"\n> {command}   (carries on from what was just typed)")
        if not self.args.dry_run:
            with self.type_lock:
                hands.type_text(" " + command.strip())
        self.typed_at = time.monotonic(); ff.mark_heard(command, "typed"); self.acted = True
        self.say("Added that too. Say undo if that wasn't for the page.", "happy")
        return True

    def said_it(self, command, plain):
        """"Type what I just said", "you missed some", "type that out": the words are still in memory, so no model is needed to find them."""
        m = ff.SAID_IT.match(plain)
        if not m:
            return False
        ff.mark_heard(command, "asked")
        words = ff.heard_unused()
        if not words:
            if re.match(r"^(?:type|write|add|put) that\b", plain, re.I):
                return False                              # "type that" with nothing waiting means something else: let the usual handling have it
            print(f"\n> {command}")
            self.say("I don't have anything you said in the last few minutes that I haven't already typed.", "sad")
            return True
        text = " ".join(w.strip() for w in words)
        print(f"\n> {command}   (from memory: {len(words)} thing(s) said and not yet typed)")
        where = next((g for g in m.groups() if g), None)
        if where and where.lower() not in ("here", "there", "it", "this", "that", "box", "page", "document", "doc", "note", "notes"):
            self.go_to(where.strip(" ."), loose=True); time.sleep(0.4)
        elif getattr(self, "typed_in", None) and time.monotonic() - getattr(self, "typed_at", -1e9) < 600 and screen.foreground_window() != self.typed_in:
            screen.activate(self.typed_in); time.sleep(0.4)       # back to where the first part went
        print(f"   -> type {text!r}")
        if not self.args.dry_run:
            with self.type_lock:
                hands.type_text((" " if getattr(self, "typed_at", 0) and time.monotonic() - self.typed_at < 600 else "") + text)
        for w in words: ff.mark_heard(w, "typed")
        self.typed_at, self.typed_in = time.monotonic(), screen.foreground_window(); self.acted = True
        self.say("Oh yeah, you wanted that typed. Done.", "happy")
        return True
