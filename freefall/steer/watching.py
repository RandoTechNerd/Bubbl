"""Steerer: things that keep running. Watches, app maps, eye tracking, the jiggler, read-and-scroll and show time."""
import json
import os
import re
import threading
import time
import hands
import screen
import source
import mapper
import ctypes
import brepcode
import zoomer
import extras
import freefall as ff
from platforms import P


class WatchMixin:
    """Steerer: things that keep running. Watches, app maps, eye tracking, the jiggler, read-and-scroll and show time."""

    def watch_look(self, hwnd):
        """What a window says right now, boiled down to a fingerprint, without bringing it forward. Clocks and counters that tick
        by themselves are left out, so only real change counts."""
        import hashlib
        words = [e["name"] + " " + str(e.get("value") or "") for e in screen.read(hwnd, rich=True)]
        try:
            found = source.behind(hwnd)
            if found: words.append(found["text"][-6000:])
        except Exception:
            pass
        text = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]m)?\b|\b\d+\s?(?:s|sec|secs|seconds|m|min|mins|minutes|h|hrs?|hours)(?: ago)?\b|\b\d+%", "", " ".join(words), flags=re.I)
        return hashlib.sha1(re.sub(r"\s+", " ", text).encode("utf-8", "replace")).hexdigest(), len(text)

    def tick_watches(self):
        """Called often from the main loop: carries out any timed check that has come due. Cheap when nothing is due."""
        now = time.time()
        if now - getattr(self, "_watch_at", 0.0) < 10.0:
            return
        self._watch_at = now
        watches = list(ff.load_settings().get("watches") or []); dirty = False
        for w in watches:
            if now < float(w.get("next", 0)):
                continue
            hwnd = screen.match_window(w["what"]) or screen.guess_window(w["what"])
            w["next"] = now + float(w["every"]); w["runs"] = int(w.get("runs", 0)) + 1; dirty = True
            if not hwnd:
                if not w.get("lost"): self.say(f"I can't find {w['what']} to check on it.", "sad")
                w["lost"] = True; continue
            w["lost"] = False; title = screen.window_title(hwnd)
            mark, size = self.watch_look(hwnd); before = w.get("mark"); w["mark"] = mark
            mins = max(1, round(float(w["every"]) / 60))
            if before is None or before != mark:
                if before is not None: w["nudges"] = 0             # it really moved: the count of unanswered nudges starts again
                w["quiet"] = 0; print(f"   (watch: {w['what']} is moving)" if before else f"   (watch: first look at {w['what']})"); ff.log_note(f"watch: {w['what']} " + ("changed" if before else "first look"))
                continue
            w["quiet"] = int(w.get("quiet", 0)) + 1
            msg = w.get("say")
            span = lambda k: (f"{mins * k} minute" + ("" if mins * k == 1 else "s")) if float(w["every"]) >= 60 else f"{float(w['every']) * k:g} seconds"
            if msg and int(w.get("nudges", 0)) < 3 and not ff.CAREFUL_PLACES.search(title):
                if ff.idle_seconds() < 12.0:
                    w["next"] = now + 90; w["mark"] = before; w["quiet"] -= 1; continue        # you are in the middle of something: try again shortly rather than grab the keyboard
                back = screen.foreground_window(); screen.activate(hwnd); time.sleep(0.5)
                box = screen.main_textbox(screen.read(hwnd)) if screen.foreground_window() == hwnd else None
                if box is not None:
                    l, t, r, b = box["rect"]; hands.glide_to((l + r) // 2, (t + b) // 2, 0.15); hands.click(); time.sleep(0.3)
                    hands.type_text(msg); time.sleep(0.2); hands.press("enter"); time.sleep(0.4)
                    print(f"   (watch: {w['what']} has not changed in about {mins * w['quiet']} min; asked {msg!r})"); ff.log_note(f"watch: {w['what']} quiet, asked {msg!r}")
                    self.say(f"{w['what'].title()} hasn't moved in {span(w['quiet'])}, so I asked: {msg}", "heard"); w["nudges"] = int(w.get("nudges", 0)) + 1
                    time.sleep(1.5); w["mark"] = self.watch_look(hwnd)[0]        # my own question is part of the picture now: only an answer counts as movement
                else:
                    self.say(f"{w['what'].title()} hasn't moved in {span(w['quiet'])}, and I couldn't find where to type.", "sad")
                if back and back != hwnd: screen.activate(back)
            else:
                why = " I've asked three times with no change, so from now on I'll just tell you." if (msg and int(w.get("nudges", 0)) == 3 and not w.get("told")) else ""
                if why: w["told"] = True
                print(f"   (watch: {w['what']} has not changed in about {mins * w['quiet']} min)"); ff.log_note(f"watch: {w['what']} quiet for {mins * w['quiet']} min")
                self.say(f"{w['what'].title()} hasn't moved in {span(w['quiet'])}.{why}", "heard")
        if dirty:
            ff.save_settings({"watches": watches})

    def known_layout(self, hwnd):
        """What was learned about this app the last time it was mapped, in a few lines, or ''."""
        try:
            path = os.path.join(os.path.dirname(ff.SETTINGS_FILE), "maps", mapper._safe(ff.app_key(screen.window_title(hwnd))) + ".json")
            if not os.path.exists(path):
                return ""
            data = json.load(open(path, encoding="utf-8")); lines = []
            for sc in data.get("screens", [])[:40]:
                where = " > ".join(sc.get("path") or []) or "Start"
                bits = ([f"tiles: {', '.join(sc['tiles'][:14])}"] if sc.get("tiles") else []) + ([f"tabs: {', '.join(sc['tabs'][:12])}"] if sc.get("tabs") else []) + \
                       [f"columns: {', '.join(c[:16])}" for c in (sc.get("columns") or [])[:2]]
                if bits: lines.append(f"  {where}: " + "; ".join(bits))
            return ("This app was mapped on " + str(data.get("when", "")) + ". Its layout (use it to go straight to a screen):\n" + "\n".join(lines)[:1500] + "\n") if lines else ""
        except Exception:
            return ""

    def map_app(self, name):
        hwnd = (ff.find_app(name) if name and name not in ("it", "this", "app", "window") else None) or self.window()
        if not hwnd:
            self.say("I can't find that app open.", "sad")
            return
        if name and hwnd != self.window():
            screen.bring_here(hwnd); screen.activate(hwnd); time.sleep(0.4)
        app = screen.window_title(hwnd)[:40]
        import vision
        was = screen.VISION; screen.VISION = False; plain_els = screen.read(hwnd, rich=True); screen.VISION = was
        by_sight = was or screen.sees_nothing(plain_els)       # a remote desktop or a drawn interface: it can only be seen
        stops = [] if by_sight else mapper._stops(plain_els)
        if not stops and not by_sight:
            by_sight = True                                    # nothing to click by name: fall back to looking
        if not self.confirm((f"Map {app} by sight? I'll click the labels along its top and left, and take a picture of each screen. I won't type, and I skip anything that sounds like an action" if by_sight
                             else f"Map {app}? I'll click through its tabs and tiles, starting with {len(stops)}, and take pictures. I won't type or press action buttons")):
            self.say("Okay, left it alone.")
            return
        out = os.path.join(os.path.expanduser("~"), "Pictures", "Bubbl", "maps", f"{mapper._safe(app)}_{time.strftime('%Y-%m-%d_%H%M')}")
        zoomer.bubble(f"Mapping {app}", "working", ttl=600)
        if screen.foreground_window() != hwnd:                     # the pictures are of the screen: only ever of this app
            screen.activate(hwnd); time.sleep(0.5)

        def halt():
            if self.stopped() or self.user_busy():             # "stop", or you took the mouse: finish up with what it has
                if not self.yielded:
                    self.yielded = True
                return True
            return False

        def progress(text):
            zoomer.bubble(f"Mapping: {text}", "working", ttl=600)
        path, n = (vision.survey if by_sight else mapper.survey)(hwnd, out, halt=halt, say=progress)
        self.acted = True; self.last_map = out
        try:                                                   # keep the outline, so the next request in this app starts out knowing its way round
            import shutil
            keep = os.path.join(os.path.dirname(ff.SETTINGS_FILE), "maps"); os.makedirs(keep, exist_ok=True)
            shutil.copyfile(os.path.join(out, "map.json"), os.path.join(keep, mapper._safe(ff.app_key(screen.window_title(hwnd))) + ".json"))
        except Exception:
            pass
        print(f"   mapped {n} screens into {out}" + (" (by sight)" if by_sight else ""))
        self.say(f"Mapped {n} screens of {app}. The pictures and a Word document of it are in Pictures, Bubbl, maps.", "happy")
        try:
            os.startfile(out)
        except OSError:
            pass
        return path

    @staticmethod
    def showtime_is(part):
        return bool(ff.OUR_EYES_ON.match(part) or ff.OUR_EYES_OFF.match(part) or ff.OUR_SLIDE_DEL.match(part) or ff.OUR_SHOW_BACK.match(part) or ff.OUR_SLIDE_READ.match(part) or ff.OUR_READ_SCROLL.match(part) or ff.jiggle_wanted(part)[0] or ff.OUR_JIGGLE_OFF.match(part))

    def eyes_cmd(self, plain, command):
        """Scroll with your eyes, by voice: on (asks once about the camera, then calibrates), off, or calibrate again."""
        p = plain.strip(" .?!")
        if ff.OUR_EYES_OFF.match(p):
            print(f"\n> {command}   (eye scrolling off)")
            if not self.args.dry_run:
                ff.save_settings({"eye_scroll": False}); self.eyes_stop()
            self.say("Eye scrolling is off. The camera is closed.", "happy"); return True
        if ff.OUR_EYES_CAL.match(p) and not (ff.load_settings().get("eye_scroll") or getattr(self, "eyes", None)):
            print(f"\n> {command}   (eye scrolling is off)"); self.say("Eye scrolling is off. Say turn on eye scrolling, and I'll set it up.", "heard"); return True
        if ff.OUR_EYES_CAL.match(p):
            print(f"\n> {command}   (eye scrolling: calibrate)")
            if not self.args.dry_run:
                threading.Thread(target=self.eyes_calibrate, daemon=True).start()
            return True
        if not ff.OUR_EYES_ON.match(p):
            return False
        print(f"\n> {command}   (eye scrolling on)")
        if self.args.dry_run:
            self.say("Eye scrolling on.", "happy"); return True
        cfg = ff.load_settings()
        if not cfg.get("eye_ok"):
            if not self.confirm(f"eye scrolling: it uses your camera while it is on. Frames are looked at on this {P.computer} and dropped, never saved or sent"):
                self.say("Okay, the camera stays off.", "heard"); return True
            ff.save_settings({"eye_ok": True})
        ff.save_settings({"eye_scroll": True})
        self.eyes_start(calibrate=True)
        return True

    def eyes_start(self, calibrate=False):
        import eyes as _eyes
        if getattr(self, "eyes", None) is None:
            self.eyes = _eyes.Eyes(on_turn=self.eyes_turn, ok_window=self.eyes_window_ok, say=lambda text: self.say(text, "heard"))
        cal = ff.load_settings().get("eye_cal")
        if not self.eyes.start(cal=cal):
            self.say("I couldn't start eye scrolling: " + (self.eyes.problem or "something is missing") + ".", "sad"); return
        print("   (eyes: camera on)")
        if calibrate or not cal:
            threading.Thread(target=self.eyes_calibrate, daemon=True).start()
        else:
            self.say("Eye scrolling is on. Read to the bottom and the page moves on.", "happy")

    def eyes_stop(self):
        e = getattr(self, "eyes", None)
        if e is not None:
            e.stop(); print("   (eyes: camera off)")

    def eyes_calibrate(self):
        """Two readings: looking at the top of the window, then the bottom. About five seconds."""
        e = getattr(self, "eyes", None)
        if e is None or not e.running:
            return
        hwnd = screen.foreground_window(); r = screen._window_rect(hwnd) if hwnd else None
        def show(edge):
            if r:
                band = (r[0] + 40, r[1] + 60, r[2] - 40, r[1] + 140) if edge == "top" else (r[0] + 40, r[3] - 140, r[2] - 40, r[3] - 60)
                zoomer.spot([{"rect": band, "text": "Look here", "n": 0}], ttl=4, dim=0.35)
        self.say("Quick setup. Look at the top of this window.", "working"); show("top"); time.sleep(1.4)
        top = e.sample(2.0)
        self.say("Now the bottom.", "working"); show("bottom"); time.sleep(1.2)
        bottom = e.sample(2.0)
        zoomer.spot_clear()
        if top is None or bottom is None:
            self.say("I couldn't see your face clearly. Sit facing the camera and say calibrate my eyes.", "sad"); return
        if abs(bottom - top) < 0.04:
            self.say("Top and bottom looked the same to me. Try moving your eyes a bit more, then say calibrate my eyes.", "sad"); return
        e.cal = [top, bottom]; ff.save_settings({"eye_cal": [round(top, 4), round(bottom, 4)]})
        print(f"   (eyes: calibrated, top {top:.3f}, bottom {bottom:.3f})")
        self.say("Done. Read down the page, and it moves when you reach the bottom. Say stop eye scrolling to turn the camera off.", "happy")

    def eyes_window_ok(self):
        """Only a window someone reads in: not Bubbl's own, not the desktop."""
        hwnd = screen.foreground_window()
        if not hwnd:
            return False
        title = screen.window_title(hwnd) or ""
        return bool(title) and not title.startswith("Bubbl") and title not in ("Program Manager",)

    def eyes_turn(self, turn):
        """Move the front window's page: down a few lines at the bottom, back up a little at the top."""
        import eyes as _eyes
        if (getattr(self, "scroller", None) or {}).get("on"):
            return                                                # reading along: the steady scroll follows the eyes itself
        hwnd = screen.foreground_window()
        if not hwnd:
            return
        r = screen._window_rect(hwnd); px, py = P.cursor_pos()
        notches = -_eyes.NOTCHES * turn if turn > 0 else 2
        if r and r[0] <= px <= r[2] and r[1] <= py <= r[3]:
            hands.scroll(notches)
        elif P.name != "win":                                       # no wheel for a window the pointer isn't on: its own page keys
            hands.press("pagedown" if turn > 0 else "pageup")
        else:                                                       # the pointer is elsewhere: the wheel goes to the window being read anyway
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            import ctypes
            ctypes.windll.user32.PostMessageW(hwnd, 0x020A, ctypes.c_size_t((notches * 120 & 0xFFFF) << 16), ctypes.c_ssize_t((cy & 0xFFFF) << 16 | (cx & 0xFFFF)))
        print(f"   (eyes: page {'down' if turn > 0 else 'up'})")

    def jiggler(self, plain, command):
        """Mouse jiggler mode: while nobody is at the mouse, Bubbl takes it for a little loop now and then, so Slack, Teams and
        the screen saver see someone here. The bubble rides along on the pointer. Moving the mouse yourself always wins."""
        if ff.OUR_JIGGLE_OFF.match(plain) and getattr(self, "jiggle", None):
            self.jiggle["on"] = False; self.jiggle = None
            P.keep_awake(False)                 # the screen may sleep again
            print(f"\n> {command}   (mouse jiggler off)"); self.say("Mouse jiggler off.", "happy")
            return True
        if ff.OUR_JIGGLE_OFF.match(plain):
            print(f"\n> {command}   (mouse jiggler was not on)"); self.say("The mouse jiggler isn't on.", "heard")
            return True
        wanted, minutes = ff.jiggle_wanted(plain)
        if not wanted:
            return False
        print(f"\n> {command}   (mouse jiggler on, every {ff.JIGGLE_EVERY:.0f} s of quiet" + (f", for {minutes:g} minutes)" if minutes else ")"))
        if self.args.dry_run:
            return True
        if getattr(self, "jiggle", None):
            self.jiggle["on"] = False
        state = self.jiggle = {"on": True, "now": True, "until": time.monotonic() + minutes * 60 if minutes else None}
        P.keep_awake(True)   # and keep the screen awake while it is on
        span = "" if not minutes else (f" for {minutes / 60:g} hour{'s' if minutes != 60 else ''}" if minutes >= 60 and minutes % 30 == 0 else f" for {minutes:g} minutes")
        self.say(f"Digital mouse jiggler on{span}. Say stop jiggling to end it.", "happy")
        import threading, math
        def spin():
            """One lazy loop round where the pointer is, with the bubble steering it, then back to the very same spot."""
            x0, y0 = hands.cursor(); r = 150; steps = 150; last = (x0, y0)
            for i in range(steps + 1):
                if not state["on"] or (abs(hands.cursor()[0] - last[0]) + abs(hands.cursor()[1] - last[1]) > 25):
                    return False                                   # the person took the mouse back: theirs at once
                a = 2 * math.pi * i / steps; ease = math.sin(math.pi * i / steps)       # a figure of eight, wide in the middle, still at the ends
                x = int(x0 + r * ease * math.sin(a)); y = int(y0 + r * 0.55 * ease * math.sin(2 * a))
                hands.move_like_a_hand(x, y); last = (x, y)
                if i % 2 == 0:
                    zoomer.bubble("", "voice", ttl=6, at=(x + 140, y + 56))           # the bubble rides beside the pointer, never on top of it
                time.sleep(0.022)
            hands.move_like_a_hand(x0, y0)
            return True
        def run():
            while state["on"]:
                if state.get("until") and time.monotonic() > state["until"]:
                    state["on"] = False
                    if getattr(self, "jiggle", None) is state: self.jiggle = None
                    P.keep_awake(False)          # the time asked for is up: the screen may sleep again
                    print("   (mouse jiggler: time is up, off)"); zoomer.bubble("Mouse jiggler off: the time you asked for is up.", "happy", ttl=20)
                    break
                busy = self.listener is not None and self.listener.busy.is_set()
                if not busy and (state.pop("now", False) or ff.idle_seconds() >= ff.JIGGLE_EVERY):
                    time.sleep(3.0 if not state.get("spun") else 0)       # the first time, after "jiggler on" has been read: the words never ride on the pointer
                    spin(); state["spun"] = True
                    zoomer.bubble_home(); zoomer.bubble("", "listening", ttl=15)
                for _ in range(20):
                    if not state["on"] or (state.get("until") and time.monotonic() > state["until"]): break
                    time.sleep(0.25)
        threading.Thread(target=run, daemon=True).start()
        self.acted = True
        return True

    def read_scroll(self, plain, command):
        """Scroll at reading pace, a little at a time, until the page ends or they say stop. Faster and slower while it runs."""
        scroller = getattr(self, "scroller", None)
        m = ff.OUR_SCROLL_PACE.match(plain)
        if m and scroller and scroller.get("on"):
            if m.group("f"): scroller["speed"] = min(4.0, scroller.get("speed", 1.0) * 1.35); self.say("Faster.", "happy")
            elif m.group("s"): scroller["speed"] = max(0.25, scroller.get("speed", 1.0) / 1.35); self.say("Slower.", "happy")
            else: scroller["on"] = False; zoomer.bubble("", "happy", ttl=10)
            print(f"\n> {command}   (reading pace: {'stopped' if not scroller['on'] else round(scroller.get('speed', 1.0), 2)})")
            return True
        m = ff.OUR_READ_SCROLL.match(plain)
        if not m or (not re.search(r"slow|gentl|read|keep|auto|until|til|all the way|through|bit by bit|line at a time", plain, re.I)):
            return False
        hwnd = self.window() or screen.foreground_window()
        if not hwnd:
            return False
        down = (m.group("d") or "down").lower() != "up" if m.groupdict().get("d") is not None else not re.search(r"\bup\b", plain, re.I)
        speed = 0.7 if re.search(r"very slow|line at a time|bit by bit", plain, re.I) else 1.0
        eyes_on = bool(getattr(self, "eyes", None) and self.eyes.running and self.eyes.cal)
        print(f"\n> {command}   (scrolling {'down' if down else 'up'} at reading pace{', following your eyes' if eyes_on else ''})")
        if self.args.dry_run:
            return True
        if scroller: scroller["on"] = False
        self.scroller = state = {"on": True, "speed": speed}
        l, t, r, b = screen._window_rect(hwnd); spot = ((l + r) // 2, (t + b) // 2 + (b - t) // 8)
        if not (l < hands.cursor()[0] < r and t < hands.cursor()[1] < b):
            hands.glide_to(spot[0], spot[1], 0.15)
        self.say("Reading along. I'll follow your eyes; say faster, slower, or stop." if eyes_on else "Reading along at a steady pace. Say faster, slower, or stop.", "happy")
        import threading
        def go():
            import numpy as np
            from PIL import ImageGrab, ImageChops
            view = (l + (r - l) // 6, t + (b - t) // 5, r - (r - l) // 6, b - (b - t) // 8)
            look = lambda: P.screen_grab(bbox=view, all_screens=False).convert("L")
            x0, y0 = hands.cursor()
            def hands_off():
                return not (self.stopped() or abs(hands.cursor()[0] - x0) + abs(hands.cursor()[1] - y0) > 40 or screen.foreground_window() != hwnd)
            # How much text is there, and how far does the page move for a turn of the wheel? From those, how fast to go.
            words_px = extras.words_per_pixel((l + 8, t + (b - t) // 8, r - 8, b - 8))
            before = np.asarray(look()); hands.scroll(-1 if down else 1); time.sleep(0.35); after = np.asarray(look())
            moved = extras.shift_between(before, after) if down else extras.shift_between(after, before)
            px_unit = moved / 120.0 if moved > 4 else None
            gap = extras.pace_from(words_px, px_unit) if words_px and px_unit else None
            print(f"   (reading pace: {words_px and round(words_px, 3)} words a pixel, {moved} px a notch -> "
                  + (f"a quarter notch every {gap:.2f} s, about {extras.WPM * 1.12:.0f} words a minute)" if gap else "not measurable, a notch every 1.4 s)"))
            step, wait = (30, gap) if gap else (120, 1.4)
            last_check, same, still = time.monotonic(), 0, look()
            while state["on"]:
                f = extras.eyes_factor(getattr(self, "eyes", None)) if eyes_on else 1.0
                pause = (wait / max(0.05, state["speed"] * f)) if f > 0 else 0.4
                end = time.monotonic() + pause
                while time.monotonic() < end and state["on"]:
                    time.sleep(0.03)
                    if not hands_off(): state["on"] = False              # "stop", the mouse taken back, or another window: the person has it now
                if not state["on"]:
                    break
                if f > 0:
                    hands.wheel(-step if down else step)
                if time.monotonic() - last_check > 1.6:                 # the end of the page: the picture stops changing
                    now_img = look(); same = same + 1 if ImageChops.difference(still, now_img).getbbox() is None else 0
                    still, last_check = now_img, time.monotonic()
                    if same >= 2:
                        zoomer.bubble("That's the end of the page." if down else "That's the top.", "happy", ttl=6); break
            state["on"] = False
        threading.Thread(target=go, daemon=True).start()
        self.acted = True
        return True

    def showtime(self, plain, command):
        """Presenting, pointing and shapes: the things asked for in front of an audience, done here with no model."""
        if self.jiggler(plain, command):
            return True
        if ff.sight.wanted(plain) and ff.sight.cmd(self, plain, command):     # tagging things, following the eyes
            return True
        if self.eyes_cmd(plain, command):
            return True
        if self.read_scroll(plain, command):
            return True
        if ff.OUR_SLIDE_DEL.match(plain) and self.show_window() and re.search(r"powerpoint|\.pptx", screen.window_title(self.show_window()), re.I):
            print(f"\n> {command}   (delete the slide on screen)")
            if self.args.dry_run:
                print("   (would ask first, leave the slide show, then delete the slide)"); return True
            if not self.confirm("Delete this slide"):
                self.say("Left it alone.", "heard"); return True
            ok, words = ff.slide_delete(); self.acted = ok
            self.say(words, "happy" if ok else "sad")
            return True
        if ff.OUR_SHOW_BACK.match(plain):
            show = self.show_window()
            if show:
                print(f"\n> {command}   (back to the presentation)")
                if not self.args.dry_run:
                    screen.activate(show); self.acted = True
                self.say("Back to the presentation.", "happy")
                return True
        if ff.OUR_SLIDE_READ.match(plain):
            hwnd = screen.foreground_window()
            if hwnd and "slide show" in screen.window_title(hwnd).lower():
                words = ff.slide_text() or [e["name"].strip() for e in screen.read(hwnd) if e.get("role") in ("text", "statictext", "edit", "document", "listitem", "heading", "ocr") and len((e.get("name") or "").strip()) > 2
                         and not re.match(r"^(?:slide show|powerpoint|slide \d+|next|previous|menu|end show)", e["name"].strip(), re.I)]
                seen = []
                for w in words:
                    if w not in seen: seen.append(w)
                if seen:
                    print(f"\n> {command}   (the slide, read from PowerPoint)")
                    self.say(". ".join(s.rstrip(".") for s in seen)[:1200] + ".", "heard")
                    return True
        m = ff.OUR_POINT.match(plain)
        if m and re.match(r"^(?:zoom|magnify|enlarge)", m.group(1), re.I) and re.match(r"^(?:(?:this|the|my) )?(?:web ?page|page|website|site|screen|document|window|text|it|everything|all)$", m.group(2).strip(" .?!"), re.I):
            m = None                                                       # "zoom in on this webpage" is the whole page bigger: a key, handled with the everyday ones
        if m and not ff.TUTOR.search(plain):
            hwnd = self.window() or screen.foreground_window(); verb = m.group(1).lower(); asked = m.group(2).strip(" .?!")
            asked = re.sub(r"^(?:um|uh|like|just)\s+", "", asked, flags=re.I)
            whole = re.sub(r"^(?:um|uh|like|just|the|that|this)\s+", "", plain[m.start(2):].strip(" .?!"), flags=re.I)
            if ff.REGION_ASK.match(whole): asked = whole                     # "zoom in on the first line": the pattern's own ending must not take the "line"
            pn = re.search(r"\b(paragraph|line|heading) (?:number )?(\d|one|two|three|four|five)$", plain.strip(" .?!"), re.I)
            if pn:                                                         # "zoom into paragraph 2" is the second paragraph (2026-12-20)
                nth = {"1": "first", "one": "first", "2": "second", "two": "second", "3": "third", "three": "third", "4": "fourth", "four": "fourth", "5": "fifth", "five": "fifth"}[pn.group(2).lower()]
                asked = f"the {nth} {pn.group(1).lower()}"
            if re.match(r"^(?:this|that|here|it|this one|that one)(?: (?:button|word|thing|bit|box|link|icon|one))?$|^(?:button|word)$", whole or asked, re.I) and hwnd:
                rect, name = screen.under_mouse()                          # "magnify this button", "point at this": what the pointer is on
                if rect:
                    print(f"\n> {command}   ({verb}: under the pointer{' (' + name + ')' if name else ''} at {tuple(rect)})")
                    if not self.args.dry_run:
                        if verb.startswith(("highlight", "spotlight", "point", "show")):
                            zoomer.spot([{"rect": rect, "text": name, "n": 0}], ttl=12)
                        else:
                            zoomer.zoomcard(rect, label=name or "Under the pointer", ttl=60)
                        self.acted = True
                    zoomer.bubble("", "happy", ttl=15)
                    return True
            region, what = ff.region_on_screen(hwnd, asked) if hwnd else (None, "")
            rect = region or (ff.text_on_screen(hwnd, asked) if hwnd and len(asked.split()) <= 8 and not ff.REGION_ASK.match(asked) and not (verb.startswith("zoom") and re.match(r"^(?:in|on|of|text|page|this|it|here)\b", asked, re.I)) else None)
            if rect:
                print(f"\n> {command}   ({verb}: {asked!r} at {tuple(rect)})")
                if not self.args.dry_run:
                    if verb.startswith(("highlight", "spotlight", "point", "show")):
                        zoomer.spot([{"rect": rect, "text": "", "n": 0}], ttl=12)
                    else:
                        zoomer.zoomcard(rect, label=asked[:1].upper() + asked[1:], ttl=60)     # the area itself, large and sharp, and outlined where it is
                    self.acted = True
                zoomer.bubble("", "happy", ttl=15)
                return True
            if ff.REGION_ASK.match(asked) and hwnd:
                print(f"\n> {command}   (no {asked} found on screen)")
                self.say(f"I can't find {asked if asked.lower().startswith(('the ', 'that ', 'this ')) else 'the ' + asked} on screen. Scroll it into view and ask again.", "sad")
                return True
            if verb.startswith("zoom") and hwnd and screen.is_browser(hwnd):
                print(f"\n> {command}   (the page, bigger)")
                if not self.args.dry_run:
                    hands.press("ctrl+plus"); time.sleep(0.15); hands.press("ctrl+plus"); self.acted = True
                self.say("Bigger. Say zoom in again, or zoom out.", "happy")
                return True
        m = ff.OUR_SHAPE_PUT.match(plain)
        sketching = bool(re.search(r"\bdraw\b", plain, re.I)) and zoomer.showing() == "sketch"
        if m and ff.brep_in_front() and re.search(r"\b(?:tip|nose|fins?|body|base|top|bottom|sides?|walls?|holes?|edges?|handle|lid|model|rocket|hook|part|stand|box)\b", plain, re.I):
            m = None                                                    # "make the tip look more like a cone" with BREPcode open: change the model, not a turning cone
        if m and not ff.TUTOR.search(plain) and not sketching and not ff.OUR_DRAW_CLOSE.match(plain) and not re.search(r"\b(?:brep ?code|diagram|chart|slide|flow ?chart|how (?:a|an|the|it)|steps)\b", plain, re.I):
            lead = plain[:m.start(1)].lower()
            if lead.strip() or getattr(self, "last_shape", None):       # asked to see one, or one is already turning and they named another
                shape = brepcode.simple_shape(m.group(1))
                if shape:
                    print(f"\n> {command}   (a turning {shape['kind']}: {shape['label']})")
                    if not self.args.dry_run:
                        zoomer.model(shape["kind"], shape["dims"], shape["label"], "Say: make it in BREPcode, or close it" if shape.get("code") else "Say: close it", ttl=90); self.last_shape = shape; self.acted = True
                        zoomer.bubble("", "happy", ttl=15)
                    return True
        return False
