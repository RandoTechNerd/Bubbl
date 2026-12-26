"""Steerer: speaking, asking and answering. Replies said aloud, yes/no questions, quick answers and live look-ups."""
import math
import os
import random
import re
import threading
import time
import brain
import hands
import screen
import source
import zoomer
import voice
import turbo
import lookup
import livefacts
import common
import sending
import freefall as ff


class SpeechMixin:
    """Steerer: speaking, asking and answering. Replies said aloud, yes/no questions, quick answers and live look-ups."""

    # ---- talking back
    def say(self, text, mood="heard"):
        if ff.load_settings().get("simple") and len(text) > 90 and not getattr(self, "_whole", False):
            text = ff.simple_words(text)                       # Simple replies: the first sentence (and a question, if one is asked)
        if voice.CUSTOM["name"]:
            text = re.sub(r"\b(Hey|OK) Bubbl\b", lambda m: f"{m.group(1)} {voice.CUSTOM['name']}", text)    # their name for it, in every reply
        print(f"   {text}"); self.last_said = text[:200]
        tm = getattr(self, "timing", None)
        if isinstance(tm, dict) and "shown" not in tm:
            tm["shown"] = time.monotonic()                    # when the first reply reached the bubble (the timing line)
        if text.rstrip().endswith("?"):
            self.asked, self.asked_until = text[:300], time.monotonic() + 45       # it asked something: what is said next is the answer, wake phrase or not
        self.spoke = True
        if getattr(self, "turn", None) is not None:
            self.turn[1].append(text)
        shown = max(4.0, min(75.0, len(text) / 11.0))      # long enough to read: a long reply scrolls through, all of it
        self.text_until = time.monotonic() + shown          # the idle heartbeat leaves the words alone until then
        avoid = None
        try:                                                # the box the person types in, if this window has one: the reply keeps off it
            hwnd = screen.foreground_window()
            box = screen.main_textbox(screen.read(hwnd)) if hwnd else None
            if box and box["role"] == "edit" and (box["rect"][3] - box["rect"][1]) < 400:
                avoid = box["rect"]
        except Exception:
            pass
        zoomer.bubble(text, mood, ttl=shown + 12, avoid=avoid)
        cfg = ff.load_settings()
        if self.mouth and not self.args.quiet and (cfg.get("speak", True) or cfg.get("headphones")):
            self.mouth.say(text)

    def set_coin_finish(self, word):
        if word in ("gold", "silver", "copper"):
            ff.save_settings({"coin_finish": word})

    def coin_toss(self, finish_word=None):
        """Heads or tails, decided now. The bubble turns into the coin and lands on it; the reply comes as it lands (a
        timer, so nothing waits). Without the bubble (practice mode, or it is paused), just the answer."""
        import random, threading
        result = random.choice(("heads", "tails")); reply = "Heads." if result == "heads" else "Tails."
        if finish_word:
            self.set_coin_finish(finish_word)
        cfg = ff.load_settings(); finish = cfg.get("coin_finish", "silver") if cfg.get("coin_finish") in ("gold", "silver", "copper") else "silver"
        self.last_coin = (result, finish)
        if self.args.dry_run:
            return {"say": reply}
        sound = bool(cfg.get("speak", True)) and not self.args.quiet
        got = zoomer.coin(result, finish, sound)
        if not (got and got.get("ok")):
            return {"say": reply}
        print(f"   (coin: {finish}, lands {result})")
        threading.Timer(2.75, lambda: self.say(reply, "happy")).start()      # clouds in, the toss, the face held, clouds out: then the word
        return True

    def headphones(self):
        return bool(ff.load_settings().get("headphones"))

    def narrate(self, text):
        """Headphone mode: say what is happening right now ("Clicking Save As"), out loud, briefly. Nothing otherwise."""
        if not self.headphones() or self.args.dry_run:
            return
        print(f"   (says: {text})")
        if self.mouth and not self.args.quiet:
            try:
                self.mouth.say(text, wait=True)               # narration comes before the click it describes
            except Exception:
                pass

    def where_now(self, full=False):
        """Where the person is now, in words: the window in front, and (full) the main things on it."""
        try:
            hwnd = screen.foreground_window(); title = screen.window_title(hwnd) if hwnd else ""
        except Exception:
            hwnd, title = None, ""
        if not title:
            return "I can't tell which window is in front."
        app = re.split(r"\s[-\u2013\u2014|]\s", title)[-1].strip() if re.search(r"\s[-\u2013\u2014|]\s", title) else title
        words = f"You're in {app}" + (f": {title[:80]}" if app != title else "") + "."
        if full:
            try:
                els = screen.read(hwnd)
                names = [e["name"] for e in els if e.get("name") and e.get("role") in ("button", "edit", "tab", "link", "menu item", "list item", "heading")][:8]
                if names:
                    words += " I can see " + ", ".join(dict.fromkeys(n[:40] for n in names)) + "."
            except Exception:
                pass
        return words

    def fast_ask(self, cfg=None, max_tokens=220):
        """A function(prompt) -> text on the quickest model there is (turbo, else the main model's fast one), or None."""
        cfg = cfg if cfg is not None else ff.load_settings()
        if not cfg.get("ai", True) or self.args.no_llm:
            return None
        if turbo.lane(cfg):
            return lambda pr: turbo.ask(pr, max_tokens=max_tokens, cfg=cfg)
        ob = ff.other_brain(cfg, self.args)
        if ob:
            return lambda pr: brain.ask_openai(pr, ob[0], cfg.get("brain_fast_model") or ob[1], ob[2], max_tokens=max_tokens, timeout=20)
        if cfg.get("key_ok") is True or os.environ.get("ANTHROPIC_API_KEY"):
            if not os.environ.get("ANTHROPIC_API_KEY") and cfg.get("claude_key"):
                os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"])
            return lambda pr: brain.ask_text(pr, model=brain.FAST_MODEL, max_tokens=max_tokens)
        return None

    def open_and_read(self, url, want=("Google",), wait=16.0):
        """Open a page in a NEW tab, wait for it (never clicking anything), and read its text. (text, hwnd, note).
        If the browser comes up on its profile picker, wait for the person to pick (and say so) rather than touch it."""
        import webbrowser
        before = dict(screen.list_windows())
        webbrowser.open_new_tab(url)
        threading.Thread(target=ff.remember_site, args=(url,), daemon=True).start()
        t0 = time.monotonic(); hwnd = None; told = False; reopened = False
        while time.monotonic() - t0 < wait + (30 if told else 0):
            fg = screen.foreground_window(); title = screen.window_title(fg) if fg else ""
            try:
                where = source.where(fg) if fg else ""
            except Exception:
                where = ""
            if ff.PICKER.search(title + " " + where):
                if not told:
                    told = True; self.say("Your browser is asking which profile to use. Pick yours, and I'll carry on.", "heard")
                time.sleep(0.6); continue
            if told and not reopened:
                reopened = True; webbrowser.open_new_tab(url); time.sleep(1.5); continue      # they picked: the page may have been lost behind the picker
            if fg and screen.is_browser(fg) and any(w.lower() in title.lower() for w in want):
                hwnd = fg; break
            time.sleep(0.4)
        if not hwnd:
            hwnd = screen.raise_browser(before)
        if not hwnd:
            return "", None, "the browser didn't show the page"
        text, end = "", time.monotonic() + 12
        while time.monotonic() < end:
            text = self.page_text(hwnd)
            if livefacts.prices_in(text) and len(text) > 400:
                time.sleep(1.2); text = self.page_text(hwnd) or text; break          # prices are in: one more read, for the rest of the list
            time.sleep(0.8)
        return text, hwnd, ""

    def live_lookup(self, kind, plain, command):
        """Prices and other live facts: the right page in a new tab, read, and said. Never a joke, never a bare 'can't find'."""
        print(f"\n> {command}   (live look-up: {kind})")
        if self.args.dry_run:
            return
        cfg = ff.load_settings(); ask = self.fast_ask(cfg, max_tokens=160)
        to = frm = ""
        if kind == "flight":
            fp = livefacts.flight_parts(plain); to = fp["to"]
            if not to:
                heard = self.ask("Where are you flying to?", 8)
                to = re.sub(r"^(?:to |i'?m going to |going to )", "", (heard or "").strip(" .!?"), flags=re.I)
                if not to:
                    self.say("Tell me where to, like: flights to Denver this week.", "heard"); return
            real, _ = livefacts.place_check(to, common.geocode)
            if not real:
                guess = livefacts.guess_place(to, ask)
                if not guess:
                    self.say(f"I don't know a place called {to}. Which city did you mean?", "heard"); return
                heard = self.ask(f"I don't know a place called {to}. Did you mean {guess}?", 8)
                if heard and voice.YES.match(heard.strip()):
                    to = guess
                elif heard and not re.match(r"^\W*(?:no|nope|nah|neither|cancel|never ?mind)\b", heard, re.I) and len(heard.split()) <= 5:
                    to = re.sub(r"^(?:no,? )?(?:i meant |i said )?", "", heard.strip(" .!?"), flags=re.I)
                else:
                    self.say("Okay. Say the city again, like: flights to Denver.", "heard"); return
            else:
                to = real
            frm = fp["from"] or cfg.get("home_airport", "")
            if not frm:
                heard = self.ask("Where are you flying from? Say a city or an airport, and I'll remember it.", 9)
                frm = re.sub(r"^(?:i'?m |i am )?(?:flying |leaving |going )?(?:from |out of )?(?:my (?:home )?(?:airport|city) is )?", "", (heard or "").strip(" .!?"), flags=re.I)
                if not frm:
                    self.say("I need to know where you're flying from. Say: my airport is Seattle.", "heard"); return
                ff.save_settings({"home_airport": frm}); print(f"   (home airport saved: {frm})")
            span = livefacts.dates(fp["when"]); url = livefacts.flights_url(to, frm, span); what = "Google Flights"
            title = f"Flights to {to.split(',')[0]}" + (f", {span[0]:%b %d} to {span[1]:%b %d}" if span else "")
            zoomer.bubble(f"Checking flights to {to.split(',')[0]}", "thinking", ttl=40)
        else:
            url = livefacts.search_url(plain); what = "Google search"; title = plain[:1].upper() + plain[1:70]
            zoomer.bubble("Checking the web", "thinking", ttl=40)
        text, hwnd, why = self.open_and_read(url, want=("Google Flights", "Flights") if kind == "flight" else ("Google",))
        said = livefacts.summarize(plain, what, text, ask, to.split(",")[0], frm) if text else ""
        if not said:
            said = (f"I opened {what} for that" + (f" ({why})" if why else "") + ", but I couldn't read the prices off the page. It's open for you to look.")
        self.acted = True
        zoomer.answer(title, said, what, url, ttl=60)
        self.say(said, "happy" if text else "heard")

    def quick_answer(self, q, command):
        """A quick answer card for a question about the world. True when it answered; False lets the model (or a search) try."""
        print(f"\n> {command}   (quick look-up: {q[:70]})")
        if self.args.dry_run:
            return True
        zoomer.bubble(f"Looking up {q[:60]}", "thinking", ttl=15)
        cfg = ff.load_settings(); ask = self.fast_ask(cfg)
        brain.used = {"in": 0, "out": 0, "model": brain.FAST_MODEL}
        got = lookup.answer(q, ask=ask)
        if brain.used.get("in"):
            ff.add_usage(brain.used)
        if not got:
            zoomer.bubble("", "listening", ttl=10)
            return False
        got["at"] = time.monotonic(); self.last_lookup = got
        ttl = max(18.0, min(90.0, len(got["text"]) / 9.0 + 12.0))
        zoomer.answer(got["title"], got["text"], got["source"], got["url"], got["image"], ttl=ttl)
        print(f"   {got['text']}  [{got['source']}]")
        self.last_said = got["text"][:200]; self.spoke = True
        if getattr(self, "turn", None) is not None:
            self.turn[1].append(got["text"])
        zoomer.bubble("", "happy", ttl=6)                  # the words are in the card; the bubble just nods
        if self.mouth and not self.args.quiet and cfg.get("speak", True):
            self.mouth.say(got["text"])
        return True

    def stopped(self):
        return bool(self.listener and self.listener.stop.is_set())

    def user_busy(self):
        """True when the person is moving the mouse or holding a button right now."""
        from platforms import P
        if P.is_key_down(0x01) or P.is_key_down(0x02):                 # a mouse button held
            return True
        x0, y0 = hands.cursor()
        time.sleep(0.05)
        x1, y1 = hands.cursor()
        return math.hypot(x1 - x0, y1 - y0) > 6

    def give_way(self):
        """The person took the mouse: let go, float home, say something friendly."""
        zoomer.release()
        self.yielded = True
        self.say(random.choice(ff.YIELD_LINES), "yield")
        return "cancelled: the person took the mouse"

    def confirm(self, what, plain=False):
        """A yes or no from the person. plain: ask just this, whatever the request said (a list that has been read back)."""
        if self.args.yes:
            return True
        self.timed_out = False
        try:
            here = screen.foreground_window()
        except Exception:
            here = None
        ok_before = getattr(self, "approval", None)
        sendish = re.search(r"\b(?:send|submit|post|enter)\b", what, re.I)
        message = sending.check(self) if sendish and not plain and not self.args.dry_run else None        # a chat message to people: who and what, theirs or worked out?
        if isinstance(message, str):
            late = ok_before and ok_before.get("what") in (message, "late yes") and ok_before["req"] == getattr(self, "req_id", 0) and ok_before["hwnd"] == here and time.monotonic() < ok_before["until"]
            if late:
                self.approval = None; return True                    # a yes to this very message; the next one is asked about by itself
            what = message; ok_before = None; sendish = None
        elif message is True and not getattr(self, "_later", False):
            print("   (they said who and what: no need to ask)"); return True
        elif message is True:
            sendish = None                                       # a job set for later asks at the time
        if ok_before and ok_before["req"] == getattr(self, "req_id", 0) and ok_before["hwnd"] == here and time.monotonic() < ok_before["until"]:
            print("   (you already said yes to this a moment ago)")       # the same request, the same window: asked once, not again for the click
            return True
        if sendish and getattr(self, "said_send", False) and not getattr(self, "_later", False):     # a job set for later asks at the time
            hwnd = self.window()
            if not ff.CAREFUL_PLACES.search((screen.window_title(hwnd) if hwnd else "") + " " + (source.where(hwnd) if hwnd else "")):
                print("   (your request said to send it: no need to ask again)")     # mail and anything to do with buying still ask, always
                return True
        zoomer.bubble(f"{what}?  Say yes to confirm", "working", ttl=30)
        if self.listener:
            import queue
            from voice import YES
            self.answer = queue.Queue()          # the main loop sees this and routes the next thing it hears here
            try:
                self.say(f"{what}. Say yes to confirm.", "working")
                if isinstance(message, str): self.finish_speaking()    # the time to answer starts once the message has been read out
                answer = self.answer.get(timeout=15)
            except queue.Empty:
                answer = ""
            finally:
                self.answer = None
            print(f"   heard: {answer!r}")
            ok = bool(YES.match(answer))
            if ok:
                # The yes covers this request's own next step on this same window, and nothing else: not a later request,
                # not another window (2026-12-20).
                self.approval = {"req": getattr(self, "req_id", 0), "hwnd": here, "what": what, "until": time.monotonic() + 25}
            self.timed_out = not answer                            # nothing was said in time: a yes that arrives late still counts
            return ok
        try:
            return input(f"   {what}. Confirm? [y/N] ").strip().lower().startswith("y")
        except EOFError:
            return False  # nobody there to ask: the safe answer is no

    # ---- "map this app": walk its tiles and tabs, picture each screen, write it up. Local: no model, nothing leaves the PC.
    def better(self, raw):
        """What was just heard, listened to again with the larger speech model. None if it is off, missing, or was typed."""
        fn = getattr(self.listener, "better", None)
        if not raw or fn is None or not ff.load_settings().get("careful_speech", True):
            return None
        try:
            return fn(raw)
        except Exception:
            return None

    # ---- the setup chat: a minute of talking that fits Bubbl to this room, this voice and these apps
    def ask(self, prompt, wait=9.0, expect=None, title=None):
        """Say something and return what the person says back ("" if nothing came). expect: a sentence they are asked to
        say; it shows in the bubble and fills in word by word as they say it (read-along), with what was heard under it.
        During setup an answer in their own words shows in a card too (title), as they say it."""
        import queue
        self.answer = queue.Queue()                 # the main loop sees this and routes the next thing it hears here
        self.expect = expect; self.read_prefix = ""
        card = self.setup_card is not None
        if card: self.setup_card["title"] = title or "Your answer:"
        try:
            if prompt:
                self.say(prompt, "heard")
                self.text_until = time.monotonic() + wait + 4
            if expect or card:
                self.show_read("")
            if prompt:
                self.finish_speaking()                  # the time to answer starts once the question has been asked, not before
            got = self.answer.get(timeout=wait)
            if (expect or card) and got:
                time.sleep(1.4)                     # the finished read-along stays a moment, so the result can be seen
            return got
        except queue.Empty:
            return ""
        finally:
            self.answer = None; self.expect = None
            if expect and not card:
                zoomer.readalong(clear=True)

    def finish_speaking(self, most=30.0):
        """Wait until Bubbl has finished saying what it is saying (at most `most` seconds). The question said aloud took
        most of the time setup gave for the answer: with a natural voice, 6 of 9 seconds (2026-12-21), so a person who waited
        for the end of the question had 3 seconds left and "wasn't heard"."""
        mouth = getattr(self, "mouth", None)
        if mouth is None or self.args.quiet:
            return
        end, q = time.monotonic() + most, getattr(mouth, "_q", None)
        time.sleep(0.1)                                 # the words just queued reach the speaking thread
        while time.monotonic() < end and (getattr(mouth, "speaking", False) or (q is not None and not q.empty())):
            time.sleep(0.05)

    def show_read(self, heard="", listening=False, final=False):
        """What is being heard, in the bubble: the read-along of a sentence asked for, or during setup the words of an answer
        as they come, with the microphone it is listening on and a Skip setup button. False when there is nothing to show."""
        card = self.setup_card
        mic, skip = (card.get("mic", ""), True) if card else ("", False)
        if self.expect:
            zoomer.readalong(self.expect, heard, title="Say this:", listening=listening, final=final, mic=mic, skip=skip)
        elif card:
            zoomer.readalong(None, heard, title=card.get("title") or "Your answer:", listening=listening, final=final, mic=mic, skip=True, free=True)
        else:
            return False
        return True
