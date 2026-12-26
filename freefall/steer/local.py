"""Steerer: requests done on the PC by rules, with no model. Keys, system settings, quick notes and other local intents."""
import os
import re
import time
import hands
import screen
from platforms import P
import source
import zoomer
import textmove
import seek
import sysctl
import keyspeak
import quicknotes
import mailfields
import edits
import textedit
import youtube
import freefall as ff


class LocalMixin:
    """Steerer: requests done on the PC by rules, with no model. Keys, system settings, quick notes and other local intents."""

    # ---- decided here, with the context in front of it, instead of by a model clicking about
    def local_intents(self, plain, command):
        p = plain.strip(" .!?")
        hwnd = self.window(); title = screen.window_title(hwnd) if hwnd else ""
        try:
            where = source.where(hwnd) if hwnd and screen.is_browser(hwnd) else ""
        except Exception:
            where = ""
        # 0. browser tabs: close, switch, list (no AI; only in the browser window that was in front)
        if self.tab_intent(p, command, hwnd, title):
            return True
        # 1. a YouTube channel by name
        m = youtube.CHANNEL.match(p)
        if m:
            name = (m.group("name") or m.group("name2")).strip()
            print(f"\n> {command}   (YouTube channel: {name})")
            if self.args.dry_run:
                return True
            url, found = youtube.channel_url(name); self.open_url(url); self.acted = True
            self.say(f"Here's the {name} channel." if found else f"Here are YouTube channels called {name}. Say click the first one, or its name.", "happy")
            return True
        on_yt = youtube.is_youtube(title + " " + where)
        if on_yt and (youtube.COMMENTS.match(p) or youtube.READ.match(p) or youtube.PICK.match(p) or youtube.SORT.match(p)):
            return self.yt_comments(hwnd, p, command)
        # 00. what Bubbl can do, saved answers, the Try it tour, the memory file
        if self.help_words(p, command):
            return True
        # 0. quick notes, the to-do list, a new note in Notepad
        if self.quick_notes(p, command, hwnd, title):
            return True
        # 0a. "find the text that says ...": scroll to it on the page
        m = seek.FIND_TEXT.match(p)
        if m and hwnd and screen.is_browser(hwnd):
            q = m.group("q").strip(" .\"'")
            print(f"\n> {command}   (seek: {q[:50]!r})")
            if self.args.dry_run:
                return True
            ok, secs, why = seek.seek(hwnd, q, self.stopped)
            print(f"   (seek: {'found' if ok else 'not found'} in {secs:.1f} s)")
            self.acted = True; self.say("Here it is." if ok else (why or "I couldn't find it."), "happy" if ok else "sad"); return True
        # 0c. marks on the screen and simple diagrams
        if self.marks_words(p, command, hwnd, title):
            return True
        # 0b. keys said aloud, and the window, mouse and browser actions in plain words
        if self.key_words(p, command, hwnd, title):
            return True
        # 1a. an email being written: its fields, by name, by rules
        if ff.MAIL_WINDOWS.search(title) and self.mail_fields(p, command, hwnd, title):
            return True
        # 1a. basic editing of the box that has the keyboard: rules only, no AI, no mouse
        if self.edit_box(p, command, hwnd, title):
            return True
        # 1b. writing and editing the document in front (Notepad, Word...): no mouse, no arrow keys
        kind, em = textedit.wants(p)
        if kind and hwnd and not screen.is_browser(hwnd):
            text = textmove.uia_text(hwnd)
            editor = bool(re.search(r"notepad|textedit|word|wordpad|\.txt|\.md|\.rtf|document", title, re.I))
            if editor and not (kind == "replace" and not re.search(r"\b" + re.escape(em.group("old").strip()) + r"s?\b", text, re.I) and re.match(r"^(?:change|switch)\b", p, re.I)):
                print(f"\n> {command}   ({kind} in {title[:40]!r})")
                if self.args.dry_run:
                    return True
                if kind != "write" and not text.strip():
                    self.say("There's nothing in this document to change yet.", "heard"); return True
                zoomer.bubble("Writing" if kind in ("write", "add") else "Editing", "thinking", ttl=30)
                new, words = textedit.apply(text, kind, em, ask=self.fast_ask(ff.load_settings(), max_tokens=900))
                if new is None:
                    self.say(words, "sad"); return True
                ok = self.replace_doc(hwnd, new)
                self.acted = True
                self.say((words + " Say undo to take it back.") if ok else "I couldn't put the change in cleanly, so I undid it.", "happy" if ok else "sad")
                return True
        # 2. "paste it" / "paste the comment": the clipboard, into whatever is in front, with Ctrl+V (never retyped)
        if ff.OUR_PASTE_HERE.match(p):
            print(f"\n> {command}   (paste the clipboard into {title[:40]!r})")
            if self.args.dry_run:
                return True
            text = hands._clip_text() or ""
            def has_picture():
                try:
                    from PIL import ImageGrab, Image
                    return isinstance(ImageGrab.grabclipboard(), Image.Image)
                except Exception:
                    return False
            if not text.strip() and not has_picture():
                self.say("There's nothing on the clipboard yet. Copy something first.", "heard"); return True
            if hwnd:
                screen.activate(hwnd); time.sleep(0.2)
            hands.press("ctrl+v"); self.acted = True
            self.say(f"Pasted, {len(text.split())} words." if text.strip() else "Pasted the picture.", "happy"); return True
        # 3. a new note, document, tab or window, and maybe paste into it
        m = ff.OUR_NEW_NOTE.match(p)
        if m:
            what, inside, paste = m.group("app").lower(), (m.group("in") or "").lower(), bool(m.group("paste"))
            print(f"\n> {command}   (new {what}{' in ' + inside if inside else ''}{', then paste' if paste else ''})")
            if self.args.dry_run:
                return True
            text = hands._clip_text() or "" if paste else ""
            if what in ("notepad", "note", "text file") or inside == "notepad":
                problem = textmove.into_app(self, "notepad", text, new=True) if paste and text.strip() else None
                if not paste:
                    np_ = next((h for h, t in screen.list_windows() if t.endswith(("- Notepad", "- TextEdit"))), None)
                    if np_ and (what == "tab" or inside == "notepad"):
                        screen.activate(np_); time.sleep(0.3); hands.press("ctrl+n")          # Windows 11 Notepad: Ctrl+N is a new tab
                    else:
                        os.startfile("notepad.exe") if P.name == "win" else P.new_note()
                    self.acted = True; self.say(f"A new {P.notepad} is ready." + (" Say paste it, to put the clipboard in." if (hands._clip_text() or "").strip() else ""), "happy"); return True
                self.acted = True; self.say(problem or f"Pasted into a new {P.notepad}, {len(text.split())} words.", "sad" if problem else "happy"); return True
            if what in ("tab", "browser tab", "chrome tab", "window"):
                target = hwnd if (hwnd and screen.is_browser(hwnd)) else screen.browser_window()
                if target:
                    screen.activate(target); time.sleep(0.25); hands.press("ctrl+t" if "tab" in what else "ctrl+n"); self.acted = True
                    if paste and text.strip():
                        time.sleep(0.6); hands.press("ctrl+v")
                    self.say("New tab." if "tab" in what else "New window.", "happy"); return True
            if what in ("word document", "document", "doc"):
                problem = textmove.into_app(self, "word", text, new=True)
                self.acted = True; self.say(problem or "A new Word document" + (", with it pasted in." if text.strip() else "."), "sad" if problem else "happy"); return True
        return False

    def key_words(self, p, command, hwnd, title):
        """Keys said aloud ("press alt F4", "control shift T", "windows D") and actions in words ("close this window", "bring back
        that tab", "put this on the other monitor", "park the mouse"). Keys go through execute(), so its guards still apply:
        closing an unsaved file or a mail draft waits for a yes."""
        k = keyspeak
        if k.NEGATIVE.match(p):
            return False                                   # "copy that, over", "save me some time": talk, not a key
        browser = bool(hwnd and screen.is_browser(hwnd))
        m = k.TYPE_SYMBOL.match(p)
        if m:
            sym = k.symbols(m.group("s"), plain_dash=bool(ff.load_settings().get("typing_plain_dash")))
            print(f"\n> {command}   (type the symbol {sym!r})")
            if not self.args.dry_run:
                hands.type_text(sym); self.acted = True
            return True
        ta = k.type_action(p)
        if ta and not k.spoken_keys(p):
            combo, flag = ta
            if flag == "app" and (title.endswith("File Explorer") or hwnd and ff.explorer_at(hwnd)[0] is not None):
                pass                                           # "open a file" in Explorer means something else
            else:
                print(f"\n> {command}   (key: {combo})")
                if flag == "risky" and not self.args.dry_run and not self.confirm(f"About to press Enter to submit this, in {title[:40]}"):
                    self.say("Okay, I didn't submit it.", "heard"); return True
                out = self.execute({"do": "key", "combo": combo, "times": 1}, [])
                if out != "pressed": self.say(f"That didn't work: {out}", "sad")
                return True
        m = k.FIND_ON_PAGE.match(p)
        if m:
            q = (m.group("q") or m.group("q2")).strip()
            print(f"\n> {command}   (key: ctrl+f, then find {q!r})")
            if not self.args.dry_run:
                hands.press("ctrl+f"); time.sleep(0.4); hands.press("ctrl+a"); hands.type_text(q); time.sleep(0.15); hands.press("enter"); self.acted = True
            return True
        if re.match(r"^(?:delete|remove|erase) (?:the )?(?:last|previous) word$", p, re.I) and not self.args.dry_run and edits.Box.focused() is None:
            print(f"\n> {command}   (key: ctrl+backspace)")
            self.execute({"do": "key", "combo": "ctrl+backspace", "times": 1}, []); return True
        if (self.args.dry_run and title.endswith("File Explorer") or hwnd and ff.explorer_at(hwnd)[0] is not None) and self.explorer_job(p, command, hwnd, title):
            return True
        editor = bool(re.search(r"notepad|textedit|word|wordpad|visual studio|code|sublime|\.txt|\.md|\.py|document", title, re.I)) and not browser
        if self.system_words(p, command, hwnd, title):
            return True
        hit = k.spoken_keys(p)
        combo, times = hit if hit else (k.words_action(p, browser, editor), 1)
        if combo and combo in ff.RISKY_KEYS:
            print(f"\n> {command}   (key: {combo}; would ask first: {ff.RISKY_KEYS[combo][9:] if ff.RISKY_KEYS[combo].startswith('About to ') else ff.RISKY_KEYS[combo]})")
            if self.args.dry_run:
                return True
            if not self.confirm(ff.RISKY_KEYS[combo]):
                self.say("Okay, I left it.", "heard"); return True
            hands.press(combo); self.acted = True; return True
        if combo:
            print(f"\n> {command}   (key: {combo}" + (f" x{times})" if times > 1 else ")"))
            out = self.execute({"do": "key", "combo": combo, "times": times}, [])
            self.say("" if out == "pressed" else "Okay, I left it." if out.startswith("cancelled") else f"That didn't work: {out}", "happy" if out == "pressed" else "heard")
            return True
        m = k.DRAG.match(p)
        if m and hwnd:
            src, dst = (m.group("a") or m.group("a2")), (m.group("b") or m.group("b2"))
            if not k.SPOTS.match(dst) and not re.search(r"\b(?:window|app)\b", src, re.I):
                return self.drag_named(hwnd, src, dst, command)
        m = k.FORCE.match(p)
        if m and not re.match(r"^(?:the )?(?:lights?|music|timer|alarm|it all)$", m.group("what"), re.I):
            return self.force_quit(m.group("what"), command)
        if k.PARK.match(p) or k.CENTRE.match(p):
            centre = bool(k.CENTRE.match(p))
            print(f"\n> {command}   ({'centre the mouse' if centre else 'park the mouse'})")
            if not self.args.dry_run:
                from platforms import P
                l, t, r, b = P.work_area(P.monitor_at(*hands.cursor()))
                x, y = (((l + r) // 2, (t + b) // 2) if centre else (r - 4, t + (b - t) * 3 // 4))      # the right edge, not a corner (a corner can show the desktop)
                hands.glide_to(x, y, 0.2); self.acted = True
            self.say("", "happy"); return True
        m = k.HSCROLL.match(p)
        if m:
            d = m.group("d").lower(); print(f"\n> {command}   (scroll {d})")
            if not self.args.dry_run:
                for _ in range(3):
                    hands.over(self.window(), lambda: hands.hwheel(240 if d == "right" else -240)); time.sleep(0.05)
                self.acted = True
            return True
        m = k.MOUSE.match(p)
        if m:
            how = m.group("how").lower().replace("-", " ").replace("left click", "click").replace("single click", "click")
            what = (m.group("what") or "").strip()
            here = bool(k.HERE.match(what))
            if how == "click":
                return False                                   # a plain click: the usual route (here, or by name, "in the test pad" and all)
            print(f"\n> {command}   ({how}{' here' if here else ': ' + what})")
            if self.args.dry_run:
                return True
            if not here:
                els = screen.read(hwnd) if hwnd else []
                import brain
                got = brain.match(what, els) if els else None
                el = got[0] if isinstance(got, tuple) else got
                score = got[1] if isinstance(got, tuple) else 1.0
                if not el or score < 0.5:
                    self.say(f"I can't find {what} on the screen.", "sad"); return True
                l, t, r, b = el["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.18); time.sleep(0.08)
            if how == "hover":
                self.acted = True; self.say("", "happy"); return True
            {"click": hands.click, "double click": hands.double_click, "right click": hands.right_click, "middle click": hands.middle_click}[how]()
            self.acted = True; self.say("", "happy"); return True
        return False

    def system_words(self, p, command, hwnd, title):
        """Volume, the microphone, which speaker plays, Wi-Fi and Bluetooth (after a yes), YouTube's own keys, a call's mute,
        camera and leave keys, and a calendar event (the form filled in, saved only after a yes)."""
        k = keyspeak
        say = lambda words, mood="happy": self.say(words, mood)
        m = k.VOL_GO.match(p)
        if m:
            combo = "volumeup" if m.group("d").lower() in ("up", "louder") else "volumedown"
            print(f"\n> {command}   (key: {combo} x4)")
            if not self.args.dry_run:
                for _ in range(4): hands.press(combo); time.sleep(0.03)
                self.acted = True
            return True
        m = k.VOL_NOTCH.match(p)
        if m:
            combo = "volumeup" if m.group("d").lower() == "up" else "volumedown"
            print(f"\n> {command}   (key: {combo} x2)")
            if not self.args.dry_run:
                for _ in range(2): hands.press(combo); time.sleep(0.03)
                self.acted = True
            return True
        if k.VOL_READ.match(p):
            lvl, muted = sysctl.volume() if not self.args.dry_run else (0, False)
            print(f"\n> {command}   (volume is {lvl}{', muted' if muted else ''})")
            say(f"The volume is at {lvl} percent" + (", and muted." if muted else "."), "heard"); return True
        if k.SNIP.match(p):
            print(f"\n> {command}   (key: win+shift+s)")
            if not self.args.dry_run:
                hands.press("win+shift+s"); self.acted = True
            return True
        m = k.RADIO.match(p)
        if m:
            kind_said = (m.group("k1") or m.group("k2") or m.group("k3")).lower()
            kind = "Bluetooth" if "blue" in kind_said else "WiFi"; name = "Bluetooth" if kind == "Bluetooth" else "Wi-Fi"
            on = (m.group("a") or m.group("b") or ("on" if (m.group("c") or "").lower() == "enable" else "off")).lower() == "on"
            print(f"\n> {command}   (would ask first: turn {name} {'on' if on else 'off'})")
            if self.args.dry_run:
                return True
            if not on and kind == "WiFi":
                warn = " Bubbl's AI and anything online will stop working until it's back on."
            elif not on:
                warn = " Bluetooth earbuds, mice and keyboards will disconnect."
            else:
                warn = ""
            if self.args.dry_run:
                return True                                    # practice mode: never the real radios
            if not self.confirm(f"About to turn {name} {'on' if on else 'off'}.{warn}"):
                say("Okay, I left it as it is.", "heard"); return True
            out = sysctl.set_radio(kind, on); now = sysctl.radios().get(kind, "")
            ok = now.lower() == ("on" if on else "off"); self.acted = True
            say(f"{name} is {'on' if on else 'off'}." if ok else f"{P.system} didn't let me switch {name}. Its switch is in Settings, Network.", "happy" if ok else "sad"); return True
        if youtube.is_youtube(title):
            for rx, combo in k.YT_KEYS:
                if rx.match(p):
                    print(f"\n> {command}   (key: {combo})")
                    if not self.args.dry_run:
                        screen.activate(hwnd); time.sleep(0.1); hands.press(combo); self.acted = True
                    return True
        if k.AUDIO_LIST.match(p):
            print(f"\n> {command}   (audio outputs)")
            if self.args.dry_run:
                return True
            outs = sysctl.devices(); mics = sysctl.devices(1)
            say("Sound plays on: " + "; ".join(n + (" (now)" if d else "") for _, n, d in outs) + ". Microphones: " + "; ".join(n + (" (now)" if d else "") for _, n, d in mics) + ".", "heard")
            return True
        m = k.AUDIO_SET.match(p)
        if m:
            want = (m.group("d") or m.group("d2") or m.group("d3")).strip()
            print(f"\n> {command}   (audio output: {want})")
            if self.args.dry_run:
                return True
            did, name = sysctl.best_device(want)
            if not did:
                say(f"I can't find a speaker called {want}. Say what are my audio outputs.", "sad"); return True
            sysctl.set_default(did); self.acted = True
            say(f"Sound now plays on {name}.", "happy"); return True
        m = k.MIC.match(p)
        if m:
            mute = (m.group("v") or "").lower() == "mute" or (m.group("o") or "").lower() == "off"
            app = k.call_app(title)
            print(f"\n> {command}   (microphone: {'mute' if mute else 'unmute'}{' in ' + app if app else ''})")
            if self.args.dry_run:
                return True
            if app:
                hands.press(k.CALL_APPS[app]["mic"]); self.acted = True
                say("Toggled your mic in the call.", "happy"); return True
            sysctl.set_mic_mute(mute); self.acted = True
            say("Your mic is muted for every app, so I can't hear you either. Unmute it in the sound settings, or tell me in the Bubbl bubble's text box."
                if mute else "Your mic is on.", "heard" if mute else "happy"); return True
        m = k.CALL.match(p)
        if m:
            what = "join" if m.group("join") else "leave" if m.group("leave") else "camera"
            app = k.call_app(title)
            print(f"\n> {command}   (call: {what}{' in ' + app if app else ''})")
            if self.args.dry_run:
                return True
            combo = k.CALL_APPS.get(app, {}).get("cam" if what == "camera" else what)
            if combo:
                hands.press(combo); self.acted = True; say("", "happy"); return True
            names = {"join": ("join now", "join", "ask to join", "accept"), "leave": ("leave call", "leave", "hang up", "end call", "end"),
                     "camera": ("turn off camera", "turn on camera", "camera", "video")}[what]
            els = screen.read(hwnd) if hwnd else []
            el = next((e for n in names for e in els if e["role"] in ("button", "splitbutton") and e["name"].lower().startswith(n)), None)
            if not el:
                say("I can't see a call here.", "sad"); return True
            out = self.execute({"do": "click", "id": el["id"], "risky": what == "leave"}, els)
            return True
        m = k.EVENT.match(p)
        if m:
            ev = k.parse_event(m.group("rest"))
            if ev:
                import urllib.parse
                end = ev["start"] + __import__("datetime").timedelta(minutes=ev["minutes"])
                when = ev["start"].strftime("%A %B %d at %I:%M %p").replace(" 0", " ")
                print(f"\n> {command}   (calendar event: {ev['title']}, {ev['start']:%Y-%m-%d %H:%M}, {ev['minutes']} min)")
                if self.args.dry_run:
                    return True
                acct = str(ff.load_settings().get("gmail_account") or "")
                url = ("https://calendar.google.com/calendar/r/eventedit?" + (f"authuser={urllib.parse.quote(acct)}&" if acct else "")
                       + f"text={urllib.parse.quote(ev['title'])}&dates={ev['start']:%Y%m%dT%H%M%S}/{end:%Y%m%dT%H%M%S}")
                w = self.open_url(url); time.sleep(4.0)
                if not self.confirm(f"About to save {ev['title']} on {when} to your calendar"):
                    say(f"Not saved. The form for {ev['title']} is open if you want to change it.", "heard"); self.acted = True; return True
                w = w or self.window()
                els = screen.read(w)
                save = next((e for e in els if e["role"] == "button" and e["name"].strip().lower() == "save"), None)
                if not save:
                    say("I can't find the Save button. Click it when it looks right.", "sad"); return True
                out = self.execute({"do": "click", "id": save["id"], "risky": False}, els)
                say(f"Saved {ev['title']} on {when}." if not out.startswith(("cancelled", "failed", "refused")) else "I couldn't save it.", "happy"); return True
        return False

    def quick_notes(self, p, command, hwnd, title):
        """Quick notes and a to-do list (quicknotes.py), and "open a new note and write ...". Rules only. Deleting a note asks first."""
        q = quicknotes
        if P.name != "win" and q.NEW_PAGE.match(p):            # (on Windows, starting Notepad again is a new page already)
            print(f"\n> {command}   (a new page in {P.notepad})")
            if self.args.dry_run:
                return True
            new = P.new_note()
            if not new:
                self.say(f"{P.notepad} didn't open.", "sad"); return True
            screen.activate(new); self.forced = new; self.acted = True; self.say("Here's an empty page.", "happy"); return True
        m = q.NEW_NOTE.match(p)
        if m:
            text = mailfields.body_text(m.group("text"), ff.spoken_marks)
            print(f"\n> {command}   (new Notepad note: {text[:50]!r})")
            if self.args.dry_run:
                return True
            new = P.new_note()
            if not new:
                self.say(f"{P.notepad} didn't open.", "sad"); return True
            screen.activate(new); self.forced = new; time.sleep(0.5)
            box = edits.Box.focused()
            if box is None or box.text().strip():
                self.say(f"{P.notepad} opened, but not on an empty page, so I didn't write anything.", "sad"); return True
            hands.paste_text(text); time.sleep(0.3)
            ok = " ".join(text.split()) in " ".join((edits.Box.focused() or box).text().split())
            self.acted = True; self.say("Written. Change it by voice, or say save it as, and a name." if ok else "I couldn't write it in.", "happy" if ok else "sad")
            return True
        m = q.SAVE_AS.match(p)
        if m and re.search(r"notepad|textedit", title, re.I):
            path = os.path.join(q.folder(), q.safe_name(m.group("name")))
            print(f"\n> {command}   (save the note as {path})")
            if self.args.dry_run:
                return True
            if P.name == "mac":                               # a Mac's save sheet is part of the window: the name goes in, saving is theirs to say
                screen.activate(hwnd); time.sleep(0.2); hands.press("ctrl+s"); time.sleep(0.9); hands.press("ctrl+a")
                hands.paste_text(os.path.splitext(os.path.basename(path))[0]); self.acted = True
                self.say("The save window is open with that name in it. Check the folder, then say press enter.", "happy"); return True
            if os.path.exists(path):
                self.say(f"There's already a file called {os.path.basename(path)} there, so I didn't save over it. Say another name.", "sad"); return True
            if not self.confirm(f"About to save this note as {path}"):
                self.say("Not saved.", "heard"); return True
            os.makedirs(os.path.dirname(path), exist_ok=True)
            screen.activate(hwnd); time.sleep(0.2); hands.press("ctrl+shift+s")
            dlg = None
            for _ in range(30):
                time.sleep(0.25)
                dlg = next((h for h, t in screen.list_windows() if t in ("Save as", "Save As")), None)
                if dlg: break
            if not dlg:
                self.say("The save window didn't open.", "sad"); return True
            screen.activate(dlg); time.sleep(0.3); hands.press("alt+n"); time.sleep(0.15); hands.press("ctrl+a")
            hands.paste_text(path); time.sleep(0.2); hands.press("enter")
            ok = False
            for _ in range(20):
                time.sleep(0.25)
                if os.path.exists(path):
                    ok = True; break
            self.acted = True; self.say(f"Saved as {path}." if ok else "I couldn't save it.", "happy" if ok else "sad")
            return True
        kind, m = q.parse(p)
        if not kind:
            return False
        print(f"\n> {command}   ({kind.replace('_', ' ')})")
        if self.args.dry_run:
            return True
        if kind == "note":
            text = q.clean(m.group("text")); q.add_note(text)
            self.acted = True; self.say(f"Noted: {text}", "happy"); return True
        if kind == "note_read":
            lines = q.read_notes()
            if not lines:
                self.say(f"You have no notes yet. Say take a note, and what to write. They go in {q.notes_path()}.", "heard"); return True
            last = lines[-5:]
            self.say(f"You have {len(lines)} note{'s' if len(lines) != 1 else ''}." + (" The latest:" if len(lines) > 5 else "") + " " + " ".join(f"{q.note_when(l)}: {q.note_text(l)}" for l in last), "heard"); return True
        if kind == "note_about":
            hits = q.notes_about(m.group("q"))
            self.say((" ".join(f"{q.note_when(l)}: {q.note_text(l)}" for l in hits[-3:])) if hits else f"I don't see a note about {m.group('q')}.", "heard"); return True
        if kind in ("note_open", "todo_open"):
            path = q.notes_path() if kind == "note_open" else q.todo_path()
            if not os.path.exists(path):
                self.say(f"There's nothing there yet. It will be {path}.", "heard"); return True
            ok = self.open_in_own_notepad(path); self.acted = True
            self.say(f"Here are your {'notes' if kind == 'note_open' else 'to-dos'}: {path}" if ok else f"I couldn't open it. It's at {path}", "happy" if ok else "sad"); return True
        if kind == "note_where":
            self.say(f"Your notes are in {q.notes_path()}, and your to-do list is in {q.todo_path()}.", "heard"); return True
        if kind == "note_del":
            lines = q.read_notes()
            if not lines:
                self.say("There are no notes to delete.", "heard"); return True
            if not self.confirm(f"About to delete your last note: {q.note_text(lines[-1])[:60]}"):
                self.say("Kept it.", "heard"); return True
            q.drop_last_note(); self.acted = True; self.say("Deleted the last note.", "happy"); return True
        if kind == "todo_add":
            item, added = q.todo_add(m.group("item") or m.group("item2"))
            self.acted = True; self.say(f"Added {item} to your to-do list." if added else f"{item} is already on your list.", "happy"); return True
        if kind == "todo_read":
            lines = q.read_todo(); left = [q.item_text(l) for l in lines if not q.done(l)]; fin = len(lines) - len(left)
            self.say(("On your list: " + "; ".join(left) + "." if left else "Your to-do list is clear.") + (f" {fin} done." if fin else ""), "heard"); return True
        if kind == "todo_done":
            it = q.todo_mark(m.group("item"))
            self.acted = bool(it); self.say(f"Checked off {it}." if it else f"{m.group('item').strip()} isn't on your list.", "happy" if it else "heard"); return True
        if kind == "todo_clear":
            n = q.todo_clear(); self.acted = True
            self.say(f"Cleared {n} finished item{'s' if n != 1 else ''}." if n else "Nothing is checked off yet.", "happy"); return True
        if kind == "todo_remove":
            it = q.todo_remove(m.group("item")); self.acted = bool(it)
            self.say(f"Took {it} off your list." if it else f"{m.group('item').strip()} isn't on your list.", "happy" if it else "heard"); return True
        return False
