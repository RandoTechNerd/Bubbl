"""Steerer: 3D models in BREPcode. The web editor, the built-in catalogue, models from a picture, and the bubble."""
import os
import re
import time
import brain
import hands
import screen
import ctypes
import brepcode
import zoomer
import images
import freefall as ff


class BrepMixin:
    """Steerer: 3D models in BREPcode. The web editor, the built-in catalogue, models from a picture, and the bubble."""

    def stage_brepcode(self, hwnd):
        """BREPcode, just pulled up: frame the model so all of it shows, and park the bubble bottom right, above the
        Editor button, where it covers nothing. The bubble goes home again when work moves to another app."""
        if ff.presence() < 2:
            return
        if brepcode.alive():
            out = brepcode.call("fit", timeout=10)
            print("   (BREPcode: model framed)" if "error" not in out else f"   (BREPcode: could not frame the model: {out['error'][:60]})")
        r = ctypes.wintypes.RECT() if hasattr(ctypes, "wintypes") else None
        try:
            from ctypes import wintypes as _wt
            r = _wt.RECT(); ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(r))
            w, h = r.right - r.left, r.bottom - r.top
            if w > 600 and h > 400:
                zoomer.bubble("", "listening", ttl=20, at=(r.right - max(60, int(w * 0.03)), r.bottom - max(120, int(h * 0.11))))
                self.parked = True
        except Exception:
            pass

    def _web_editor(self, hwnd, wait=6.0):
        """brepcode.com's code box (opening its editor with the + Editor button if it is closed), or None."""
        end = time.monotonic() + wait; clicked = False
        while time.monotonic() < end:
            els = screen.read(hwnd)
            ed = next((e for e in els if e["role"] == "edit" and e["rect"][1] > 150 and e["name"] != "Address and search bar"), None)
            if ed:
                return ed
            if not clicked:
                b = next((e for e in els if e["role"] == "button" and re.sub(r"\W", "", e["name"]).lower() == "editor"), None)
                if b:
                    out = self.execute({"do": "click", "id": b["id"], "risky": False}, els); clicked = True
                    if str(out).startswith(("cancelled", "refused")):
                        return None
            time.sleep(0.5)
        return None

    def brep_web(self, what, noun, pic, model):
        """The website path. brepcode.com has no door for assistants and ignores code in its link, so Bubbl does it the
        way a person would: open the site, open its Editor, click into the code, select it all and paste the new code,
        check the box now holds exactly that, and read the status line for the build (one repair if it failed). (ok, how, hwnd)"""
        code = brain.write_cad(what, model=model, image=pic)
        hwnd = next((h for h, t in screen.list_windows() if screen.is_browser(h) and "brepcode" in t.lower()), None)
        if hwnd:
            screen.activate(hwnd); time.sleep(0.6)
        else:
            self.open_url("https://brepcode.com/"); end = time.monotonic() + 20
            while time.monotonic() < end and not hwnd:
                time.sleep(0.5); hwnd = next((h for h, t in screen.list_windows() if screen.is_browser(h) and "brepcode" in t.lower()), None)
            if not hwnd:
                return False, "brepcode.com didn't open", None
            screen.activate(hwnd); time.sleep(2.5)                       # the site builds its default model first
        self.forced = hwnd; err = None
        for attempt in range(2):
            if not code:
                return False, "no code came back", hwnd
            ed = self._web_editor(hwnd)
            if ed is None:
                return False, "I couldn't find the website's code editor", hwnd
            for _ in range(2):                                           # select all and paste; check it really holds the new code
                l, t, r, b = ed["rect"]; hands.glide_to((l + r) // 2, t + min(120, (b - t) // 2), 0.12); hands.click(); time.sleep(0.25)
                hands.press("ctrl+a"); time.sleep(0.15)
                if not hands.paste_text(code):
                    return False, "the clipboard was busy", hwnd
                time.sleep(0.8)
                ed = self._web_editor(hwnd, wait=2.0) or ed
                have = re.sub(r"\s+", " ", str(ed.get("value", ""))).strip(); want = re.sub(r"\s+", " ", code).strip()
                if have[:200] == want[:200]:
                    break
            end = time.monotonic() + 20; ok = None
            while time.monotonic() < end:
                text = self.page_text(hwnd)
                ok = re.search(r"\b\d+ solids?\b[^\n]{0,80}\bmm\b", text)
                err = re.search(r"(?:did not build|error|is not defined|unexpected token|not a function|cannot read|expected)[^\n]{0,160}", text, re.I)
                if ok or err:
                    break
                time.sleep(1.0)
            if ok:
                return True, "written from your picture and pasted into brepcode.com's editor", hwnd
            if attempt == 0:
                print(f"   (the website did not build it: {(err.group(0) if err else 'no status')[:90]}; one repair)")
                code = brain.write_cad(what, model=model, error=(err.group(0) if err else "it did not build")[:400], previous=code, image=pic)
        return False, (err.group(0)[:120] if err else "the website didn't say it built"), hwnd

    def brep_from_picture(self, pic, command, web=False):
        """A model in the BREPcode editor from a picture: the main AI says what the object is; BREPcode's catalogue is asked
        first; else the AI writes the code from the picture itself, it goes into the editor, and a failed build gets one repair.
        The built model is shown in the bubble. Follow-ups ("make it taller") then edit that code in place, undo and all."""
        print(f"\n> {command}   (BREPcode model from the picture: {os.path.basename(pic)})")
        if self.args.dry_run:
            return
        cfg = ff.load_settings()
        if self.args.no_llm or not cfg.get("ai", True) or not (cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY")):
            self.say("Making a model from a picture needs the main AI with a Claude key, to look at the picture.", "heard"); return
        if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"])
        # Where: the desktop app when it is running (its door for assistants); else brepcode.com when that is what is open
        # (or was asked for); else start the desktop app when it is installed, and the website when it is not.
        site_open = any(screen.is_browser(h) and "brepcode" in t.lower() for h, t in screen.list_windows())
        use_web = web or (not brepcode.alive() and site_open)
        if not use_web and not brepcode.alive():
            self.say("Opening BREPcode.", "working")
            use_web = not brepcode.start()
        print(f"   (BREPcode: {'the website, brepcode.com' if use_web else 'the desktop app, through its local door'})")
        t1 = time.perf_counter(); model = self.args.model or cfg.get("model") or brain.DEFAULT_MODEL
        brain.used = {"in": 0, "out": 0, "model": model}
        zoomer.bubble("Looking at the picture", "thinking", ttl=40)
        what = brain.describe_for_cad(pic, model=model)
        if not what:
            self.say("I couldn't tell what the picture shows. Try saying what to make: make a planter in BREPcode.", "sad"); return
        print(f"   (the picture shows: {what})")
        built, how = {}, ""
        if use_web:
            noun = re.sub(r"\s*,\s*", " ", re.split(r";| with | about | that ", what)[0]).strip(); noun = noun[:1].lower() + noun[1:]
            zoomer.bubble("Writing the model from the picture", "thinking", ttl=60)
            ok, how, hw = self.brep_web(what, noun, pic, model)
            spent = ff.add_usage(brain.used)
            if not ok:
                self.say(f"I couldn't get it to build on brepcode.com: {how}. It's open in your browser.", "sad"); return
            shot = ""
            try:
                import vision
                shot = os.path.join(images.OUT, time.strftime("%Y-%m-%d %H.%M.%S") + " brepcode model.png"); vision.grab(hw).save(shot)
                zoomer.media("show", "picture", shot, prompt=f"{noun[:1].upper()}{noun[1:]} on brepcode.com", note="Written from your picture.")
            except Exception as e:
                print(f"   (no screenshot: {e})")
            self.acted = True; self.last_brep = {"what": what, "how": how, "web": True}
            self.say(f"Here is {noun} on brepcode.com, {how}. Its sizes are sliders there. In the desktop app I can change it for you by voice; on the website, ask me and I'll write a new version.", "happy")
            return
        noun = re.sub(r"\s*,\s*", " ", re.split(r";| with | about | that ", what)[0]).strip()
        found = brepcode.call("catalog_find", text=noun, apply=False, timeout=20)
        if found.get("found") and not found.get("error"):
            zoomer.bubble(f"BREPcode has a {str(found.get('title') or noun).lower()}", "working", ttl=20)
            built = brepcode.call("catalog_find", text=noun, apply=True, timeout=30); how = f"BREPcode's own {str(built.get('title') or noun).lower()} design, the closest match in its catalogue"
            # its sliders set to the sizes read off the picture: "80 mm high, 110 mm rim diameter, 60 mm base"
            sizes = [(r"\bheight:? (\d+(?:\.\d+)?) ?mm", "height", 10), (r"\btop diameter:? (\d+(?:\.\d+)?) ?mm", "top width", 10),
                     (r"\bbottom diameter:? (\d+(?:\.\d+)?) ?mm", "bottom width", 10), (r"\bwidth:? (\d+(?:\.\d+)?) ?mm", "width", 10),
                     (r"\bdepth:? (\d+(?:\.\d+)?) ?mm", "depth", 10), (r"\bwall:? (\d+(?:\.\d+)?) ?mm", "wall", 0.8)]     # only the fixed wording the description uses
            state = brepcode.call("get_state", timeout=8); set_ = []
            for rx, spoken, least in sizes:
                mm = re.search(rx, what, re.I)
                if not mm or float(mm.group(1)) < least:
                    continue
                name = brepcode.find_param(spoken, state); val = float(mm.group(1))
                if name and name not in [n for n, _ in set_]:
                    r = brepcode.call("set_param", name=name, value=val, timeout=15)
                    if not r.get("error"):
                        set_.append((name, val))
            if set_:
                print("   (sliders from the picture: " + ", ".join(f"{n}={v:g}" for n, v in set_) + ")"); how += ", set to the sizes in your picture"
        if not built.get("found"):
            zoomer.bubble("Writing the model from the picture", "thinking", ttl=60)
            code = brain.write_cad(what, model=model, image=pic); built = {"error": "no code came back"}
            for attempt in range(2):
                if not code:
                    break
                built = brepcode.call("set_code", code=code, name=noun[:40].title()); st = built.get("status") or {}
                if st.get("kind") != "err":
                    break
                print(f"   (did not build: {str(st.get('text', ''))[:90]}; one repair)")
                code = brain.write_cad(what, model=model, error=str(st.get("text", ""))[:400], previous=code, image=pic) if attempt == 0 else None
            how = "written from your picture"
        spent = ff.add_usage(brain.used)
        if spent:
            print(f"   ({spent['in']:,} tokens in, {spent['out']:,} out, about {ff.money(spent['cost'])}, {time.perf_counter() - t1:.1f} s)")
        st = built.get("status") or {}
        if built.get("error") or st.get("kind") == "err":
            self.say(f"I couldn't get a model to build: {str(built.get('error') or st.get('text', ''))[:120]}.", "sad"); return
        hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
        if hb:
            screen.activate(hb); self.forced = hb
        brepcode.call("set_view", view="home", timeout=10); brepcode.call("fit", timeout=10); time.sleep(1.0)
        shot = ""
        if hb:
            try:
                import vision
                shot = os.path.join(images.OUT, time.strftime("%Y-%m-%d %H.%M.%S") + " brepcode model.png"); os.makedirs(images.OUT, exist_ok=True)
                vision.grab(hb).save(shot)
            except Exception as e:
                print(f"   (no screenshot: {e})"); shot = ""
        if shot:
            zoomer.media("show", "picture", shot, prompt=f"{noun[:1].upper()}{noun[1:]} in BREPcode", note=how[:1].upper() + how[1:] + ".")
        self.acted = True; self.last_brep = {"what": what, "how": how}
        noun = noun[:1].lower() + noun[1:]
        self.say(f"Here is {noun} in BREPcode, {how}. Its sizes are sliders; say make it taller, or add a drainage hole, to change it.", "happy")

    def brep_reply(self, out, done):
        """Say how a BREPcode request went, in one line."""
        if "error" in out:
            self.say(out["error"], "sad"); return False
        st = out.get("status") or {}
        if st.get("kind") == "err":
            self.say(f"BREPcode could not build that: {str(st.get('text', ''))[:120]}", "sad"); return False
        self.say(done, "happy"); self.acted = True; return True

    def brep_local(self, plain, command):
        """The BREPcode commands that need no AI. True when one was carried out (or refused with a reason)."""
        m = ff.OUR_BREP_VIEW.match(plain)
        if m:
            view = (m.group(1) or m.group(2)).lower(); view = ff.VIEW_WORDS.get(view, view)
            print(f"\n> {command}   (BREPcode view: {view})")
            if not self.args.dry_run:
                self.brep_reply(brepcode.call("set_view", view=view, timeout=10), f"{view.title()} view.")
            return True
        if ff.OUR_BREP_FIT.match(plain):
            print(f"\n> {command}   (BREPcode: fit)")
            if not self.args.dry_run:
                self.brep_reply(brepcode.call("fit", timeout=10), "There it is.")
            return True
        if ff.OUR_BREP_PARAMS.match(plain):
            print(f"\n> {command}   (BREPcode parameters)")
            ps = brepcode.params()
            self.say(("This model has " + ", ".join(f"{n} at {v}" for n, v in ps[:14]) + ".") if ps else "This model has no named parameters.", "heard")
            return True
        m = ff.OUR_BREP_SET.match(plain)
        if m:
            spoken, value = (m.group(1) or m.group(3)).strip(), float(m.group(2) or m.group(4)); state = brepcode.call("get_state", timeout=8); name = brepcode.find_param(spoken, state)
            if name:
                print(f"\n> {command}   (BREPcode: {name} = {value:g})")
                if not self.args.dry_run:
                    self.brep_reply(brepcode.call("set_param", name=name, value=value), f"{name} is now {value:g}.")
                return True
        m = ff.OUR_BREP_BY.match(plain)
        if m:
            state = brepcode.call("get_state", timeout=8); name = brepcode.find_param(m.group(1), state)
            now = next((v for n, v in brepcode.params(state) if n == name), None) if name else None
            if name and isinstance(now, (int, float)):
                less = m.group(2).lower() in ("smaller", "narrower", "shorter", "thinner", "less", "down"); step = float(m.group(3)) if m.group(3) else max(1.0, round(abs(now) * 0.15))
                value = now - step if less else now + step
                print(f"\n> {command}   (BREPcode: {name} {now:g} -> {value:g})")
                if not self.args.dry_run:
                    self.brep_reply(brepcode.call("set_param", name=name, value=value), f"{name} is now {value:g}.")
                return True
        return False

    def cad_writer(self):
        """A function(wanted, error, previous) -> BREPcode code from the connected model, or None without one."""
        if self.model_ask() is None:
            return None
        cfg = ff.load_settings(); plugged = ff.other_brain(args=self.args); model = self.args.model or cfg.get("model") or brain.DEFAULT_MODEL
        ask = (lambda q: brain.ask_openai(q, plugged[0], plugged[1], plugged[2])) if plugged else None

        def write(wanted, error=None, previous=None):
            if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
                os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"])
            brain.used = {"in": 0, "out": 0, "model": model}
            code = brain.write_cad(wanted, model=model, error=error, previous=previous, ask=ask); ff.add_usage(brain.used)
            return code
        return write
