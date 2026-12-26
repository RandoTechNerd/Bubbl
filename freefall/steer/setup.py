"""Steerer: first-run setup by conversation (name, microphone, wake phrase), help and the Try it tour."""
import os
import re
import threading
import time
import hands
import screen
from platforms import P
import source
import zoomer
import extras
import textmove
import voice
import images
import tutorial
import knowme
import marks
import quicknotes
import edits
import freefall as ff


class SetupMixin:
    """Steerer: first-run setup by conversation (name, microphone, wake phrase), help and the Try it tour."""

    def mic_label(self):
        """The microphone it listens on, in words: "Microphone: Headset (Galaxy Buds4 Pro)"."""
        try:
            import sounddevice as sd
            dev = getattr(self.listener, "device", None)
            if dev is None:
                dev = sd.default.device[0]
            name = sd.query_devices(dev)["name"] if dev is not None and dev >= 0 else sd.query_devices(kind="input")["name"]
            return f"Microphone: {name}"
        except Exception:
            return f"Microphone: the {P.os_label} default"

    def setup_ask(self, prompt, wait=9.0, expect=None, title=None):
        """ask(), for setup: it does not move on until it has really heard an answer. Nothing heard: it says why (no audio
        at all from the microphone, sound but no words, or nothing loud enough) and asks again. After four tries, or Skip
        setup, it gives back "stop" so the setup ends."""
        ear, again, now_title = self.listener, prompt, title
        for tries in range(4):
            started = time.monotonic()
            heard = self.ask(again, wait, expect=expect, title=now_title)
            if self.setup_skipped:
                return "stop"
            if heard:
                return heard
            mic = (self.setup_card or {}).get("mic", "the microphone").replace("Microphone: ", "")
            if getattr(ear, "lost", False) or time.monotonic() - getattr(ear, "sound_at", time.monotonic()) > wait * 0.8:
                now_title = "No audio detected"
                again = f"No audio detected from {mic}. Check it is switched on and not muted, then try again."
            elif self.voice_at > started:
                now_title = title
                again = "I heard you, but couldn't make out the words. Try again, a little closer to the microphone."
            else:
                now_title = title
                again = "I didn't hear you. Please say it again, a bit louder."
            again += (f" Say: {expect}" if expect else "") if tries < 3 else ""
            if tries == 3:
                break
        self.setup_gave_up = True
        return "stop"

    def stop_words(self, words):
        """What the setup says when it ends early: skipped, not hearing anything, or stopped by the person."""
        if self.setup_skipped:
            return "Okay, setup skipped. Say run setup any time to do it."
        if getattr(self, "setup_gave_up", False):
            return "I'm not hearing you, so I'll stop setup for now. Check the microphone in Settings, then say run setup."
        return words

    def learn_name(self, name):
        """A name of their own. They say it three times so the recogniser's spellings of it are learned; it then wakes on any
        of those, and "Hey Bubbl" keeps working too. With no microphone (typed mode) the name is simply set."""
        name = (name or "").strip()
        if not name or name.lower() in ("bubbl", "bubble"):
            ff.save_settings({"name": "", "name_heard": [], "name_trained": ""}); voice.set_name("")
            self.say("I'm Bubbl. Say Hey Bubbl.", "happy"); return
        heard_as = []
        if self.listener is None or not hasattr(self.listener, "sounds"):
            ff.save_settings({"name": name, "name_heard": [], "name_trained": name}); voice.set_name(name)
            self.say(f"Okay, I'm {name} now. Say Hey {name}.", "happy"); return
        ff.save_settings({"name": name}); voice.set_name(name)            # both names work from now on, even mid-practice
        self.say(f"Okay, call me {name}. So I learn how you say it, say Hey {name}, three times, one at a time.", "happy")
        prompts = [f"Say: Hey {name}.", "Once more.", "And one last time."]
        got = 0
        for i, line in enumerate(prompts):
            heard = self.ask(line, 7, expect=f"Hey {name}.")
            if heard and ff.QUITS.match(heard):
                break
            if not heard or ff.SKIPS.match(heard):
                continue
            got += 1
            said = voice.name_from(heard)
            if said and said != name.lower() and said not in heard_as and len(said) <= 30 and not ff.NOT_A_NAME.match(said):
                heard_as.append(said); print(f"   heard {name!r} as {said!r}")
        ff.save_settings({"name": name, "name_heard": heard_as, "name_trained": name}); voice.set_name(name, heard_as)
        if got:
            self.say(f"Got it. I'm {name}. Say Hey {name} whenever you need me. Hey Bubbl still works too.", "happy")
        else:
            self.say(f"I didn't hear it, but I'm {name} now. Say Hey {name}. Say practice my name, any time, to do this again.", "heard")

    def setup(self):
        """The setup chat, with a card in the bubble the whole way: which microphone it hears on, the words as it hears them,
        and a Skip setup button. It checks the microphone is sending sound before it asks anything."""
        self.setup_card = {"mic": self.mic_label(), "title": ""}; self.setup_skipped = False; self.setup_gave_up = False
        try:
            self._setup()
        finally:
            self.setup_card = None; zoomer.readalong(clear=True)
            if self.setup_skipped:
                ff.save_settings({"setup_done": True})          # skipped on purpose: it is not asked again at the next start

    def mic_check(self, ear):
        """Before the questions: is the microphone sending any sound at all? If not, say so plainly (and which one it is), and
        wait up to half a minute for it to come. True when it can hear."""
        if not getattr(ear, "lost", False) and time.monotonic() - getattr(ear, "sound_at", 0.0) < 3.5:
            return True
        mic = self.setup_card["mic"].replace("Microphone: ", "")
        self.setup_card["title"] = "No audio detected"
        self.say(f"No audio detected from {mic}. Check that it is plugged in, switched on and not muted. "
                 "Or pick another microphone in Settings. I'll wait.", "sad")
        self.show_read("Check the microphone, then say hello.")
        end = time.monotonic() + 30
        while time.monotonic() < end and not self.setup_skipped:
            if not getattr(ear, "lost", False) and time.monotonic() - getattr(ear, "sound_at", 0.0) < 1.0:
                self.setup_card["title"] = ""; self.say("Now I can hear you.", "happy"); return True
            time.sleep(0.3)
        if not self.setup_skipped:
            self.setup_gave_up = True
        return False

    def _setup(self):
        """The one-minute setup chat, as one conversation: the room, a name if they want one, two sentences in their own voice
        (which also teach it how they say the name and how long they pause), then one question about the apps they use."""
        ear = self.listener
        if ear is None or not hasattr(ear, "sounds"):
            self.say("Setup needs the microphone. Start me without the text option and say run setup.", "heard")
            return
        learned, notes, heard_as = {}, [], list(ff.load_settings().get("name_heard", []))
        print("\n> setup")

        def bail(text):
            return bool(text and ff.QUITS.match(text))

        def name_part(text):
            """The name as the recogniser wrote it, from "Hey Gerald, open my email...": the words before the first comma."""
            first = re.split(r"[,.!?]", voice.name_from(text) if text else "")[0].strip()
            return first if 0 < len(first.split()) <= 2 else ""

        def keep_name(text):
            said = name_part(text)
            if named and said and said != name.lower() and said not in heard_as and not ff.NOT_A_NAME.match(said):
                heard_as.append(said); print(f"   heard {name!r} as {said!r}")

        # 1. the room
        self.say("Hi! Let's get me set up. It takes about a minute, and you just talk to me. Say skip to pass anything, or stop to end. "
                 "First, stay quiet for three seconds while I listen to the room.", "heard")
        self.setup_card["title"] = "Listening to the room"; self.show_read("Stay quiet for three seconds.", listening=True)
        time.sleep(3.2)
        if not self.mic_check(ear):
            self.say(self.stop_words("Okay, setup stopped."), "heard"); return
        noise = float(getattr(ear, "floor", 0.004))
        # 2. a name of their own, if they like
        name = voice.wake_name()
        heard = self.setup_ask(f"Thanks. I'm called {name}. Would you like to call me something else? Say the name, or say keep it.", 9, title="A name for me, or keep it:")
        if bail(heard):
            self.say(self.stop_words("Okay, setup stopped. Nothing changed."), "heard"); return
        if heard and not ff.SKIPS.match(heard) and not re.match(r"^\W*(?:keep(?: it| that)?|that'?s fine|it'?s fine|fine|no(?: thanks)?|nope|bubbl|bubble|the same)\W*$", heard, re.I):
            cand = re.sub(r"^\W*(?:(?:i(?:'ll| will| want to)|let'?s|you can) call you|call (?:you|yourself)|your name is|how about|let'?s go with|make it|name it)\s+", "", heard.strip(), flags=re.I)
            cand = re.sub(r"[^A-Za-z' -]", "", cand).strip()
            if 1 <= len(cand.split()) <= 2 and 2 <= len(cand) <= 24 and not ff.NOT_A_NAME.match(cand):
                name = " ".join(w[:1].upper() + w[1:] for w in cand.split()); heard_as = []
                ff.save_settings({"name": name}); voice.set_name(name)
                notes.append(f"answer to {name}")
                self.say(f"{name} it is. I'll learn how you say it as we go.", "happy")
        named = name != "Bubbl"
        # 3. the voice: how loud they are against the room
        heard = self.setup_ask(f"Now, in your normal voice, say: Hey {name}, open my email and read the latest message.", 10,
                         expect=f"Hey {name}, open my email and read the latest message.")
        if bail(heard):
            self.say(self.stop_words("Okay, stopping there."), "heard"); ff.save_settings(learned); return
        audio = ear.sounds.get(heard)
        if heard and not ff.SKIPS.match(heard):
            keep_name(heard)
            if audio is not None:
                speech = ff.speech_level(audio); gate = ff.pick_gate(noise, speech)
                learned["gate"] = gate; ear.gate = gate
                notes.append("tuned my hearing to your voice and this room")
                print(f"   room {noise:.4f}, voice {speech:.4f} -> gate {gate:.4f}; heard {heard!r}")
                if speech < noise * 2.5:
                    self.say("Your voice is only a little louder than the room. A closer microphone would help a lot.", "sad")
        # 4. the pace: how long they pause mid-sentence
        second_line = f"Hey {name}, open my notes, and then, type a reminder for tomorrow."
        first = self.setup_ask(f"Great. Next one, with your natural pause in the middle: {second_line}", 10, expect=second_line)
        if bail(first):
            self.say(self.stop_words("Okay, stopping there. I kept what I learned so far."), "heard"); ff.save_settings(learned); return
        if first and not ff.SKIPS.match(first):
            keep_name(first)
            pause = ff.longest_pause(ear.sounds[first], ear.gate) if first in ear.sounds else 0.0
            if "tomorrow" not in first.lower() and "reminder" not in first.lower():
                # The pause was long enough to split it in two: the gap between the halves is the pause.
                try:
                    import queue
                    self.expect = second_line; self.read_prefix = first          # the read-along carries on from the first half
                    zoomer.readalong(second_line, first, title="Say this:", listening=True)
                    self.answer = queue.Queue(); second = self.answer.get(timeout=5)
                    if second:
                        time.sleep(1.2)
                except Exception:
                    second = ""
                finally:
                    self.answer = None; self.expect = None; self.read_prefix = ""; zoomer.readalong(clear=True)
                if second and first in ear.marks and second in ear.marks:
                    pause = max(pause, ear.marks[second][0] - ear.marks[first][1])
            if pause > 0.12:
                learned["patience"] = ff.pick_patience(pause); ear.patience = learned["patience"]
                notes.append(f"will wait about {learned['patience']:.1f} seconds when you pause")
                print(f"   pause {pause:.2f}s -> patience {learned['patience']}")
        # 5. a new name: once more on its own, so it is heard the way it will be used
        if named:
            heard = self.setup_ask(f"And just the name, once more: Hey {name}.", 7, expect=f"Hey {name}.")
            if bail(heard):
                self.say(self.stop_words("Okay, stopping there. I kept what I learned so far."), "heard"); ff.save_settings(learned); return
            if heard and not ff.SKIPS.match(heard):
                keep_name(heard)
            learned.update({"name": name, "name_heard": heard_as, "name_trained": name}); voice.set_name(name, heard_as)
        # 6. one question for the apps: their favourites, and from those their browser and email
        heard = self.setup_ask("Last one. Which apps do you use most, including your browser and your email? Just name them, like Chrome, Gmail and Word.", 12, title="Apps you use most:")
        if bail(heard) and (self.setup_skipped or getattr(self, "setup_gave_up", False)):
            self.say(self.stop_words(""), "heard"); ff.save_settings(learned); return
        if heard and not bail(heard) and not ff.SKIPS.match(heard):
            fine = self.better(heard) or heard          # names matter: listen with the larger model if it is there
            favs = ff.apps_named(fine) or ff.apps_named(heard)
            mine = dict(ff.load_settings().get("mine", {}))
            for kind, group in ff.KINDS:
                if kind.lower() in ("email", "browser"):
                    pick = next((f for f in favs if f.lower().split()[0] in [g.split()[0] for g in group]), None)
                    if pick:
                        mine[kind.lower()] = pick; print(f"   {kind.lower()}: {pick}")
            if mine:
                learned["mine"] = mine
            if favs:
                learned["favourites"] = favs; ff.FAVOURITES[:] = favs
                notes.append("know " + (", ".join(f"your {k} is {v}" for k, v in mine.items()) + ", and " if mine else "") + f"you use {', '.join(favs[:3])} most")
                print(f"   uses most: {favs}")
        learned["setup_done"] = True
        ff.save_settings(learned)
        zoomer.setup_end()          # the short card: what it listens for, keeps (1 hour, this PC) and sends (AI mode only), FAQ, site, contact
        self.say(f"You're set up. Say Hey {name} whenever you need me. The card has what I keep and send, and where to find more.", "happy")
        try:
            if self.confirm("Want to see what I can do"):
                tutorial.write_catalog(); zoomer._send({"cmd": "help", "op": "open"})
                self.say("Here's the list. Press Try it for a short tour.", "happy")
            else:
                self.say("Say what can you do any time.", "heard")
        except Exception:
            pass

    def help_words(self, p, command):
        """Saved answers (no AI): what can you do, API keys, how do I ..., the two modes, supporting the project; the What I
        can do window; the Try it tour (and its skip and stop); the memory file."""
        T = tutorial
        tour = getattr(self, "tour", None)
        if tour and tour.get("on"):
            if T.TOUR_STOP.match(p) or re.match(r"^stop$", p, re.I):
                tour["stop"] = True; print(f"\n> {command}   (tour: stop)"); return True
            if T.TOUR_SKIP.match(p):
                tour["skip"] = True; print(f"\n> {command}   (tour: skip)"); return True
        if T.TOUR_STOP.match(p) and not (tour and tour.get("on")):
            print(f"\n> {command}   (tour: none running)"); self.say("There's no tour running. Say try it to start one.", "heard"); return True
        if T.TRY.match(p):
            print(f"\n> {command}   (tour: start)")
            if not self.args.dry_run: self.start_tour()
            return True
        if T.WHAT.match(p):
            print(f"\n> {command}   (saved answer: what can you do)")
            if not self.args.dry_run:
                T.write_catalog(); zoomer._send({"cmd": "help", "op": "open"})
            self.say(T.WHAT_ANSWER, "happy"); return True
        if T.MODES.match(p):
            print(f"\n> {command}   (saved answer: the two modes)"); self.say(T.MODES_ANSWER, "heard"); return True
        if T.SUPPORT.match(p):
            print(f"\n> {command}   (saved answer: support)")
            if not self.args.dry_run:
                zoomer.window("Supporting Bubbl", T.SUPPORT_ANSWER, source="Bubbl", url=T.COFFEE)
            self.say(T.SUPPORT_ANSWER, "happy"); return True
        m = T.KEY_Q.match(p)
        if m:
            which, words, url = T.key_answer(m)
            print(f"\n> {command}   (saved answer: api key{' for ' + which if which else ''})")
            if not self.args.dry_run and url:
                self.open_url(url); zoomer._send({"cmd": "panel", "page": "settings", "section": "pictures" if which == "gemini" else "ai"})
            self.say(words, "heard"); return True
        if re.match(r"^(?:open|show)(?: me)? (?:my |the )?memory(?: file)?$|^what do you (?:remember|know) about me$", p, re.I):
            print(f"\n> {command}   (memory file: {ff.NOTES_FILE})")
            if self.args.dry_run:
                return True
            if not os.path.exists(ff.NOTES_FILE):
                os.makedirs(os.path.dirname(ff.NOTES_FILE), exist_ok=True)
                with open(ff.NOTES_FILE, "w", encoding="utf-8") as f: f.write(knowme.MEMORY_HEAD)
            ok = self.open_in_own_notepad(ff.NOTES_FILE); self.acted = True
            self.say("Here's your memory file. In AI mode, say remember that, and what, to add to it." if ok else f"It's at {ff.NOTES_FILE}", "happy"); return True
        if re.match(r"^(?:um |uh |so |okay )?what(?:'s| is) (?:this|that)(?: (?:desktop|window|app|program|page|site|website|thing|screen|tab))?(?: (?:right )?now| here)?$", p, re.I):
            # Answered from what is in front, with no AI: the app, the window or page, a selected word. AI mode can say more.
            hwnd = self.window() or screen.foreground_window(); title = screen.window_title(hwnd) if hwnd else ""
            print(f"\n> {command}   (what is this: {title[:40]!r})")
            sel = ""
            try:
                b = edits.Box.focused() if not self.args.dry_run else None
                sel = " ".join((b.selected() if b else "").split())[:80]
            except Exception:
                sel = ""
            more = "" if ff.load_settings().get("ai", True) else " In AI mode I can look closer and explain it: say AI mode."
            if re.search(r"\bdesktop\b", p, re.I) or not title or title in ("Program Manager", "Desktop"):
                words = "This is your Windows desktop."
            else:
                app = ff.app_key(title); page = title[: -len(app)].rstrip(" -|") if title.endswith(app) else title
                page = page.lstrip("*").strip().rstrip(".")           # Notepad's unsaved star, and no double full stop
                where = ""
                try:
                    if screen.is_browser(hwnd):
                        w = source.where(hwnd) or ""; host = re.sub(r"^https?://(?:www\.)?([^/]+).*$", r"\1", w) if w.startswith("http") else ""
                        where = f" on {host}" if host else ""
                except Exception:
                    pass
                words = f"This is {app}" + (f", showing {page}{where}" if page and page != app else where) + "."
            if sel:
                words += f" You've selected: {sel}."
            self.say(words + more, "heard"); return True
        m = T.HOWTO.match(p)
        if m:
            hit = T.howto(m.group("what"))
            if hit:
                print(f"\n> {command}   (saved answer: how do I {hit[0]})"); self.say(hit[1], "heard"); return True
        return False

    def start_tour(self):
        """The Try it tour: a few short steps, each shown on the screen (a caption, and an arrow or ring where it helps)
        and waited for: done when the thing has happened, or skipped, or the tour stopped. Runs beside normal listening."""
        T = tutorial
        if getattr(self, "tour", None) and self.tour.get("on"):
            self.say("The tour is already running. Say skip, or stop the tour.", "heard"); return
        cfg = ff.load_settings()
        steps = [st for st in T.TRY_STEPS if not st.get("needs") or cfg.get(st["needs"])]
        self.tour = tour = {"on": True, "skip": False, "stop": False, "step": 0, "total": len(steps), "done": []}
        T.write_catalog()
        def show(i, step, extra=()):
            caption = {"kind": "caption", "x": 1440, "y": 1660, "text": f"Step {i + 1} of {len(steps)}. {step['tell']}"}
            try:
                from platforms import P
                l, t, r, b = P.work_area(P.monitor_at(*hands.cursor())); caption.update(x=(l + r) // 2, y=b - 140)
            except Exception:
                pass
            extras.annotate([caption] + list(extra), ttl=600)
            zoomer._send({"cmd": "help", "op": "step", "n": i + 1, "total": len(steps), "text": step["tell"]})
        def run():
            note_count = len(quicknotes.read_notes()); start_marks = len(marks.load().get("marks", []))
            pad = None
            for i, step in enumerate(steps):
                if tour["stop"]: break
                tour.update(step=i + 1, skip=False); before = {h for h, _ in screen.list_windows()}; t0 = time.time()
                extra = []
                if step["id"] in ("type", "edit") and pad and win32gui_ok(pad):
                    l, t, r, b = screen._window_rect(pad); extra = [{"kind": "arrow", "from": [r - 40, b + 120], "to": [(l + r) // 2, (t + b) // 2], "color": [125, 211, 252], "width": 4}]
                show(i, step, extra)
                self.say(step["tell"], "heard")
                while not tour["stop"] and not tour["skip"] and time.time() - t0 < 240:
                    time.sleep(0.5)
                    try:
                        if step["id"] == "notepad":
                            pad = next((h for h, tt in screen.list_windows() if h not in before and tt.endswith("Notepad") or (P.name == "mac" and tt.endswith("- TextEdit"))), None) or pad
                            if pad and pad not in before: break
                        elif step["id"] == "type" and pad and "hello world" in textmove.uia_text(pad).lower(): break
                        elif step["id"] == "edit" and pad and "hello bubbl" in textmove.uia_text(pad).lower(): break
                        elif step["id"] == "note" and len(quicknotes.read_notes()) > note_count: break
                        elif step["id"] == "circle" and any(x["kind"] == "circle" for x in marks.load().get("marks", [])[start_marks:]): break
                        elif step["id"] == "ask" and "84" in str(getattr(self, "last_said", "")): break
                        elif step["id"] == "picture" and images.latest(max_age=300): break
                    except Exception:
                        pass
                tour["done"].append((step["id"], "skipped" if tour["skip"] else "stopped" if tour["stop"] else "done" if time.time() - t0 < 240 else "timed out"))
                if not tour["stop"] and not tour["skip"]:
                    zoomer.bubble("", "happy", ttl=6); time.sleep(0.8)
            tour["on"] = False
            extras.annotate_clear(); zoomer._send({"cmd": "help", "op": "done"})
            self.say("That's the tour. Say what can you do any time, or try any of it again." if not tour["stop"] else "Tour stopped. Say try it to start again.", "happy")
        def win32gui_ok(h):
            try:
                return bool(P.is_window(h))
            except Exception:
                return False
        threading.Thread(target=run, daemon=True).start()
        self.say("Let's try a few things. Say skip to jump a step, or stop the tour.", "happy")
