"""Steerer: the stages of handle(), one kind of request each. A stage does the request and returns (None, or what
handle should return), or returns ff.NOT_MINE to pass it on to the next stage. Their order in handle() matters."""
import json
import os
import random
import re
import subprocess
import threading
import time
import brain
import hands
import screen
import apps
import brepcode
import everyday
import zoomer
import clips
import common
import lookup
import voice
import turbo
import jev
import images
import knowme
import mailfields
import livefacts
import bluetooth
from platforms import P
import videos
import lensshape
import freefall as ff


# With no window open these have nothing to work on. Anything else is worth asking the AI (2026-12-22: "you should default to
# Seattle being your city" got "I can't find that window").
IN_A_WINDOW = re.compile(r"^(?:please |now |then |and )*(?:(?:click|double[- ]click|right[- ]click|press|tap|type|scroll|tick|untick|uncheck|zoom|go back|go forward|minimi[sz]e|maximi[sz]e|snap|paste|undo|redo)\b.*|(?:next|previous|last|first)(?: \w+){0,2}|"
                         r"(?:select|highlight|drag|copy|cut|close|save|check|hit|read|summari[sz]e|explain|translate|what does|what's on|what is on|reply to|send|print|delete) (?:this|that|it|these|those|all|enter|return|the (?:first|last|next|second|page|screen|window|tab|document|email|message|file|text|button|box|link|selected|selection))\b.*)$", re.I)


class RoutesMixin:
    """The stages Steerer.handle tries in turn."""

    def without_window(self, command, plain):
        """No window is open or in front: do what needs none (an app or website to open, the sound, a coin flip, the time in
        Tokyo, a look-up), in the order handle() and think() try them. False for anything that does need a window."""
        zoomer.bubble("", "heard", ttl=30, heard=plain[:240])
        self.acted = False
        m = ff.OUR_OPEN.match(command)
        if m and self.site_for(m.group(2)):
            self.open_thing(m.group(1), m.group(2), command); return True
        if re.match(r"^(?:open |show )?(?:the )?settings$", plain, re.I):
            zoomer.panel("settings"); return True
        keys = ff.local_key(plain)
        if keys and keys[0] in hands._SYSTEM_KEYS:               # the volume and the music belong to no window
            print(f"   (local: {keys[0]}" + (f" x{keys[1]})" if keys[1] > 1 else ")"))
            for _ in range(0 if self.args.dry_run else keys[1]):
                hands.press(keys[0]); time.sleep(0.03); self.acted = True
            zoomer.bubble("", "happy", ttl=15); return True
        if m and self.open_thing(m.group(1), m.group(2), command):
            return True
        if common.handle(self, plain, command, load_settings=ff.load_settings, save_settings=ff.save_settings, heard=getattr(self, "as_heard", None)):
            return True
        return not self.unsure and bool(lookup.wants(plain)) and self.quick_answer(lookup.query_of(plain), command)

    def needs_window(self, command, plain):
        """With nothing open: is this about something in a window (a button to click, a key to press, words to type, this page)?"""
        return bool(brain._CLICK.match(plain) or ff.local_key(plain) or ff.OUR_WINDOW.match(plain) or IN_A_WINDOW.match(plain))

    def _route_slides(self, command, plain):
        # ---- a presentation: next, back, start, end, go to slide N. Local: it is only ever a key.
        front = screen.foreground_window(); show = None
        for h, title in screen.list_windows():
            if ff.SHOWS.search(title) and (show is None or h == front):
                show = h
        n = ff.OUR_SLIDE_N.match(plain)
        keys = next((k for rx, k in ff.OUR_SLIDES if rx.match(plain)), None)
        if keys in ("add", "esc") and not (show and "slide show" in screen.window_title(show).lower()):
            keys = None                                                    # zoom keys only mean zoom while the slide show is running
        if show and (n or keys):                                           # with a presentation open, "next" and "back" mean slides
            print(f"\n> {command}   (presentation: {'slide ' + n.group(1) if n else keys})")
            if self.args.dry_run:                                          # practice mode: no slide is turned and no window comes forward
                return
            if show != front:
                screen.activate(show); time.sleep(0.35)
                if screen.foreground_window() != show:           # never send slide keys to whatever else happens to be in front
                    self.say("I couldn't bring the presentation to the front.", "sad")
                    return
            if n:
                hands.type_text(str(ff.NUMS.get(n.group(1).lower(), n.group(1)) if not n.group(1).isdigit() else n.group(1))); time.sleep(0.05); hands.press("enter")
            else:
                hands.press(keys)
            self.acted = True
            zoomer.bubble("", "happy", ttl=15)
            return
        return ff.NOT_MINE

    def _route_lookups(self, command, plain):
        # ---- live look-ups (flights, hotels, stocks, prices): a new browser tab, read and said; never Wikipedia, never blind steering
        m = ff.OUR_HOME_AIRPORT.match(plain)
        if m:
            print(f"\n> {command}   (home airport: {m.group('x')})")
            if not self.args.dry_run:
                ff.save_settings({"home_airport": m.group("x").strip(" .!?")})
            self.say(f"Got it. I'll look up flights from {m.group('x').strip(' .!?')}.", "happy"); return
        kind = livefacts.wants(plain)
        if kind:
            return self.live_lookup(kind, plain, command)
        return ff.NOT_MINE

    def _route_headphones(self, command, plain):
        # ---- headphone mode, "where am I", and Bluetooth
        m = ff.OUR_HEADPHONES.match(plain)
        if m:
            on = not re.search(r"\b(?:off|stop|end|exit|leave|again)\b|can see", plain, re.I)
            print(f"\n> {command}   (headphone mode {'on' if on else 'off'})")
            if not self.args.dry_run:
                ff.save_settings({"headphones": on})
            self.say("Headphone mode on. I'll say everything I do, and where you land. Say where am I any time." if on else "Headphone mode off. Back to showing you.", "happy")
            return
        if ff.OUR_WHERE.match(plain):
            print(f"\n> {command}   (where am I)")
            if self.args.dry_run:
                return
            self.say(self.where_now(full=True), "heard"); return
        if bluetooth.LIST.match(plain):
            print(f"\n> {command}   (bluetooth devices)")
            if self.args.dry_run:
                return
            words = bluetooth.describe(); zoomer.answer("Bluetooth", words, P.os_label, "", ttl=30); self.say(words, "heard"); return
        if bluetooth.OPEN.match(plain):
            print(f"\n> {command}   (bluetooth settings)")
            if not self.args.dry_run:
                bluetooth.settings(); self.say("Bluetooth settings are open.", "happy")
            return
        for rx, act in ((bluetooth.DISCONNECT, "disconnect"), (bluetooth.CONNECT, "connect"), (bluetooth.PAIR, "pair")):
            m = rx.match(plain)
            if m and bluetooth.is_device_talk(m.group("what")) and not (act == "pair" and bluetooth.find(m.group("what")) is not None and not re.search(r"\bnew\b", plain, re.I)):
                what = m.group("what")
                print(f"\n> {command}   (bluetooth {act}: {what})")
                if self.args.dry_run:
                    return
                if act == "pair":
                    bluetooth.pair()
                    self.say("I opened Add a device. Put your " + re.sub(r"^(?:my|the|a|new)\s+", "", what) + " in pairing mode, usually by holding its button, then choose Bluetooth and pick it from the list.", "heard")
                    self.acted = True; return
                zoomer.bubble(f"{'Connecting' if act == 'connect' else 'Disconnecting'} {what}", "thinking", ttl=20)
                ok, words = (bluetooth.connect if act == "connect" else bluetooth.disconnect)(what)
                if not ok and "wouldn't let me" in words:
                    bluetooth.settings(); words += " I opened Bluetooth settings: choose it there, then " + ("Connect." if act == "connect" else "Disconnect.")
                elif ok and act == "connect" and not self.headphones() and re.search(r"head|ear|bud|pod|set", what, re.I):
                    words += " Want headphone mode, so I talk you through what I do? Say headphone mode on."
                self.acted = True; self.say(words, "happy" if ok else "sad"); return
        return ff.NOT_MINE

    def _route_lens(self, command, plain):
        # ---- the lens in any shape: "make the lens a heart", "heart-shaped zoom", "make the magnifier look like a cat"
        got = lensshape.asked(plain)
        if got:
            what, explicit = got
            spec = lensshape.resolve(what)
            if spec or explicit:
                print(f"\n> {command}   (lens shape: {spec or 'drawn by AI: ' + what[:40]})")
                if self.args.dry_run:
                    return
                if not spec:
                    ask = self.model_ask()
                    if ask is None:
                        self.say(f"I don't have a {what} shape built in, and drawing new ones needs AI. I know hearts, stars, polygons, letters, words, emoji and lots of animals.", "heard"); return
                    zoomer.bubble(f"Drawing a {what[:30]} lens", "thinking", ttl=40)
                    path = lensshape.clean_svg(brain.ask_text(lensshape.ai_prompt(what), model=brain.FAST_MODEL, ask=ask, max_tokens=1500))
                    if not path:
                        self.say(f"I couldn't draw a {what} outline. Try another shape.", "sad"); return
                    spec = "svg:" + path
                r = zoomer.lens_shape(spec) or {}
                if not r.get("ok"):
                    self.say("The lens isn't answering. Is Bubbl's lens running?" if not r else "The lens couldn't draw that shape.", "sad"); return
                self.acted = True
                self.say(f"The lens is {lensshape.describe(spec) if not spec.startswith('svg:') else 'a ' + what} now." if spec != "circle" else "The lens is round again.", "happy")
                return
        return ff.NOT_MINE

    def _route_drawing(self, command, plain):
        # ---- the drawing bubble: simple shapes and boxes, by voice, with no AI
        if ff.OUR_DRAW_OPEN.match(plain):
            print(f"\n> {command}")
            zoomer.sketch("open")
            self.say("Drawing is open. Say draw a square, or draw three blue circles.", "happy")
            return
        m = ff.OUR_DRAW_CHAIN.match(plain)
        if m:
            names = [x.strip(" .") for x in re.split(r"\s*(?:,|;| and then | then | to | and |->)\s*", m.group(1)) if x.strip(" .")][:8]
            if len(names) >= 2:
                print(f"\n> {command}   (diagram: {names})")
                zoomer.diagram("", [{"id": str(i), "label": x[:40]} for i, x in enumerate(names)], [], ttl=600)
                self.say(f"{len(names)} boxes, in order. Say close the diagram when you're done.", "happy")
                return
        # "add a line that says bring the plans", with the keyboard in a text box: a line of writing, not a drawn one
        m = re.match(r"^add (?:a |an |another |one more )?(?:new )?(?:line|sentence)(?: of text)? (?:that says|saying|that reads) (.+)$", plain, re.I)
        if m and zoomer.showing() != "sketch" and not self.args.dry_run:
            import edits, mailfields
            box = edits.Box.focused()
            if box is not None:
                text = mailfields.body_text(m.group(1), ff.spoken_marks); old = box.text()
                print(f"\n> {command}   (a new line of writing: {text[:50]!r})")
                hands.press("ctrl+end"); time.sleep(0.05)
                ok = hands.paste_text(("\n" if old.strip() and not old.endswith("\n") else "") + text); self.acted = True
                self.say(f"Added: {text[:60]}" if ok else "I couldn't put that in.", "happy" if ok else "sad"); return
        m = ff.OUR_DRAW.match(plain)
        if m and not ff.OUR_MODEL.match(plain):
            words, shape, label = m.group(1).lower().split(), m.group(2).lower(), (m.group(3) or "").strip(" .")
            count = next((ff.NUMS[w] for w in words if w in ff.NUMS), next((int(w) for w in words if w.isdigit()), 1))
            colour = next((w for w in words if w in ff.COLOURS), "")
            size = 1.3 if any(w in ("big", "large", "huge", "giant") for w in words) else 0.7 if any(w in ("small", "little", "tiny") for w in words) else 1.0
            one = {"kind": "rectangle" if shape == "box" else shape, "colour": list(ff.COLOURS.get(colour, (125, 211, 252))), "size": size, "label": label[:40]}
            print(f"\n> {command}   (drew {count} {colour} {shape})".replace("  ", " "))
            zoomer.sketch("add", [one] * max(1, min(12, count))); zoomer.bubble("", "happy", ttl=15)
            return
        if zoomer.showing() == "sketch":                       # while the drawing is up, these words are about the drawing
            m = ff.OUR_DRAW_TEXT.match(plain)
            if m:
                print(f"\n> {command}   (label)"); zoomer.sketch("label", text=m.group(1).strip(" .")); zoomer.bubble("", "happy", ttl=15)
                return
            if ff.OUR_DRAW_UNDO.match(plain):
                print(f"\n> {command}   (drawing: undo)"); zoomer.sketch("undo"); zoomer.bubble("", "happy", ttl=15)
                return
            if ff.OUR_DRAW_CLEAR.match(plain):
                print(f"\n> {command}   (drawing: clear)"); zoomer.sketch("clear"); zoomer.bubble("", "happy", ttl=15)
                return
        if ff.OUR_DRAW_CLOSE.match(plain):
            what = zoomer.showing()
            if what and what not in ("cover",):
                print(f"\n> {command}   (put away the {what})"); zoomer.spot_clear(); zoomer.media("clear"); zoomer.bubble("", "happy", ttl=15); self.last_shape = None
                return
            if re.match(r"^(?:close|hide|put away|get rid of|dismiss)(?: the| my| your)? (?:drawing|sketch|diagram|shape|model|card|(?:freefall|bubbl) window)\b", plain, re.I) or plain.lower().startswith("close your"):
                print(f"\n> {command}   (nothing of mine is showing)"); self.say("Nothing of mine is up right now.", "heard")
                return
        return ff.NOT_MINE

    def _route_models(self, command, plain):
        # ---- a 3D model, from BREPcode's own built-in catalogue (no AI there either): "make a phone stand in BREPcode"
        other = ff.OUR_OTHER_MODEL.match(plain) and (ff.brep_in_front() or re.search(r"brep ?code", plain, re.I))
        m = ff.OUR_MODEL.match(plain) if not other else None
        if m or other:
            if other:          # "open up a different model": pick one from the catalogue, not the words "a different model" (2026-12-16)
                was = str(getattr(self, "last_catalog", "") or "")
                what = random.choice([x for x in ff.CATALOG_PICKS if x != was]); self.last_catalog = what
            else:
                what = next(g for g in m.groups() if g).strip(" .")
            import urllib.parse
            if what.lower() in ("it", "that", "this", "one", "something", "thing"):
                self.say("Make what? Say, for example: make a phone stand in BREPcode.", "heard"); return
            print(f"\n> {command}   (BREPcode: {what})")
            shape = brepcode.simple_shape(what)
            if not self.args.dry_run and not brepcode.alive():
                self.say("Opening BREPcode.", "working"); brepcode.start()        # its app, with its door for assistants on, if it is installed here
            if not self.args.dry_run and shape and brepcode.alive():
                # A plain solid: written straight into the editor and built. No catalogue and no AI needed for a box.
                out = brepcode.call("set_code", code=shape["code"] or "", name=shape["label"].split(":")[0])
                hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
                if hb: screen.activate(hb); self.forced = hb
                brepcode.call("set_view", view="home", timeout=10); brepcode.call("fit", timeout=10)
                self.brep_reply(out, f"{shape['label']}. Its sizes are sliders: say set the width to 50.")
                return
            if not self.args.dry_run and brepcode.alive():
                # The BREPcode app is open: ask its own catalogue of tested designs, and the model appears there, sliders and all.
                wanted = what if re.match(r"^(?:a|an|the|some|my|\d+|two|three|four) ", what, re.I) else ("an " if what[:1].lower() in "aeiou" else "a ") + what
                self.say(f"Asking BREPcode for {wanted}.", "working")
                out = brepcode.call("catalog_find", text=wanted, apply=True)
                hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
                if hb: screen.activate(hb); self.forced = hb
                if out.get("found"):
                    brepcode.call("fit", timeout=10); self.say(f"Here is the {str(out.get('title') or what).lower()}. Its sizes are sliders: say set the width to 80.", "happy"); self.acted = True
                elif "error" in out: self.say(out["error"], "sad")
                else:
                    cfg = ff.load_settings()
                    if not self.args.no_llm and cfg.get("ai", True) and (cfg.get("brain_url") or (cfg.get("claude_key") and cfg.get("key_ok") is True)):
                        # Not in the catalogue and not a plain solid: a model writes the code, in one call, and it goes straight into the editor.
                        self.say(f"Writing {wanted} for BREPcode.", "thinking"); t1 = time.perf_counter()
                        if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
                            os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"])        # the saved key, handed to the library only now that it is needed
                        plugged = ff.other_brain(args=self.args); ask = (lambda q: brain.ask_openai(q, plugged[0], plugged[1], plugged[2])) if plugged else None
                        brain.used = {"in": 0, "out": 0, "model": self.args.model or brain.DEFAULT_MODEL}
                        code = brain.write_cad(wanted, model=self.args.model or brain.DEFAULT_MODEL, ask=ask); built = {"error": "no code came back"}
                        for attempt in range(2):
                            if not code: break
                            built = brepcode.call("set_code", code=code, name=what[:40].title()); st = built.get("status") or {}
                            if st.get("kind") != "err": break
                            print(f"   (did not build: {str(st.get('text', ''))[:90]}; one repair)")
                            code = brain.write_cad(wanted, model=self.args.model or brain.DEFAULT_MODEL, error=str(st.get("text", ""))[:400], previous=code, ask=ask) if attempt == 0 else None
                        spent = ff.add_usage(brain.used)
                        if spent: print(f"   ({spent['in']:,} tokens in, {spent['out']:,} out, about {ff.money(spent['cost'])}, {time.perf_counter() - t1:.1f} s)")
                        if code: brepcode.call("set_view", view="home", timeout=10); brepcode.call("fit", timeout=10)
                        self.brep_reply(built, f"Here is {wanted}, written for you. Its sizes are sliders, and you can ask me to change it.")
                        return
                    else:
                        self.say(f"BREPcode's catalogue has no {what}. With an AI key I can write one.", "sad"); return
                if m is not None or other: return
        if m is not None or other:                                 # BREPcode's app is not here to ask: its website takes the request instead
            if not self.args.dry_run:
                ask = what if re.match(r"^(?:a|an|the|some|my|\d+|two|three|four) ", what, re.I) else ("an " if what[:1].lower() in "aeiou" else "a ") + what
                self.open_url("https://brepcode.com/?ask=" + urllib.parse.quote(ask))       # said the way its catalogue expects: "a phone stand"
            self.acted = True
            self.say(f"Asking BREPcode for {what[:40]}. It opens in your browser.", "happy")
            return
        return ff.NOT_MINE

    def _route_brightness_mics(self, command, plain):
        # ---- screen brightness and microphones
        m = ff.OUR_BRIGHT.match(plain)
        if m:
            print(f"\n> {command}")
            down, up, to1, to2, word, phrase = m.groups()
            word = (word or "").lower(); phrase = (phrase or "").lower()
            if self.args.dry_run:
                print("   (brightness: dry run, the screen is left as it is)"); return      # practice mode never changes the real screen
            if to1 or to2:
                level = ff.brightness(set_to=int(to1 or to2))
            elif word in ("max", "maximum", "full", "high") or "full" in phrase or "max" in phrase:
                level = ff.brightness(set_to=100)
            elif word in ("min", "minimum", "low"):
                level = ff.brightness(set_to=10)
            elif word == "half":
                level = ff.brightness(set_to=50)
            else:
                darker = bool(down) or word == "down" or any(k in phrase for k in ("dimmer", "darker", "too bright"))
                level = ff.brightness(step=-20 if darker else 20)
            self.acted = level is not None
            self.say(f"Brightness {level} percent." if level is not None else "This screen won't let me change its brightness. Its own buttons will.", "happy" if level is not None else "sad")
            return
        if ff.OUR_MICS.match(plain):
            print(f"\n> {command}")
            mics = ff.microphones(); using = ff.load_settings().get("mic") or f"the {P.os_label} default"
            self.say("I'm on " + using[:30] + ". " + ("Say use microphone and a number: " + ", ".join(f"{n}, {name[:22]}" for n, name in enumerate(mics[:5], 1)) + "." if mics else "I can't see any microphones."), "heard")
            return
        m = ff.OUR_MIC.match(plain)
        if m:
            want = (m.group(1) or m.group(2) or "").strip().lower().rstrip("."); mics = ff.microphones(); pick = None
            number = int(want) if want.isdigit() else ff.NUMS.get(want)
            if number and 1 <= number <= len(mics):
                pick = mics[number - 1]
            elif want in ("default", "windows default", "mac default", "system default", "normal", "usual"):
                pick = ""
            elif want:
                import difflib
                scored = sorted(((max(difflib.SequenceMatcher(None, want, name.lower()).ratio(), 0.9 if want in name.lower() else 0.0), name) for name in mics), reverse=True)
                pick = scored[0][1] if scored and scored[0][0] >= 0.5 else None
            if pick is not None:
                print(f"\n> {command}   (microphone: {pick or 'Windows default'})")
                ff.save_settings({"mic": pick})
                self.say(f"Switching to {pick[:30] or 'the default microphone'}. One moment.", "happy")
                self.restart = bool(self.listener)            # listening starts again on the new microphone
                return
            if mics and re.search(r"microphone|\bmic\b", plain, re.I) and want:
                print(f"\n> {command}")
                self.say("I don't see that microphone. Say list microphones to hear them.", "heard")
                return
        return ff.NOT_MINE

    def _route_watches_docs_mail(self, command, plain):
        # ---- watches, shapes and app maps, site searches, new documents, and replying to or writing an email
        _w = self.window(); front = screen.window_title(_w).lower() if _w else ""
        m = ff.OUR_WATCH.match(plain)
        if m:
            n = m.group(2).lower(); count = float(n) if n.isdigit() else ff._COUNTS.get(n, 1); unit = m.group("unit").lower()
            every = count * (1 if unit.startswith("s") else 3600 if unit.startswith("h") else 60); every = max(20.0, min(6 * 3600.0, every))
            what = re.sub(r"^(?:the |my |on )", "", m.group("what").strip(), flags=re.I); msg = ff.watch_message(m.group("act"))
            hwnd = screen.match_window(what) or screen.guess_window(what)
            print(f"\n> {command}   (watch {what} every {every:g} s" + (f", ask {msg!r} if quiet)" if msg else ", tell me if quiet)"))
            if not hwnd:
                self.say(f"I can't find a window called {what} to watch.", "sad"); return
            if msg and ff.CAREFUL_PLACES.search(screen.window_title(hwnd)):
                msg = None                                     # never type into mail or a checkout on a timer: it will only tell you
            watches = [w for w in (ff.load_settings().get("watches") or []) if w.get("what", "").lower() != what.lower()]
            watches.append({"what": what, "every": every, "say": msg, "next": time.time() + every, "mark": None if self.args.dry_run else self.watch_look(hwnd)[0], "quiet": 0, "runs": 0})
            if not self.args.dry_run: ff.save_settings({"watches": watches})
            span = f"{every / 60:g} minutes" if every >= 60 else f"{every:g} seconds"
            self.say(f"I'll look at {what} every {span}. If nothing has changed" + (f", I'll type \u201c{msg}\u201d there." if msg else ", I'll tell you.") + " Say stop watching to end it.", "happy")
            return
        m = ff.OUR_UNWATCH.match(plain)
        if m:
            what = re.sub(r"^(?:the |my |on )", "", (m.group("what") or "").strip().lower()); watches = list(ff.load_settings().get("watches") or [])
            keep = [] if what in ("", "everything", "all", "it", "that") else [w for w in watches if what not in w.get("what", "").lower()]
            print(f"\n> {command}   (stop watching: {len(watches) - len(keep)} ended)")
            if not self.args.dry_run: ff.save_settings({"watches": keep})
            self.say("Stopped watching." if len(keep) < len(watches) else "I wasn't watching that.", "happy")
            return
        if ff.OUR_WATCHES.match(plain):
            watches = list(ff.load_settings().get("watches") or [])
            self.say(("I'm watching " + "; ".join(f"{w['what']} every {float(w['every']) / 60:g} minutes" + (f", asking {w['say']} if it goes quiet" if w.get('say') else "") for w in watches) + ".") if watches else "I'm not watching anything.", "heard")
            return
        if ff.OUR_MODELS_LIST.match(plain):
            print(f"\n> {command}   (BREPcode model list)")
            if not self.args.dry_run and not brepcode.alive(): brepcode.start()
            fam, cats = brepcode.families() if brepcode.alive() else ([], {})
            if fam:
                self.say(f"BREPcode has {len(fam)} tested designs, in {len(cats)} groups: " + ", ".join(list(cats.values())[:18]) + ". Some of them: " + ", ".join(t for t, _ in fam[:40]) +
                         ". It also makes plain boxes, cylinders, cones, spheres and tubes. Say: make a phone stand in BREPcode.", "heard")
            else:
                self.say("BREPcode is not open, so I can't read its model list. I can still make plain boxes, cylinders, cones, spheres and tubes.", "heard")
            return
        m = ff.OUR_SHAPE_SHOW.match(plain)
        if m and not ff.TUTOR.search(plain) and not re.search(r"\b(?:diagram|chart|flow ?chart|how (?:a|an|the|it)|steps|parts of)\b", plain, re.I):
            shape = brepcode.simple_shape(m.group(1))
            if shape:
                print(f"\n> {command}   (a turning {shape['kind']}: {shape['label']})")
                if not self.args.dry_run:
                    zoomer.model(shape["kind"], shape["dims"], shape["label"], "Say: make it in BREPcode, or close it", ttl=90); self.last_shape = shape; self.acted = True
                    zoomer.bubble("", "happy", ttl=15)
                return
        if getattr(self, "last_shape", None) and self.last_shape.get("code") and re.match(r"^(?:make|build|open|put) (?:it|that|this)(?: (?:in|into) brep ?code)?$|^(?:in )?brep ?code$", plain, re.I):
            shape = self.last_shape; print(f"\n> {command}   (BREPcode: {shape['label']})")
            if not self.args.dry_run:
                zoomer.spot_clear()
                if not brepcode.alive(): self.say("Opening BREPcode.", "working"); brepcode.start()
                if brepcode.alive():
                    out = brepcode.call("set_code", code=shape["code"] or "", name=shape["label"].split(":")[0]); brepcode.call("fit", timeout=10)
                    hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
                    if hb: screen.activate(hb); self.forced = hb
                    self.brep_reply(out, f"{shape['label']}, in BREPcode.")
                else:
                    self.say("I couldn't reach BREPcode. Is it installed?", "sad")
            return
        if re.match(r"^(?:close|hide|clear|stop)(?: the| that)? (?:model|shape|preview|spinning .*)$", plain, re.I) and zoomer.showing() == "model":
            zoomer.spot_clear(); zoomer.bubble("", "happy", ttl=10); return
        if ff.OUR_VISION.match(plain) or ff.OUR_VISION_OFF.match(plain):
            on = bool(ff.OUR_VISION.match(plain))
            if not self.args.dry_run: screen.VISION = on; ff.save_settings({"vision": on})
            print(f"\n> {command}   (vision mode {'on' if on else 'off'})")
            self.say("Vision mode is on. I work from what I can see, and click where the words are." if on else "Vision mode is off. I'm reading apps the usual way again.", "happy")
            return
        if ff.OUR_MAPDOC.match(plain) and not getattr(self, "last_map", None):
            maps = os.path.join(os.path.expanduser("~"), "Pictures", "Bubbl", "maps")
            latest = max((os.path.join(maps, d) for d in os.listdir(maps)), key=os.path.getmtime, default=None) if os.path.isdir(maps) else None
            if latest and os.path.exists(os.path.join(latest, "map.docx")): self.last_map = latest          # the most recent map, from an earlier run
            else:
                print(f"\n> {command}"); self.say("I haven't mapped an app yet. Say map this app first, and I'll write it up as a document.", "heard"); return
        if ff.OUR_MAPDOC.match(plain) and getattr(self, "last_map", None):
            doc = os.path.join(self.last_map, "map.docx")
            print(f"\n> {command}   (the map as a document)")
            if os.path.exists(doc):
                if not self.args.dry_run: os.startfile(doc)
                self.say("Here is the document: every screen, with its picture, tabs and columns.", "happy")
            else:
                self.say("The map is in its folder, but I could not make a Word document of it here.", "sad")
            return
        m = ff.OUR_SITE_SEARCH.match(plain)
        if m:
            site, q = ((m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3)))
            import urllib.parse
            print(f"\n> {command}   (search {site}: {q})")
            if not self.args.dry_run:
                self.open_url(ff.SITE_SEARCH[site.lower()].format(q=urllib.parse.quote_plus(q.strip()))); self.acted = True
            self.say(f"Searching {site.title()} for {q}.", "happy")
            return
        m = ff.OUR_NEW_DOC.match(plain)
        if m:
            kind = (m.group(1) or m.group(2)).lower(); print(f"\n> {command}   (new Google {kind})")
            if not self.args.dry_run:
                self.open_url(ff.NEW_DOCS[kind]); self.acted = True
            self.say(f"A new {kind} is opening.", "happy")
            return
        m = ff.OUR_REPLY.match(plain)
        if m and ff.MAIL_WINDOWS.search(front):
            reply, els = self.mail_part(_w, ("reply",), ("button", "menuitem", "link"))
            if reply is not None:
                print(f"\n> {command}   (reply: {(m.group('body') or '')[:50]})")
                if not self.args.dry_run:
                    out = self.execute({"do": "click", "id": reply["id"], "risky": False}, els)
                    if not out.startswith(("cancelled", "failed")) and m.group("body"):
                        box, els = self.mail_part(_w, ("message body", "message", "page 1 content"), ("edit", "document"), wait=5.0)
                        if box is not None:
                            l, t, r, b = box["rect"]; hands.glide_to((l + r) // 2, t + min(60, (b - t) // 2), 0.15); hands.click(); time.sleep(0.25)
                            text = m.group("body").strip(); text = text[:1].upper() + text[1:] + ("" if text[-1:] in ".!?" else ".")
                            hands.type_text(text); self.acted = True
                    self.say("Ready to review. Say send it when you are happy with it.", "happy")
                return
        m = ff.OUR_EMAIL.match(plain)
        if m and not ff.TUTOR.search(plain):
            to = (m.group("to") or m.group("to2") or "").strip()
            nm = mailfields.NEW.match(plain.strip(" .!?"))
            subj = (nm.group("subject") or "") if nm else ""
            if nm and nm.group("to"):
                to = nm.group("to")
            if self.compose_email(to, (m.group("body") or (nm.group("body") if nm else "") or "").strip(), command, subject=subj):
                return
        if ff.OUR_SENDIT.match(plain) and ff.MAIL_WINDOWS.search(front):
            send, els = self.mail_part(_w, ("send",), ("button", "splitbutton"))
            if send is not None:
                print(f"\n> {command}   (send the email: asks first)")
                if not self.args.dry_run:
                    out = self.execute({"do": "click", "id": send["id"], "risky": True}, els)        # mail always waits for a yes
                    self.say("Sent." if not out.startswith(("cancelled", "failed")) else "Not sent.", "happy" if not out.startswith(("cancelled", "failed")) else "sad")
                return
        self.brep_open = ("brepcode" in front or "brepcode" in plain.lower()) and brepcode.alive()      # its app is in front (or named) and its bridge answers
        return ff.NOT_MINE

    def _route_files(self, command, plain):
        # ---- BREPcode's own words, moving windows, folders and files
        if self.brep_open and self.brep_local(plain, command):
            return
        m = ff.OUR_MOVE.match(plain)
        if m and (m.group(1) or "this").lower() not in ("slide", "slides", "the slide", "cursor", "mouse", "pointer", "bubble"):
            print(f"\n> {command}")
            return self.move_window(m.group(1).strip(), m.group(2), m.group(3))
        m = ff.OUR_HOME.match(plain)
        if m:
            print(f"\n> {command}")
            which = next(g for g in m.groups() if g)
            return self.open_folder(ff.home_folder(which), which.title())
        if ff.OUR_UP.match(plain) and ff.explorer_at(screen.foreground_window())[0] is not None:
            print(f"\n> {command}   (up a folder)")
            if not self.args.dry_run: hands.press("alt+up" if P.name == "win" else "ctrl+home")      # (Cmd+Up on a Mac)
            return
        m = ff.OUR_FOLDER.match(plain)
        if m and not ff.TUTOR.search(plain):
            asked = (m.group(1) or m.group(2)).strip(); path = ff.find_place(asked, self.roots(), folders=True)
            if path:
                print(f"\n> {command}")
                return self.open_folder(path, os.path.basename(path))
            if m.group(1):                                   # they said "folder", so it is one: say it was not found rather than guess at an app
                print(f"\n> {command}"); self.say(f"I couldn't find a folder called {asked}.", "sad"); return
        m = ff.OUR_FILE.match(plain)
        if m and not everyday.whole(plain) and len(ff.clauses(plain)) == 1 and not apps.find(plain[5:] if plain.lower().startswith("open ") else plain):
            kind = m.group(2).lower(); path = ff.find_place(m.group(1), self.roots(), folders=False, exts=ff.KINDS_OF_FILE[kind])
            path = path or ff.recent_file(m.group(1), ff.KINDS_OF_FILE[kind])       # not in the usual folders: something opened lately, wherever it is kept
            path = path or ff.indexed_file(m.group(1), ff.KINDS_OF_FILE[kind])      # or anywhere at all, through the search index Windows keeps
            if path:
                where = re.match(r"^(?:find|where(?:'s| is)|locate|show me where)\b", plain, re.I)
                print(f"\n> {command}\n   -> {'show' if where else 'open'} file {path}")
                if not self.args.dry_run:
                    if where:                                                # "find my tax return pdf": show where it is, with it picked out
                        subprocess.Popen(["explorer", "/select,", path]); self.say(f"Here it is, in {os.path.basename(os.path.dirname(path))}.", "happy")
                    else:
                        self.say(f"Opening {os.path.splitext(os.path.basename(path))[0]}.", "working"); os.startfile(path)
                    self.acted = True
                return
            if kind != "file":
                print(f"\n> {command}"); self.say(f"I couldn't find a {kind} called {m.group(1)}.", "sad"); return
        return ff.NOT_MINE

    def _route_settings(self, command, plain):
        # ---- pop-ups, basic or AI mode, mute, setup and names, my own accounts, usage, links, the spotlight, presence
        if ff.OUR_POPUP.match(plain):
            print(f"\n> {command}")
            hwnd = self.window()
            if not (hwnd and self.clear_popups(hwnd)):
                hands.press("escape")                          # nothing with a close button: Escape is what a person would try
                zoomer.bubble("", "happy", ttl=15)
            return
        if ff.OUR_WAKEMODE.match(plain) or ff.OUR_PTTMODE.match(plain) or ff.OUR_BOTHMODE.match(plain):
            mode = "ptt" if ff.OUR_PTTMODE.match(plain) else "both" if ff.OUR_BOTHMODE.match(plain) else "wake"
            key = ff.ptt_key(ff.load_settings())[1]
            print(f"\n> {command}   (listening: {mode})")
            ff.save_settings({"mode": mode})                           # the listening loop switches over within a second
            self.say({"ptt": f"Push to talk: hold {key} while you speak.", "wake": "Wake phrase: say Hey Bubbl, then what you want.",
                      "both": f"Listening: Hey Bubbl or hold {key}."}[mode], "happy")
            return
        if ff.OUR_BASIC.match(plain) or ff.OUR_AI.match(plain):
            on = bool(ff.OUR_AI.match(plain))
            cfg = ff.load_settings()
            if on and not (cfg.get("brain_url") or cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY")):
                print(f"\n> {command}   (AI mode needs a key: opening Settings)")      # never into a mode that can't work
                self.say("AI mode needs a key, I'll open Settings.", "heard")
                zoomer.panel("settings", section="ai")
                return
            print(f"\n> {command}   ({'AI on' if on else 'basic mode'})")
            ff.save_settings({"ai": on, "key_ok": None})
            ok, note = ff.announce_brain()                          # flashes the colour of what is now in charge
            if not on:
                self.say("Basic mode. No AI, nothing sent anywhere. Say AI mode to switch back.", "heard")
            elif ok:
                self.say(f"AI mode, using {note}.", "happy")
                last = getattr(self, "needs_ai", None); self.needs_ai = None
                if last and time.monotonic() - last[1] < 180 and self.confirm("Want me to try that again"):
                    print(f"   (again, now with AI: {last[0]})"); self.run(last[0])        # what just got "that one needs AI"
            else:
                self.say("AI mode is on, but no model is connected. Add a key in my settings." if note == "no key" else f"AI mode is on, but it is not connected: {note}.", "sad")
            return
        if ff.OUR_MUTE.match(plain):
            print(f"\n> {command}   (muted)")
            ff.save_settings({"muted": True})
            zoomer.topic = None
            zoomer.bubble("Muted", "muted", ttl=20, mark="muted")             # the word, then the crossed-out microphone; how to undo it is on hover
            self.text_until = time.monotonic() + 5
            return
        if command == ff.SETUP or ff.OUR_SETUP.match(plain):
            self.setup()
            return
        if re.match(r"^(?:practice|learn|train)(?: (?:my|your))? name$", plain.strip(" .!?"), re.I):
            command = ff.NAMEJOB
        if command == ff.NAMEJOB:
            self.learn_name(ff.load_settings().get("name") or "")
            return
        m = ff.OUR_NAME.match(plain.strip(" .!?"))
        if m and not ff.NOT_A_NAME.match(m.group("name")):
            name = " ".join(w[:1].upper() + w[1:] for w in m.group("name").split())
            print(f"\n> {command}   (my name: {name})")
            if self.args.dry_run:
                return
            self.learn_name(name)
            return
        if ff.OUR_NAME_RESET.match(plain.strip(" .!?")) and re.search(r"name|bubbl|bubble", plain, re.I):
            print(f"\n> {command}   (my name: Bubbl again)")
            if not self.args.dry_run:
                ff.save_settings({"name": "", "name_heard": [], "name_trained": ""}); voice.set_name("")
            self.say("Okay, I'm Bubbl again. Say Hey Bubbl.", "happy")
            return
        if ff.OUR_WHATNAME.match(plain.strip(" .!?")):
            print(f"\n> {command}   (my name)")
            n = voice.wake_name()
            self.say(f"I'm {n}. Say Hey {n}, then what you want." + ("" if n != "Bubbl" else " You can give me a name of your own: say, call yourself, and the name."), "happy")
            return
        m = ff.OUR_MINE.match(plain)
        mine = ff.load_settings().get("mine", {}) if m else {}
        kind = {"e-mail": "email", "mail": "email", "inbox": "email"}.get(m.group(1).lower(), m.group(1).lower()) if m else ""
        if m and mine.get(kind):
            print(f"\n> {command}   (your {kind} is {mine[kind]})")
            acct = str(ff.load_settings().get("gmail_account") or "").strip()
            if kind == "email" and acct and re.search(r"gmail", str(mine[kind]), re.I):
                import urllib.parse
                if not self.args.dry_run:
                    self.open_url(f"https://mail.google.com/mail/?authuser={urllib.parse.quote(acct)}#inbox"); self.acted = True
                self.say(f"Your {acct} inbox.", "happy"); return          # the Gmail account chosen in Settings, not whichever the browser picks
            self.open_thing("open", mine[kind])           # chosen in setup: no hunting, no model
            return
        m = ff.OUR_MAP.match(plain)
        if m:
            print(f"\n> {command}")
            self.map_app(next((g for g in m.groups() if g), "").strip())
            return
        if ff.OUR_USAGE.match(plain):
            print(f"\n> {command}")
            log = ff.load_usage(); day = log.get("days", {}).get(time.strftime("%Y-%m-%d"), {}); last = log.get("last", {}); total = log.get("total", {})
            if not total:
                self.say("Nothing yet. Simple commands use no tokens at all.", "heard")
                return
            some = day.get("unpriced", 0)                       # requests to a model whose price Bubbl doesn't know: said, not guessed
            self.say(f"Today: {day.get('in', 0) + day.get('out', 0):,} tokens, about {ff.money(day.get('cost', 0.0))}"
                     + (f", not counting {some} request{'s' if some != 1 else ''} whose price I don't know" if some else "") + ". "
                     f"Last request: {last.get('in', 0) + last.get('out', 0):,}. All time: about {ff.money(total.get('cost', 0.0))}.", "heard")
            return
        if ff.OUR_LINK.match(plain):
            print(f"\n> {command}")
            zoomer.bubble("Checking the connection", "thinking", ttl=30)
            ok, note = (False, "basic mode") if ff.brain_kind() == "basic" and not ff.load_settings().get("ai", True) else ff.check_brain()
            zoomer.tint = ff.BRAIN_TINT[ff.brain_kind()]
            self.say("I'm in basic mode: no AI. Say AI mode to switch." if note == "basic mode" else f"Yes. Connected to {note}." if ok else ("No model is connected. Add a key in my settings." if note == "no key" else f"Not connected: {note}."), "happy" if ok else "sad")
            return
        if ff.OUR_SPOT_CLEAR.match(plain):
            print(f"\n> {command}")
            zoomer.spot_clear()
            zoomer.bubble("", "happy", ttl=15)
            return
        for rx, combo, line in ff.OUR_SCREENS:
            if rx.match(plain):
                print(f"\n> {command}   ({combo})")
                if "shift" in combo and self.window():
                    screen.activate(self.window())      # it is the window in front that moves
                    time.sleep(0.15)
                hands.press(combo)
                self.say(line, "happy")
                return
        m = ff.OUR_PRESENCE.match(plain)
        if m:
            print(f"\n> {command}")
            now = ff.presence(); g = m.groupdict()
            lvl = (int(m.group(1)) if m.group(1).isdigit() else ff._NUM[m.group(1).lower()]) if m.group(1) else 0 if g["bg"] else 1 if g["quiet"] else 2 if g["normal"] else 3 if g["show"] else 4 if g["face"] else min(4, now + 1) if g["more"] else max(0, now - 1)
            ff.save_settings({"presence": lvl}); zoomer.presence = lvl
            self.say(("Out of sight. I'll work in the background and tell you when I'm done.", "Quiet. I'll stay where you are and say each step here.",
                      "Normal. I'll bring the app forward and point at what I press.", "Show me. I'll zoom in closer on every step.",
                      "Front and centre. Full screen, biggest zoom.")[lvl], "happy")
            self.acted = True
            return
        m = ff.OUR_SIMPLE.match(plain)
        if m:
            on = not re.search(r"\b(?:off|stop|normal|full|longer|more detail|detailed)\b", plain, re.I)
            print(f"\n> {command}   (simple replies {'on' if on else 'off'})")
            if not self.args.dry_run:
                ff.save_settings({"simple": on})
            self.say("Simple replies on." if on else "Simple replies off. I'll give you the full answer again.", "happy")
            return
        return ff.NOT_MINE

    def _route_videos(self, command, plain):
        # ---- videos (Gemini Omni Flash; Veo is shut down): words, the screen, a file, the webcam, or the last picture.
        # They take minutes and cost money, so: the price first and a yes, then they are made on a thread while you keep working.
        if videos.STATUS.match(plain):
            print(f"\n> {command}   (can it make videos)")
            if self.args.dry_run:
                return
            ok, words = videos.check()
            self.say(words, "happy" if ok else "heard")
            return
        if videos.wanted(plain):
            src = videos.source(plain); secs, aspect, res = videos.settings_from(plain)
            print(f"\n> {command}   (make a video{' from the ' + src if src else ''}: {secs} s, {aspect}, {res})")
            if self.args.dry_run:
                return
            if not videos.key():
                zoomer.panel("settings", "pictures")
                self.say("Making videos needs a Google Gemini key on the paid tier. I opened Settings: paste it under AI and API keys, Google Gemini API key.", "heard"); return
            if getattr(self, "_video_busy", False):
                self.say("I'm still making the last video. I'll tell you when it's ready.", "heard"); return
            ref = ""
            if src == "screen":
                ref = images.grab_screen()
            elif src == "camera":
                ref, why = images.grab_camera()
                if not ref:
                    self.say(f"No webcam picture: {why}.", "sad"); return
            elif src == "file":
                ref = images.clipboard_picture()
                if not ref:
                    self.say("Copy a picture file first, then ask again.", "heard"); return
            elif src == "last":
                ref = images.latest()
                if not ref or not os.path.exists(ref):
                    self.say("There's no picture to animate yet. Make one first, or say what the video should show.", "heard"); return
            prompt = videos.ref_prompt(plain, src) if ref else plain
            if ff.load_settings().get("ai_spend", "free") == "ask":
                if not self.confirm(f"A {secs} second {res} video costs {videos.price_words(secs, res)} on your Google bill"):
                    self.say("Okay, no video.", "heard"); return
            else:
                print(f"   (spending freely: {videos.price_words(secs, res)})"); zoomer.tag(f"Video: {videos.price_words(secs, res)} on your Google bill", ttl=10)
            self._video_busy = True
            win = zoomer.in_window()                               # in the bubble by default; its own window only when asked

            def make_video(prompt=prompt, ref=ref, secs=secs, aspect=aspect, res=res, asked=plain, win=win):
                try:
                    t_made = time.monotonic()
                    if win:
                        zoomer.video("busy", prompt=asked, note="Starting...")
                    else:
                        zoomer.media("busy", "video", prompt=asked, note="Making the video")
                    def progress(t):
                        left = f"{int(t) // 60}:{int(t) % 60:02d}"
                        if win:
                            zoomer.video("busy", prompt=asked, note=f"Google is making it: {left} so far")
                            if not self.listener or not self.listener.busy.is_set():
                                zoomer.bubble(f"Video {left}", "thinking", ttl=8)
                    path, why = videos.make(prompt, ref or None, secs, aspect, res, progress=progress)
                    if path:
                        if win:
                            zoomer.video("show", path, prompt=asked)
                        else:
                            zoomer.media("show", "video", path, prompt=asked, note=f"Made in {time.monotonic() - t_made:.0f} s. Plays on a loop, without sound.")
                        self.say("Your video is ready.", "happy")
                    else:
                        if win:
                            zoomer.video("error", prompt=asked, note=f"I couldn't make the video: {why}.")
                        else:
                            zoomer.media("clear")
                        self.say(f"I couldn't make the video: {why}.", "sad")
                finally:
                    self._video_busy = False
            threading.Thread(target=make_video, daemon=True).start()
            self.acted = True
            self.say("Making it. Videos take a minute or more, so keep working; I'll tell you when it's ready.", "happy")
            return
        return ff.NOT_MINE

    def _route_pictures(self, command, plain):
        # ---- pictures, made with a Gemini key kept for that one job
        if images.SET_KEY.match(plain):
            print(f"\n> {command}   (images key from the clipboard)")
            if self.args.dry_run:
                return
            got = (hands._clip_text() or "").strip()
            if not got or " " in got:
                self.say("Copy your Gemini key first, then say: use the key I copied for pictures. You can get one free at aistudio.google.com.", "heard"); return
            zoomer.bubble("Checking the Gemini key", "thinking", ttl=20)
            ok, words = images.setup(got, ff.save_settings)
            if ok:
                ff.save_settings({"image_key": turbo.protect(got)})
                try:
                    hands._clip_set(hands.CF_TEXT, " ", private=True)
                except Exception:
                    pass
            self.say(words + (" I cleared the key off the clipboard." if ok else ""), "happy" if ok else "sad")
            return
        if images.STATUS.match(plain):
            print(f"\n> {command}")
            cfg = ff.load_settings()
            self.say(f"Yes, with {(cfg.get('image_model') or 'Gemini').split('/')[-1]}." if images.ready(cfg) else "Not yet. Paste a Gemini key in Settings, under AI and API keys, Google Gemini API key.", "heard")
            return
        if images.OPEN.match(plain):
            print(f"\n> {command}   (open the picture maker)")
            if self.args.dry_run:
                return
            ok = images.ready()
            zoomer.picture("open", note="" if ok else images.NO_KEY)
            self.say("Type or say what you want. You can start from the screen, a file or the webcam." if ok else "You'll need a Gemini key first. Paste it in Settings, under AI and API keys, Google Gemini API key.", "heard")
            return
        if images.wanted(plain) or images.editing(plain):
            src = images.reference(plain)
            edit = not src and images.editing(plain) and not images.wanted(plain)
            print(f"\n> {command}   ({'change the picture' if edit else 'make a picture' + (' from the ' + src if src else '')}: {plain[:60]})")
            if self.args.dry_run:
                return
            if not images.ready():
                zoomer.panel("settings", "pictures")
                self.say("Making pictures needs a Google Gemini key. I opened Settings: paste it under AI and API keys, Google Gemini API key.", "heard")
                return
            ref = ""
            if src == "screen":
                ref = images.grab_screen()                      # before the bubble says anything, so it is the screen as you saw it
                if not ref:
                    self.say("I couldn't grab the screen.", "sad"); return
            elif src == "camera":
                zoomer.bubble("Looking through the webcam", "thinking", ttl=10)
                ref, why = images.grab_camera()
                if not ref:
                    self.say(f"No webcam picture: {why}.", "sad"); return
            elif src == "file":
                ref = images.clipboard_picture()
                if not ref:
                    zoomer.picture("pick", prompt=plain)
                    self.say("Pick the picture in the window, or drop one on it, then press Make the picture. Or copy a picture file and ask again.", "heard")
                    return
            zoomer.bubble("Changing the picture" if edit else "Making the picture", "thinking", ttl=150)
            win = zoomer.in_window(); t_made = time.monotonic()       # in the bubble by default; its own window only when asked
            if win:
                zoomer.picture("busy", prompt=plain, ref=ref)
            else:
                zoomer.media("busy", "picture", prompt=plain, note="Changing the picture" if edit else "Making the picture")
            prompt = f"Change this picture: {plain}" if edit else images.ref_prompt(plain, src) if ref else plain
            path, words = images.generate(prompt, edit_from=images.last["path"] if edit else None, save=ff.save_settings, refs=[ref] if ref else None)
            if not path:
                if win:
                    zoomer.picture("error", prompt=plain, note=f"I couldn't make that picture: {words}.", ref=ref)
                else:
                    zoomer.media("clear")
                self.say(f"I couldn't make that picture: {words}.", "sad"); return
            try:
                from PIL import Image
                with Image.open(path) as im:
                    clips.add_image(im, src="Gemini picture")
            except Exception as e:
                print(f"   (not added to My clips: {e})")
            if win:
                zoomer.picture("show", path, prompt=plain, note=words, ref=ref)
            else:
                zoomer.media("show", "picture", path, prompt=plain, note=f"Made in {time.monotonic() - t_made:.0f} s")
            self.acted = True
            self.say("Here it is. Say make it, to change it. It's in My clips too.", "happy")
            return
        return ff.NOT_MINE

    def _route_jev(self, command, plain):
        # ---- JEV mode: a decision model for quick calls (which control, was that for me)
        if jev.SET_KEY.match(plain) or jev.SET_ACCOUNT.match(plain):
            print(f"\n> {command}   (JEV mode: {'account id' if jev.SET_ACCOUNT.match(plain) else 'key'} from the clipboard)")
            if self.args.dry_run:
                return
            got = (hands._clip_text() or "").strip()
            if not got or " " in got or len(got) > 400:
                self.say("Copy it first, then say that again.", "heard"); return
            if jev.SET_ACCOUNT.match(plain):
                if not re.fullmatch(r"[0-9a-f]{32}", got):
                    self.say("That doesn't look like a Cloudflare account id. It is 32 letters and numbers, on your Cloudflare dashboard.", "heard"); return
                ff.save_settings({"cf_account": got})
                key = jev._unprotect(ff.load_settings().get("jev_key", "")) if ff.load_settings().get("jev_key") else ""
                if not key:
                    self.say("Got the account id. Now copy your Cloudflare API token and say: use the key I copied for Jev.", "happy"); return
                ok, words = jev.setup(key, ff.save_settings, provider="cloudflare-clef", account=got)
                self.say(words, "happy" if ok else "sad"); return
            zoomer.bubble("Checking the key", "thinking", ttl=20)
            ok, words = jev.setup(got, ff.save_settings, account=ff.load_settings().get("cf_account", ""))
            ff.save_settings({"jev_key": turbo.protect(got)})                    # kept either way: an account id may still be on its way
            try:
                hands._clip_set(hands.CF_TEXT, " ", private=True)
            except Exception:
                pass
            self.say(words + " I cleared it off the clipboard.", "happy" if ok else "sad")
            return
        m = jev.SWITCH.match(plain)
        if m:
            print(f"\n> {command}")
            off = "off" in ((m.group("a") or "") + (m.group("b") or "")).lower() or (m.group("c") or "").lower() == "stop using"
            ff.save_settings({"jev": not off})
            if off:
                self.say("JEV mode is off.", "happy")
            elif jev.config():
                self.say("JEV mode is on. I'll make quick calls with it, and ask the main model when it isn't sure.", "happy")
            else:
                self.say("JEV mode needs a key. Copy your TypeSafe key or Cloudflare token, then say: use the key I copied for Jev.", "heard")
            return
        if jev.STATUS.match(plain):
            print(f"\n> {command}"); c = jev.config()
            name = {"typesafe": "TypeSafe's Jev", "cloudflare-clef": "Cloudflare's Clef", "cloudflare-jev": "Jev through Cloudflare"}.get(c[0], "") if c else ""
            self.say((f"JEV mode is on, with {name}." + (f" The last call took {jev.last['ms']:.0f} milliseconds." if jev.last["used"] else "")) if c else "JEV mode isn't set up.", "heard")
            return
        return ff.NOT_MINE

    def _route_turbo_memory(self, command, plain):
        # ---- turbo: a second, very fast chat model beside the main one
        if turbo.SET.match(plain):
            print(f"\n> {command}   (turbo key from the clipboard)")
            if self.args.dry_run:
                return
            key = (hands._clip_text() or "").strip()
            if not key or " " in key or len(key) > 300 or not turbo.provider_of(key):
                self.say("Copy the key first, then say: use the key I copied for turbo. It works with Groq, Cerebras, Gemini, OpenRouter, xAI, OpenAI and Anthropic keys.", "heard")
                return
            zoomer.bubble("Checking the turbo key", "thinking", ttl=20)
            ok, words = turbo.setup(key, ff.save_settings)
            if ok:
                ff.save_settings({"turbo_key": turbo.protect(key), "turbo": True})
                try:
                    hands._clip_set(hands.CF_TEXT, " ", private=True)   # the key does not stay on the clipboard
                except Exception:
                    pass
                turbo.warm()
            print(f"   ({words})")
            self.say(words + (" I cleared the key off the clipboard." if ok else ""), "happy" if ok else "sad")
            return
        m = turbo.SWITCH.match(plain)
        if m:
            print(f"\n> {command}")
            off = "off" in ((m.group("a") or "") + (m.group("b") or "")).lower() or (m.group("c") or "").lower() == "stop using"
            if off:
                ff.save_settings({"turbo": False}); self.say("Turbo is off. The main model does everything again.", "happy"); return
            ff.save_settings({"turbo": True}); tb = turbo.lane()
            if tb:
                turbo.warm(); self.say(f"Turbo is on: {tb[3]}, {tb[1]}. Quick requests and look-ups go to it.", "happy")
            else:
                self.say("Turbo needs a fast service's key. Copy one, then say: use the key I copied for turbo.", "heard")
            return
        if turbo.STATUS.match(plain):
            print(f"\n> {command}"); tb = turbo.lane()
            self.say(f"Turbo is on: {tb[3]}, {tb[1]}." if tb else ("Turbo is off." if turbo.key_in_use() else "Turbo isn't set up yet."), "heard")
            return
        m = ff.OUR_PACE.match(plain)
        if m:
            print(f"\n> {command}")
            fast = bool(m.group(1)) or plain.lower() in ("go faster", "speed up", "hurry up")
            ff.save_settings({"pace": "fast" if fast else "show"})
            self.say("Fast mode. I'll barely pause before clicking." if fast else "Back to showing you each click first.", "happy")
            return
        if ff.OUR_LOG.match(plain):
            print(f"\n> {command}")
            path = os.path.join(ff.SESSIONS, time.strftime("%Y-%m-%d"))
            if os.path.isdir(path):
                os.startfile(path)                       # the folder: log.md plus the before and after pictures
                self.say("Here's today's log.", "happy")
            else:
                self.say("Nothing recorded today. Recording is on in dev mode.", "heard")
            return
        m = ff.OUR_SHOT.match(plain)
        if m:
            print(f"\n> {command}")
            self.screenshot(window_only=any(g and g.lower() in ("window", "app") for g in m.groups()))
            return
        if ff.OUR_READ_SCREEN.match(plain):
            print(f"\n> {command}")
            self.read_screen()
            return
        if ff.OUR_BUBBLE_HOME.match(plain):
            print(f"\n> {command}   (bubble back to its usual spot)")
            zoomer.bubble_reset(); self.say("Back in my usual spot.", "happy")
            return
        try: now_pct = int(round(float(ff.load_settings().get("bubble_size", 100))))
        except (TypeError, ValueError): now_pct = 100
        size = ff.bubble_size_wanted(plain, now_pct)
        if size is not None:
            print(f"\n> {command}   (bubble size {size}%)")
            ff.save_settings({"bubble_size": size})
            self.say(f"Bubble size {size}%." + (" That's as big as I go." if size == 200 and now_pct == 200 else " That's as small as I go." if size == 60 and now_pct == 60 else ""), "happy")
            return
        m = ff.OUR_BUBBLE.match(plain)
        if m:
            print(f"\n> {command}")
            want = next(g for g in m.groups() if g).lower()
            want = "clear" if want in ("light", "normal") or want.startswith("see") else want
            ff.save_settings({"bubble": want})
            self.say({"dark": "Dark bubble it is.", "clear": "Back to clear."}.get(want, f"{want.capitalize()} it is."), "happy")
            return
        m = ff.OUR_REMEMBER.match(plain)
        if m:
            print(f"\n> {command}")
            os.makedirs(os.path.dirname(ff.NOTES_FILE), exist_ok=True)
            new = not os.path.exists(ff.NOTES_FILE) or os.path.getsize(ff.NOTES_FILE) == 0
            with open(ff.NOTES_FILE, "a", encoding="utf-8") as f:
                if new: f.write(knowme.MEMORY_HEAD)
                f.write(f"- {m.group(1).strip()}\n")
            self.say("I'll remember that. It's in your memory file: say open my memory file to see it.", "happy")
            return
        if ff.OUR_READBACK.match(plain):
            print(f"\n> {command}")
            text = " ".join(screen.focused_text().split())
            if not text:
                self.say("There's nothing in the box to read.", "heard")
                return
            print(f"   reading back {len(text)} characters")
            shown = max(4.0, min(20.0, len(text) / 11.0))
            self.text_until = time.monotonic() + shown
            zoomer.bubble(text, "heard", ttl=shown + 12)
            if self.mouth and ff.load_settings().get("speak", True):
                self.mouth.say(text[:1200])          # read back is always out loud when speech is on
            return
        if ff.OUR_FORGET.match(plain):
            print(f"\n> {command}")
            if os.path.exists(ff.NOTES_FILE):
                os.remove(ff.NOTES_FILE)
            self.say("Forgotten.", "heard")
            return
        return ff.NOT_MINE
