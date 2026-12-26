"""Steerer: handing a request to a model. Reading the screen for it, thinking, and carrying out the plan it returns."""
import json
import math
import os
import re
import sys
import threading
import time
import brain
import heardlog          # dev pictures: kept an hour, then deleted
import hands
import screen
import source
import ctypes
import brepcode
import everyday
import zoomer
import extras
import clips
import sending
import turbo
import jev
import mycity
import helpkind
import lookup
import keyspeak
import edits
import outputs
import aimodels
import common
import pages
import webcam
import freefall as ff
from platforms import P


class ModelMixin:
    """Steerer: handing a request to a model. Reading the screen for it, thinking, and carrying out the plan it returns."""

    def compare_models(self, what, command):
        """Every decision model set up (Jev, Clef, Clef flash, TypeSafe) asked which output "what" wants, side by side."""
        print(f"\n> {command}   (compare decision models on: {what})")
        if self.args.dry_run:
            return
        zoomer.bubble("Asking each decision model", "thinking", ttl=15)
        rows = outputs.compare(what)
        text = outputs.compare_text(what, rows)
        print("   " + text.replace("\n", "\n   "))
        zoomer.answer("Jev and Clef, side by side", "\n".join(text.split("\n")[1:]), "Decision models", "", ttl=60)
        done = [r for r in rows if r["kind"]]
        self.acted = True
        self.say(("Compared. " + ", ".join(f"{r['label'].split(' (')[0]} said {r['kind']}" for r in done) + ".") if done else "None of the decision models is set up. Add a Cloudflare token and account id in Settings.", "happy" if done else "heard")

    def _route_which_model(self, command, plain):
        """A stage of handle(): "use Opus 5.6", "use the newest model", "what AI models can you use". Their word is the go-ahead, a
        dearer one included: the price is said with it. Nothing else changes the model a person has chosen."""
        w = aimodels.wanted(plain)
        if not w:
            return ff.NOT_MINE
        cfg = ff.load_settings(); plugged = ff.other_brain(cfg, self.args)
        if plugged:
            return self._pick_from_service(w, command, plugged)
        now = cfg.get("model") or brain.DEFAULT_MODEL
        if w[0] == "named":                                    # "use the model claude-opus-5-6": only a name that is really there
            got = aimodels.closest(w[1], [m["id"] for m in aimodels.listed_models()] or list(aimodels.KNOWN))
            if not got:
                return ff.NOT_MINE
        elif w[0] == "list":
            print(f"\n> {command}   (which AI models)")
            rows = [f"{name} is chosen now" if m == now else name for name, m in ((aimodels.name(m), m) for _, m in aimodels.choices(cfg))]
            newer = aimodels.newest(aimodels.line(now))
            tail = f" {aimodels.name(newer)} is newer than yours. Say use {aimodels.name(newer)}." if newer and aimodels.version(newer) > aimodels.version(now) else " To change it, say use, and its name."
            self.say("With Claude I can use " + ", ".join(rows[:-1]) + (" and " if len(rows) > 1 else "") + rows[-1] + "." + tail, "heard")
            return None
        else:
            family, ver = (aimodels.line(now), ()) if w[0] == "newest" else w[1:]
            got = aimodels.find(family, ver)
            if not got:
                print(f"\n> {command}   (no such model)")
                have = aimodels.newest(family); said = family.title() + (" " + ".".join(str(n) for n in ver) if ver else "")
                self.say(f"I don't see {said} for your key." + (f" The newest {family.title()} there is {aimodels.name(have)}." if have else ""), "heard")
                return None
        print(f"\n> {command}   (model: {got})")
        if got == now:
            self.say(f"I'm already using {aimodels.name(got)}" + (", the newest there is." if w[0] == "newest" else "."), "heard"); return None
        if self.args.dry_run:
            return None
        aimodels._keep("trouble", got, None)                   # asked for by name: tried afresh
        ff.save_settings({"model": got}); more = aimodels._dearer(got, now)
        self.say(f"Using {aimodels.name(got)} from now on. " + ("I don't know its price yet." if aimodels.price(got) is None else
                 f"It costs {'more: ' if more else 'less: ' if aimodels._dearer(now, got) else 'the same: '}{aimodels.price_words(got)}."), "happy")
        threading.Thread(target=ff.check_brain, name="models", daemon=True).start()       # is it open to this key? The menu and the next request then know
        return None

    def _pick_from_service(self, w, command, plugged):
        """The same for another service or a model on this computer: names from its own list."""
        url, now, key = plugged
        if w[0] == "newest":
            return ff.NOT_MINE
        if self.args.dry_run:
            print(f"\n> {command}   (which model at {url})"); return None
        try:
            status, out = brain.http("GET", url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=6.0)
            ids, prices = aimodels.read_list(out) if status < 400 else ([], {})
        except OSError:
            ids, prices = [], {}
        chat = [i for i in ids if not aimodels.NOT_CHAT.search(i)]
        if w[0] == "list":
            print(f"\n> {command}   (models at {url})")
            self.say(f"There {'are' if len(chat) != 1 else 'is'} {len(chat)} there. I'm using {now or 'none yet'}. " + (f"Some others: {', '.join([i for i in chat if i != now][:4])}. Say use the model, and its name." if len(chat) > 1 else "") if chat
                     else "It didn't give me a list of its models.", "heard")
            return None
        got = aimodels.closest(" ".join([w[1], ".".join(str(n) for n in w[2])]) if w[0] == "use" else w[1], chat)
        if not got:
            if w[0] == "named":
                return ff.NOT_MINE
            print(f"\n> {command}   (no such model at {url})")
            self.say(f"The AI you've connected doesn't list a model called {w[1].title()}.", "heard"); return None
        print(f"\n> {command}   (model: {got})")
        aimodels.service_back(url, got); ff.save_settings({"brain_model": got, "key_ok": None})
        p, was = prices.get(got), prices.get(now)
        self.say(f"Using {got} from now on." + (f" It costs ${p[0]:.2g} in and ${p[1]:.2g} out per million tokens." if p and p != was else ""), "happy")
        return None

    def model_ask(self):
        """A function(prompt) -> text on whichever model is connected, or None (basic mode, no key)."""
        cfg = ff.load_settings()
        if getattr(self.args, "no_llm", False) or not cfg.get("ai", True):
            return None
        plugged = ff.other_brain(args=self.args)
        if plugged:
            return lambda q: brain.ask_openai(q, plugged[0], plugged[1], plugged[2])
        if not (os.environ.get("ANTHROPIC_API_KEY") or (cfg.get("claude_key") and cfg.get("key_ok") is not False)):
            return None
        model = self.args.model or cfg.get("model") or brain.DEFAULT_MODEL

        def ask(q):
            if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
                os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"])
            brain.used = {"in": 0, "out": 0, "model": model}
            out = brain.ask_text(q, model=model)
            spent = ff.add_usage(brain.used)
            if spent: print(f"   ({spent['in']:,} tokens in, {spent['out']:,} out, about {ff.money(spent['cost'])})")
            return out
        return ask

    def page_text(self, hwnd):
        try:
            found = source.behind(hwnd)
            return (found or {}).get("text", "")[:12000]
        except Exception:
            return ""

    def screenshot(self, window_only):
        """Save a picture of the screen (or just the active window) to the screenshot folder (Settings), and put it on the clipboard."""
        from PIL import ImageGrab
        folder = extras.shot_dir()
        path = os.path.join(folder, time.strftime("Screenshot %Y-%m-%d %H.%M.%S.png"))
        hwnd = self.window() if window_only else None
        if self.args.dry_run:
            print(f"   (would save a screenshot to {folder})"); return
        zoomer.release(); zoomer.bubble_hide(); time.sleep(0.35)          # keep the bubble out of the picture
        try:
            box = None
            if hwnd:
                l, t, r, b = screen._window_rect(hwnd); box = (max(0, l), max(0, t), r, b)
            shot = P.screen_grab(bbox=box, all_screens=box is None)
            try:
                ff._clip_image(shot)                                   # on the clipboard, ready to paste
            except Exception:
                pass
            if extras.keep_shots():
                shot.save(path)
            try:
                clips.add_image(shot, "Screenshot")              # and on your clip shelf: "paste my last screenshot"
            except Exception:
                pass
        finally:
            zoomer.bubble("", "listening", ttl=15)
        if not extras.keep_shots():
            self.say("Screenshot copied. Paste it wherever you like.", "happy"); return None
        print(f"   saved {path}")
        self.say(f"Saved to your screenshot folder, {os.path.basename(folder)}, and copied.", "happy")
        return path

    def read_screen(self):
        """Read out what the active window says: the text Windows knows about, or OCR when there is little of it."""
        hwnd = self.window()
        if not hwnd:
            self.say("I can't find a window to read.", "sad")
            return
        zoomer.bubble("Reading...", "working", ttl=30)
        t0 = time.perf_counter()
        found = source.behind(hwnd)
        if found:                                                        # the page or file itself: every word, no scrolling
            lines = [found["text"][:6000]]
            print(f"   {found['kind']} read directly in {(time.perf_counter() - t0) * 1000:.0f} ms ({len(found['text'])} characters)")
        else:
            lines = [e["name"] for e in screen.read(hwnd, rich=True) if e["role"] in ("text", "ocr", "document", "link", "listitem") and len(e["name"]) > 2]
        if len(" ".join(lines)) < 80:                                    # hardly anything exposed: read the pixels
            import ocr
            lines = [l["text"] for l in ocr.read_rect(screen._window_rect(hwnd))]
        text = " ".join(" ".join(lines).split())
        if not text:
            self.say("I can't make out any words there.", "sad")
            return
        print(f"   read {len(text)} characters from {screen.window_title(hwnd)[:40]}")
        shown = max(5.0, min(20.0, len(text) / 11.0))
        self.text_until = time.monotonic() + shown
        zoomer.bubble(text, "heard", ttl=shown + 12)
        if self.mouth and ff.load_settings().get("speak", True):
            self.mouth.say(text[:900])

    def simple(self, part, hwnd=None):
        """Can Bubbl carry out this instruction by itself, with no model? Returns (yes or no, the window it would leave us in)."""
        hwnd = hwnd or self.window()
        if re.match(r"^(?:open|click|select|play|pick|choose|go to) (?:on )?(?:the |that |this )?(?:first|second|third|last|top|next|previous|most recent|latest|newest|largest|biggest|oldest|one|it|them|link|result|video|folder it)\b", part, re.I) \
                and not re.match(r"^(?:open|show)(?: me)? (?:the |my )?(?:most recent|latest|last|newest) screen ?shot", part, re.I):
            return False, hwnd                                 # "open the first link", "click the top result": which one takes looking, and that is a model's job
        if re.match(r"^(?:type|write|enter|put) .+ (?:in|into|on) (?:the |my )?[\w ]{2,30}(?:box|field|bar|cell|line|body|subject|title|form)$", part, re.I):
            return False, hwnd                                 # typing into a named box: the box has to be found first
        if ff.OUR_SEARCH.match(part) or ff.OUR_READBACK.match(part) or ff.OUR_SETTINGS.match(part) or ff.OUR_FAQ.match(part) or ff.OUR_BUBBLE.match(part) or ff.OUR_BUBBLE_HOME.match(part) or ff.OUR_BUBBLE_SIZE.match(part) \
                or ff.OUR_SHOT.match(part) or ff.OUR_READ_SCREEN.match(part) or ff.OUR_LOG.match(part) or ff.OUR_PACE.match(part) \
                or ff.OUR_SPOT_CLEAR.match(part) or ff.OUR_LINK.match(part) or ff.OUR_USAGE.match(part) or ff.OUR_BRIGHT.match(part) or ff.OUR_PRESENCE.match(part) or ff.OUR_MICS.match(part) \
                or ff.OUR_DRAW.match(part) or ff.OUR_DRAW_OPEN.match(part) or ff.OUR_DRAW_CHAIN.match(part) or ff.OUR_MODEL.match(part) or ff.OUR_SLIDE_N.match(part) or any(rx.match(part) for rx, _ in ff.OUR_SLIDES) or any(rx.match(part) for rx, _, _ in ff.OUR_SCREENS):
            return True, hwnd
        if ff.local_key(part) or everyday.whole(part) or self.showtime_is(part):
            return True, hwnd
        if ff.OUR_PASTE_HERE.match(part):
            return True, hwnd                                  # "open Notepad and paste the following text": Ctrl+V where the last step left us (2026-12-20)
        m = ff.OUR_OPEN.match(part)
        if m and m.group(1).lower() in ("open", "launch", "start", "run", "pull up", "bring up") and len(m.group(2).split()) <= 3:
            return True, (None if self.site_for(m.group(2)) else screen.match_window(m.group(2))) or hwnd       # an app to start, a site, or one already open: all done here
        if m and (self.site_for(m.group(2)) or screen.match_window(m.group(2))):
            return True, (None if self.site_for(m.group(2)) else screen.match_window(m.group(2))) or hwnd
        m = ff.OUR_WINDOW.match(part)
        if m:
            return bool(m.group(2).strip() in ("", "it", "this", "that") or screen.match_window(m.group(2))), hwnd
        m = re.match(r"^(?:switch|go|jump) (?:over |back )?to (?:the |my )?(.+?)(?: window| app)?$", part, re.I)
        if m:
            target = screen.match_window(m.group(1))
            return bool(target), target or hwnd
        if re.match(r"^(?:type|write|press|hit|scroll) ", part, re.I):
            return True, hwnd
        m = re.match(r"^(.*\S) (?:in|on|inside) (?:the |my )?([\w .-]{2,30}?)(?: window| app)?$", part, re.I)
        if m and screen.match_window(m.group(2)):          # "click export in the test pad": judge it against that app
            part, hwnd = m.group(1), screen.match_window(m.group(2))
        return bool(hwnd) and brain.quick(part, screen.read(hwnd)) is not None, hwnd

    def all_simple(self, parts):
        hwnd = None
        for part in parts:
            ok, hwnd = self.simple(part, hwnd)     # each part is judged in the app the one before it left us in
            if not ok:
                return False
        return True

    # ---- one action
    def stale_target(self, combo):
        """Is it unsafe to press this now? A key that closes something (Alt+F4, Ctrl+W) goes only to the window that was in
        front when the request was said (or the one this request itself brought forward), never to the desktop, the
        taskbar or Bubbl, and not when the request is old. (2026-12-20: "close this window" waited 30 s, the windows in
        front had changed, and Alt+F4 went to others.) Returns what to say, or "" when it is fine."""
        key = combo.lower().replace(" ", "")
        if key not in ff.CLOSING_KEYS:
            return ""
        try:
            fg = screen.foreground_window(); cls = screen._class(fg) if fg else ""
        except Exception:
            return "I couldn't tell which window is in front, so I left it."
        if not fg or cls in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd") or screen.ours(screen.window_title(fg)):
            return "There's no app window in front to close, so I left it."      # Alt+F4 on the desktop is Shut down Windows
        forced = getattr(self, "forced", None)
        if forced and fg == forced:
            return ""                                                            # this request brought that window forward itself
        tgt = getattr(self, "target_at_heard", None)
        if tgt and tgt[0] and fg != tgt[0]:
            return f"That window changed while I was busy, so I didn't close anything. Say it again if you still want {screen.window_title(fg)[:40] or 'it'} closed."
        if tgt and time.monotonic() - tgt[2] > 8.0:
            return "That took me too long, so I didn't close anything. Say it again if you still want it closed."
        return ""

    def execute(self, action, elements):
        do = action["do"]
        if self.stopped():
            return "cancelled by voice"
        no = helpkind.refused(self, do)
        if no:
            return no
        if do in ("click", "type", "key", "press", "drag", "scroll") and not self.args.dry_run:
            asked = str(getattr(self, "as_heard", "") or "")
            # The same thing over and over is a model that is stuck: stop and say so (it once clicked a name and its action
            # menu twenty times, and pressed Shift+Right ninety, 2026-12-17).
            sig = (do, action.get("id") if do == "click" else str(action.get("keys") or action.get("key") or action.get("text") or "")[:40])
            acts = self.__dict__.setdefault("_acts", []); acts.append(sig)
            if len(acts) >= 6 and (len(set(acts[-6:])) <= 2) and do == "click":
                return "refused: you have clicked the same one or two controls six times. Stop, and tell the person what you are stuck on."
            if do in ("key", "press") and acts[-12:].count(sig) >= 12:
                return "refused: the same key twelve times in a row. Stop selecting by arrow keys: to copy words off a page, say which words and stop; Bubbl copies text without selecting it."
            if do == "type" and not re.search(r"\b(?:type|write|enter|put|fill|search|look up|reply|comment|post|message|email|e-mail|note|name|rename|address|url|title|subject|say|dictate|add|answer|tell|text|send|dm|ping|let|remind|respond)\b", asked, re.I):
                return ("refused: the request did not ask for typing. Do not type into a page to find or copy text. If the person wanted text copied or pasted, "
                        "stop and tell them; Bubbl copies text off the page and pastes with Ctrl+V itself.")
            try:
                fg = screen.foreground_window(); where_now = screen.window_title(fg) + " " + (source.where(fg) if fg else "")
            except Exception:
                where_now = ""
            if ff.PICKER.search(where_now) and not ff.PICKER.search(asked):
                return ("refused: the browser is showing its profile picker, which is the person's choice. Do not click or type there. "
                        "Stop and tell them the browser is asking which profile to use, so they can pick theirs.")
            el = next((e for e in elements if e["id"] == action.get("id")), None) if action.get("id") is not None else None
            try:                                                  # the browser's own bar (tabs, profile, extensions): not the page
                if el is not None and do == "click" and fg and screen.is_browser(fg):
                    top = screen._window_rect(fg)[1]; l, t, r, b = el["rect"]
                    on_page = any(e.get("role") == "document" and e["rect"][0] <= l and e["rect"][1] <= t and r <= e["rect"][2] and b <= e["rect"][3] for e in elements)
                    if not on_page and el["rect"][1] < top + 150 and el.get("role") in ("button", "menu item", "splitbutton") and not re.search(r"^(?:back|forward|reload|refresh|new tab|close|minimi[sz]e|maximi[sz]e|restore|home)\b", str(el.get("name", "")), re.I) \
                            and not re.search(r"\b(?:profile|account|extension|bookmark|tab|toolbar|menu|chrome|edge|browser)\b", asked, re.I):
                        return f"refused: \"{el['name'][:50]}\" is part of the browser itself (its toolbar), not the page. To go to a site, open its address instead."
            except Exception:
                pass
            if el is not None and ff.ACCOUNTISH.search(str(el.get("name", ""))) and not ff.ACCOUNTISH.search(asked):
                return f"refused: \"{el['name'][:60]}\" is a profile, account or sign-in control, and the request was not about that. Never click it; find another way or stop and say what is in the way."
        if do == "say":
            self.say(str(action.get("text", ""))[:320])
            return "ok"
        if do == "wait":
            time.sleep(max(0.2, min(5.0, float(action.get("seconds", 1)))))
            return "waited"
        if do == "point":
            el = next((e for e in elements if e["id"] == action.get("id")), None)
            if el is None:
                return "failed: no control with that id"
            if getattr(self, "tutor", None) == "do":
                # Teaching by doing: one place lit at a time, numbered, and the click that follows goes through it.
                self.step += 1; self.pointed = el["id"]; note = str(action.get("text", ""))[:160]
                zoomer.spot([{"rect": el["rect"], "text": note, "n": self.step}], ttl=20)
                print(f"   step {self.step}: {el['name'][:40]!r}: {note[:70]}")
                time.sleep(min(3.2, 1.1 + len(note) / 28.0))        # long enough to read it before the click
                return "shown: now click it yourself to carry the step out"
            self.points.append({"rect": el["rect"], "text": str(action.get("text", ""))[:160]})
            numbered = len(self.points) > 1
            zoomer.spot([{**pt, "n": n if numbered else 0} for n, pt in enumerate(self.points[-8:], 1)], ttl=min(90, 16 + 7 * len(self.points)))
            print(f"   pointing at {el['name'][:40]!r}: {str(action.get('text', ''))[:60]}")
            return "shown: it is lit up on screen with your words beside it"
        if do == "diagram":
            nodes = [n for n in action.get("nodes", []) if isinstance(n, dict) and n.get("label")]
            links = [[l.get("from"), l.get("to"), l.get("label", "")] if isinstance(l, dict) else list(l) for l in action.get("links", [])]
            if not nodes:
                return "failed: a diagram needs nodes"
            ok = zoomer.diagram(str(action.get("title", ""))[:70], nodes, links, ttl=90)
            self.last_diagram = (str(action.get("title", ""))[:70], nodes, links)      # "save that as a Visio diagram"
            print(f"   diagram: {action.get('title', '')!r}, {len(nodes)} boxes, {len(links)} arrows")
            return "shown: the diagram is on screen" if ok and ok.get("ok") else "failed: the diagram could not be drawn"
        if do == "build":
            return pages.model_call(self, action)
        if do == "webcam":
            return webcam.model_call(self, action)
        if do == "city":
            told = mycity.from_model(self, str(action.get("name", "")), getattr(self, "turn", None), ff.save_settings, ff.load_settings)
            self.acted = self.acted or told.startswith("saved"); return told
        if do == "own":
            phrase = str(action.get("phrase", "")).strip().lower()
            if phrase not in brain.OWN or getattr(self, "_own", False):
                return "failed: not one of Bubbl's own commands"
            print(f"   (Bubbl's own command: {phrase})")
            self._own = True
            try:
                self.handle(phrase, keep_app=True)
            finally:
                self._own = False
            self.acted = True
            return "done, and the person has been told. Finish with an empty say."
        if do == "read":
            given = getattr(self, "page_given", None)
            if given and given[0] == self.window() and int(action.get("start", 0) or 0) < given[1]:
                action = {**action, "start": given[1]}           # the first part is already in front of the model: carry on from where it ended
            found = source.behind(self.window())
            if found and int(action.get("start", 0) or 0) >= len(found["text"]):
                return "You already have the whole of this page's text above. There is no more."
            print(f"   read {found['kind']} directly: {len(found['text'])} characters" if found else "   nothing to read directly")
            return source.excerpt(found, action.get("start", 0), int(action.get("size", 6000)))        # a page at a time: the model asks for the next part if it needs it
        if do == "messages":
            return sending.ask_all(self, action.get("messages"))
        if do == "confirm":
            ok = self.confirm(str(action.get("question", "Go ahead"))[:140].rstrip("?. "))
            return "confirmed: the person said yes" if ok else "cancelled: the person did not say yes"
        if do == "open":
            if re.match(r"\s*https?://", str(action.get("name", "")), re.I):
                return self.open_link(action["name"])                # a model that gave a link as an app's name
            return self.open_app(str(action.get("name", "")))
        if do == "link":
            return self.open_link(action.get("url", ""))
        if do == "window":
            hwnd = self.go_to(str(action.get("title", "")))
            return f"now in {screen.window_title(hwnd)}" if hwnd else "failed: no open window matches that"
        if do == "click":
            el = next((e for e in elements if e["id"] == action["id"]), None)
            if el is None:
                return "failed: no control with that id"
            l, t, r, b = el["rect"]
            if screen.off_screen(el["rect"]) and not self.args.dry_run:
                # The button hangs off the edge of the screen (the window was pushed off it): bring the window back into view
                # first, then find the same button again, so the click lands on it and the lens can be seen on it.
                hwnd = self.window()
                if hwnd and screen.into_view(hwnd):
                    print("   (the window hung off the screen: brought it back into view)"); time.sleep(0.35)
                    again = next((e for e in screen.read(hwnd) if e["name"] == el["name"] and e["role"] == el["role"]), None)
                    if again is not None:
                        el = again; l, t, r, b = el["rect"]
            cx, cy = (l + r) // 2, (t + b) // 2
            name = el["name"] or el["role"]
            if self.user_busy():
                return self.give_way()
            how = action.get("how", "")
            tutor = getattr(self, "tutor", None)
            if tutor == "show":
                return "not clicked: they asked you to show without clicking. Use point_out instead."
            if tutor == "do" and not self.args.dry_run:
                if getattr(self, "pointed", None) != el["id"]:       # the model went straight to the click: light the place up first anyway
                    self.step += 1
                    zoomer.spot([{"rect": el["rect"], "text": f"Click {name}"[:80], "n": self.step}], ttl=20); time.sleep(1.2)
                self.pointed = None; zoomer.spot_clear(); time.sleep(0.15)
            verb = {"double": "Double-clicking", "right": "Right-clicking"}.get(how, "Clicking")
            print(f"   -> {verb.lower().replace('ing', '')} {el['role']} \"{name}\"")
            self.narrate(f"{verb} {name}.")
            fast = ff.load_settings().get("pace") == "fast"          # fast mode: barely pause, for when you trust it
            zoomer.focus(rect=el["rect"], label=f"{verb} {name}", hold=ff.DWELL + 12)
            if not self.args.dry_run:
                hands.glide_to(cx, cy)                          # practice mode never moves the real pointer
                zoomer.lens_on(el["rect"])                       # never click ahead of the lens: the place is framed first, in fast mode too
            quick_again = time.monotonic() - self.last_click < 3.0     # mid-job: the lens is already there, no need to linger
            pause = 0.12 if fast else (0.3 if quick_again else ff.DWELL)
            self.last_click = time.monotonic() + pause
            end = time.monotonic() + pause
            while time.monotonic() < end:
                time.sleep(0.03)
                if self.stopped():
                    zoomer.release()
                    return "cancelled by voice"
                mx, my = hands.cursor()
                if not self.args.dry_run and math.hypot(mx - cx, my - cy) > 14:     # a dry run never moved the pointer there
                    return self.give_way()
            if (action.get("risky") or brain.RISKY.search(name)) and not self.confirm(f"About to click {name}"):
                zoomer.release()
                if getattr(self, "timed_out", False):
                    self.pending_click = (time.monotonic(), dict(action), elements, name)     # say yes in the next little while and it still happens
                return "cancelled: not confirmed"
            if not self.args.dry_run:
                {"double": hands.double_click, "right": hands.right_click}.get(how, hands.click)()
            self.acted = True; sending.clicked(self, name, el["role"])
            if re.search(r"\bsend\b", name, re.I): sending.sent(self)
            zoomer.focus(rect=el["rect"], label=f"Clicked {name}", hold=0.25 if fast else 0.6, color="#C4B5FD", ripple=True)
            time.sleep(0.15 if fast else 0.45)
            return "clicked"
        if do == "drag":
            a = next((e for e in elements if e["id"] == action.get("from")), None); b = next((e for e in elements if e["id"] == action.get("to")), None)
            if a is None or b is None:
                return "failed: no control with that id"
            if self.user_busy():
                return self.give_way()
            ax, ay = (a["rect"][0] + a["rect"][2]) // 2, (a["rect"][1] + a["rect"][3]) // 2
            bx, by = (b["rect"][0] + b["rect"][2]) // 2, (b["rect"][1] + b["rect"][3]) // 2
            print(f"   -> drag \"{a['name']}\" to \"{b['name']}\"")
            self.narrate(f"Dragging {a['name']} to {b['name']}.")
            zoomer.bubble(f"Dragging {a['name'][:30]} to {b['name'][:30]}", "working", ttl=20)
            if not self.args.dry_run:
                hands.drag(ax, ay, bx, by)
            self.acted = True
            return "dragged"
        hwnd = self.window()
        if hwnd and self.listener is None:
            screen.activate(hwnd)  # typed mode: keys must go to the target, not our terminal
            time.sleep(0.15)
        mx, my = hands.cursor()
        if do == "find":
            ws = re.findall(r"[a-z0-9]{2,}", str(action.get("words", "")).lower())
            hits = [e for e in elements if any(w in e["name"].lower() or w in str(e.get("value", "")).lower() for w in ws)][:40]
            return screen.as_text(hits) if hits else "No control on screen has that in its name."
        if do == "brep":
            act = str(action.get("action", "get_state")); args = {k: action[k] for k in ("edits", "code", "name", "value", "view", "text") if k in action}
            if act not in brepcode.ACTIONS:
                return f"failed: BREPcode has no action called {act}"
            if act == "catalog_find": args["apply"] = True
            print(f"   -> BREPcode {act} " + (str(args.get("name") or args.get("view") or args.get("text") or (f"{len(args.get('edits') or [])} edit(s)" if act == "edit_code" else "")))[:60])
            if self.args.dry_run:
                return "done"
            if act != "get_state":
                zoomer.bubble({"edit_code": "Editing the model's code", "set_code": "Writing the model", "set_param": f"Setting {args.get('name', 'a parameter')}", "set_view": f"{str(args.get('view', '')).title()} view",
                               "fit": "Bringing the model into view", "catalog_find": "Asking the BREPcode catalogue", "build": "Rebuilding"}.get(act, "Working in BREPcode"), "working", ttl=30)
            out = brepcode.call(act, **args)
            if "error" in out:
                return "failed: " + str(out["error"])[:300]
            if act != "get_state": self.acted = True
            return brepcode.brief(out, 5000) if ("code" in out or "status" in out) else json.dumps(out)[:1500]
        if do == "shot":
            of = str(action.get("of") or "screen"); print(f"   -> paste a picture of {of}")
            if self.args.dry_run:
                return "pasted"
            from PIL import ImageGrab
            back = screen.foreground_window(); target = None if of.lower() in ("screen", "the screen", "desktop") else (screen.match_window(of) or screen.guess_window(of))
            if of.lower() not in ("screen", "the screen", "desktop") and not target:
                return f"failed: no window called {of} is open"
            zoomer.bubble(f"Taking a picture of {of}", "working", ttl=6)
            if target and target != back:
                screen.activate(target); time.sleep(0.5)

            time.sleep(0.15); picture = P.screen_grab(bbox=screen._window_rect(target) if target else None, all_screens=False)
            if target and back and target != back:
                screen.activate(back); time.sleep(0.45)
            ok = hands.paste_image(picture); self.acted = True
            return "pasted the picture" if ok else "failed: the clipboard was busy"
        if do == "type":
            text = edits.addresses(keyspeak.symbols(str(action["text"]), plain_dash=bool(ff.load_settings().get("typing_plain_dash"))))
            if getattr(self, "_local_type", False):
                text = edits.dictated(text, ff.spoken_marks)            # said aloud: "hello comma world" is "hello, world"
            print(f"   -> type {text!r}")
            self.narrate(f"Typing: {text[:80]}" if len(text) <= 80 else f"Typing {len(text.split())} words, starting: {text[:50]}")
            zoomer.focus(x=mx, y=my, label=("Pasting it in one go" if "\n" in text.strip() else f"Typing: {text}"[:70]), hold=1.2 + min(2.0, len(text) * 0.01))
            if self.args.dry_run:
                return "typed"
            time.sleep(0.3)                           # a click needs a moment to put the cursor in the box, or the first letters are lost
            text = edits.spaced(text, edits.Box.focused())     # "...a drainage hole." then an address: a space between, not "hole.sam@"
            hands.type_text(text)
            self.acted = True; sending.typed(self, text)
            searchy = False
            try:                                                  # a search or address box gets a query, not prose: what follows is a new request
                fe = screen._client().GetFocusedElement(); searchy = bool(re.search(r"search|address|find|query|url|location|filter", str(fe.CurrentName or "") + " " + str(fe.CurrentAutomationId or ""), re.I))
            except Exception:
                pass
            if len(text.split()) >= 5 and not searchy and (re.search(r"[.!?,]", text) or len(text.split()) >= 9):
                self.typed_at, self.typed_in = time.monotonic(), screen.foreground_window()     # prose went into a box: what they say next may be more of it
                ff.mark_heard(text, "typed")
            # Check the work: read the box back and make sure what was asked for is really there.
            time.sleep(0.2)
            shown = screen.focused_text()
            if shown and text not in shown and len(text) > 2:
                for k in (1, 2, 3):                   # the usual slip: the box missed the first letter or two
                    if shown.startswith(text[k:]):
                        hands.press("home"); hands.type_text(text[:k]); hands.press("end")
                        time.sleep(0.15)
                        shown = screen.focused_text()
                        break
                if text not in shown:
                    print(f"   (the box shows {shown[:60]!r})")
                    return "typed, but the box does not show all of it: check before going on"
            return "typed"
        if do == "key":
            combo = str(action["combo"])
            stale = self.stale_target(combo)
            if stale:
                print(f"   -> not pressing {combo}: {stale}")
                self.say(stale, "heard")
                return "cancelled: the window changed"
            print(f"   -> press {combo}" + (f" in {screen.window_title(screen.foreground_window())[:60]!r}" if combo.lower().replace(" ", "") in ff.CLOSING_KEYS else ""))
            if action.get("risky") and not self.confirm(f"About to press {combo}"):
                return "cancelled: not confirmed"
            send_key = not action.get("risky") and not self.args.dry_run and sending.is_send(self, combo)
            if send_key and not self.confirm("About to send this"):
                return "cancelled: not confirmed"
            losing = ff.closes_unsent(combo)
            if losing and not action.get("risky") and not self.confirm(f"About to close {losing}, which may lose what is in it"):
                return "cancelled: not confirmed"
            zoomer.focus(x=mx, y=my, label=f"Pressing {combo}", hold=0.9)
            for _ in range(max(1, min(50, int(action.get("times", 1))))):
                if not self.args.dry_run and not hands.press(combo):
                    return "failed: unknown key"
                time.sleep(0.03)
            self.acted = True
            if send_key or action.get("risky") and sending.ENTER.match(combo): sending.sent(self)
            return "pressed"
        if do == "scroll":
            print(f"   -> scroll {action['notches']}")
            if not self.args.dry_run:
                hands.scroll(action["notches"])
            self.acted = True
            return "scrolled"
        return "unknown action"

    # ---- one command
    def run(self, command, heard=None):
        """Carry out one request. Quiet and out of sight (presence 0 and 1) hand the screen back afterwards: the window
        the person was in comes forward again, the mouse goes back where it was, and the bubble says the job is done."""
        lvl = ff.presence(); back = None
        if lvl <= 1 and not command.startswith(ff.DICT) and not self.args.dry_run:
            back = (int(P.foreground_window() or 0), P.cursor_pos())
        self.spoke = False; self.acted = False
        # A new request: no yes carries over from the last one (2026-12-20: a yes to closing one window closed two more,
        # 1 s and 10 s later, "you already said yes"). And the window it was said about, as it was when heard.
        self.req_id = getattr(self, "req_id", 0) + 1; self.approval = None; self.approved_until = 0.0
        if not getattr(self, "target_at_heard", None):          # set by the listening loop when it was heard; a typed request sets it here
            try:
                h = screen.foreground_window(); self.target_at_heard = (h, screen.window_title(h) if h else "", time.monotonic())
            except Exception:
                self.target_at_heard = None
        try:
            return self._run(command, heard)
        finally:
            self.target_at_heard = None
            if back:
                self.hand_back(command, back)

    def hand_back(self, command, back):
        plain = ff.normalize(command.lstrip(ff.UNSURE))
        # "Open Chrome", "switch to Claude", "move this window": going there IS the request, so nothing is put back.
        going = bool(ff.OUR_OPEN.match(plain) or re.match(r"^(?:switch|go|change|jump|flip|bring|show|move|put|snap|maximi[sz]e|minimi[sz]e|close|open|start|next|previous|last|first)\b", plain, re.I))
        try:
            if not going and not self.yielded and back[0] and P.is_window(back[0]) and int(P.foreground_window() or 0) != back[0]:
                screen.activate(back[0]); P.set_cursor_pos(int(back[1][0]), int(back[1][1]))
                print("   (handed the screen back)")
            if self.acted and not self.spoke and not self.yielded:
                zoomer.bubble(f"Done: {plain[:70]}", "happy", ttl=25)
        except Exception as e:
            print(f"   (could not hand the screen back: {type(e).__name__})")

    def _remember_request(self, heard, command, lines, seconds, timing_line="", error=None, pictures=()):
        """What the last request was and what it did, for "auto improve" feedback about it. Not the feedback itself."""
        if ff.OUR_AUTOIMPROVE.match(command.strip(" .!?")):
            return
        try:
            win = screen.window_title(screen.foreground_window()) or ""
        except Exception:
            win = ""
        self.last_req = {"heard": heard if heard is not None else command, "command": command, "seconds": round(seconds, 2),
                         "did": [l.strip() for l in "".join(lines).splitlines() if l.strip()][:40], "timing": timing_line or "",
                         "error": error, "window": win, "pictures": list(pictures), "at": time.strftime("%H:%M:%S")}

    def _run(self, command, heard=None):
        """Carry out one request. When recording is on, also keep a picture of the screen before and after,
        what was heard, what it did and how long it took, so a request can be looked at afterwards."""
        self.raw_heard = heard
        if command.startswith(ff.DICT):
            return self.handle(command)
        import contextlib
        if not self.args.record:
            # Not recording: still remember what this request did, so "Bubbl auto improve: that took too long" has it (2026-12-20).
            tee, t0 = ff.Tee(sys.stdout), time.perf_counter()
            try:
                with contextlib.redirect_stdout(tee):
                    return self.handle(command)
            finally:
                self._remember_request(heard, command, tee.lines, time.perf_counter() - t0)
        day = os.path.join(ff.SESSIONS, time.strftime("%Y-%m-%d"))
        os.makedirs(day, exist_ok=True)
        stem = time.strftime("%H%M%S")
        before = ff.grab_screen(os.path.join(day, f"{stem}_1_before.jpg"))
        film = ff.Filmstrip()
        tee, t0, error = ff.Tee(sys.stdout), time.perf_counter(), None
        import timing
        timing.install(); timing.start()
        try:
            with contextlib.redirect_stdout(tee):
                self.handle(command)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            raise
        finally:
            spent = timing.stop()                              # the request's own time, before the recording's settle pause and pictures
            time.sleep(0.9)                                    # let the screen settle so "after" shows the result
            after = ff.grab_screen(os.path.join(day, f"{stem}_2_after.jpg"))
            strip = film.save(os.path.join(day, f"{stem}_3_filmstrip.jpg"))
            heardlog.note_pictures([os.path.join(day, n) for n in (before, after, strip) if n])     # kept an hour, then deleted
            entry = {"filmstrip": strip, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "heard": heard if heard is not None else command, "command": command,
                     "seconds": round(time.perf_counter() - t0, 2), "what_it_did": [l.strip() for l in "".join(tee.lines).splitlines() if l.strip()],
                     "error": error, "before": before, "after": after}
            with open(os.path.join(day, "requests.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
            private = bool(heardlog.secret_on_screen())                  # grey pictures: not offered to anyone
            self._remember_request(heard, command, tee.lines, entry["seconds"], timing.line(spent), error,
                                   [] if private else [os.path.join(day, n) for n in (before, after, strip) if n])
            with open(os.path.join(day, "log.md"), "a", encoding="utf-8-sig") as f:      # the same thing, for people to read
                f.write(f"## {entry['time'][11:]}  {command}\n\n")
                if heard is not None and heard != command:
                    f.write(f"- Heard: \"{heard}\"\n")
                f.write(f"- Took {entry['seconds']} s" + (f", error: {error}" if error else "") + "\n")
                f.write(f"- Time: {timing.line(spent)}\n")
                for line in entry["what_it_did"][1:]:
                    f.write(f"- {line}\n")
                f.write(f"- Screen: [before]({before}) / [after]({after}) / [filmstrip]({strip})\n\n")
            shots = sorted(p for d in os.listdir(ff.SESSIONS) for p in [os.path.join(ff.SESSIONS, d)] if os.path.isdir(p)
                           for p in [os.path.join(p, n) for n in os.listdir(p) if n.endswith(".jpg")])
            for old in shots[:-ff.KEEP_REQUESTS * 2]:             # keep the recordings from growing without limit
                try:
                    os.remove(old)
                except OSError:
                    pass

    def build_page(self, command, plain, t0, keep_app=False):
        """Something to build in a window (pages.py): straight to the model, with none of the handlers for other things in between."""
        cfg = ff.load_settings()
        if not self.args.model_given:
            self.args.model = cfg.get("model", brain.DEFAULT_MODEL)
        if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"]) or ""
        self.page_note = False; self.page_given = None; self.tutor = None; self.step = 0; self.pointed = None; self.points = []; self.acted = False
        self.turn = [plain, []]; self.history.append(self.turn); self._building = True; brain.ROOM["other"] = 12000
        try:
            return self.think(command, plain, t0, keep_app)
        finally:
            self._building = False; brain.ROOM["other"] = 2000

    def think(self, command, plain, t0, keep_app=False):
        """Nothing on this PC knows how to do it outright, so it goes to a model (if there is one): the last stop for any request,"""
        # and the first stop for a sentence with several steps that cannot all be done by rote.
        # First, the everyday questions with a built-in answer (the time in Tokyo, the weather, 5 miles in km, a coin flip, "is it
        # free"): no screen reading and no model, in basic mode too. Everything else in Bubbl has already had its turn.
        building = getattr(self, "_building", False)             # a page to write: the main model, with room for it, not the quick one
        if not building and common.handle(self, plain, command, load_settings=ff.load_settings, save_settings=ff.save_settings, heard=getattr(self, "as_heard", None)):
            return
        cfg = ff.load_settings()
        if not self.args.model_given:
            self.args.model = cfg.get("model") or brain.DEFAULT_MODEL
        if not self.args.no_llm and cfg.get("ai", True) and cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):      # every way in, a first request of several steps too
            os.environ["ANTHROPIC_API_KEY"] = ff.unprotect(cfg["claude_key"]) or ""
        hwnd = self.window(); seen = getattr(self, "_seen", None); self._seen = None
        if seen and seen[0] == hwnd:
            elements, t_read = seen[1], seen[2]
        else:
            _t = time.perf_counter(); elements = screen.read(hwnd) if hwnd else []; t_read = time.perf_counter() - _t
        # A plain question about the world ("how tall is Everest", "look up Ada Lovelace") gets a quick answer card from the
        # web and, if there is one, the turbo model: no screen work, no long wait. Works in basic mode too (no AI needed).
        if not self.unsure and not building and lookup.wants(plain) and self.quick_answer(lookup.query_of(plain), command):
            return
        if self.args.no_llm:
            self.say("I couldn't match that to anything on screen.", "sad")
            return
        if not ff.load_settings().get("ai", True):
            if self.unsure:
                zoomer.bubble("", "listening", ttl=15)         # basic mode, and it may not even have been for us: leave it
            else:
                cm = brain._CLICK.match(plain)
                if cm:
                    # A click on a name it can't place: say what it does see, so they can say it again (never "needs AI").
                    seen = []
                    for e in elements:
                        nm = re.sub(r"\s+", " ", (e.get("name") or "")).strip()
                        if 0 < len(nm) <= 28 and nm.lower() not in {x.lower() for x in seen} and e.get("role") in ("button", "link", "menu item", "tab", "list item", "checkbox", "radio button", "item", "menuitem", "listitem", "hyperlink", None):
                            seen.append(nm)
                        if len(seen) >= 8: break
                    self.say(f"I couldn't find {cm.group(1)}." + (f" I see: {', '.join(seen)}." if seen else ""), "heard")
                else:
                    self.say("That one needs AI, and I'm in basic mode. Say \"AI mode\" or right-click the bubble.", "heard")
                    self.needs_ai = (command, time.monotonic())           # "AI mode" next offers to try it again
            return
        import shutil
        if not ff.other_brain(args=self.args) and not turbo.lane() and not (ff.load_settings().get("claude_key") or os.environ.get("ANTHROPIC_API_KEY")) and not shutil.which("claude"):
            # Straight out of the box: no key, no model. Everything local has already been tried, so say plainly what this needs.
            if self.unsure:
                zoomer.bubble("", "listening", ttl=15)
            else:
                self.say("That one needs an AI key, and I don't have one. Everything else works without it. Right-click me to add a key.", "heard")
            return
        p_for_me = None
        sounds_like_one = self.unsure and bool(ff.COMMANDISH.match(plain) or ff._ASK.match(command) or ff.voice_commandish(command) or re.search(r"\b(?:free ?fall|bubbl|bubble)\b", plain, re.I) or time.monotonic() < getattr(self, "asked_until", 0))
        if self.unsure and not sounds_like_one:
            # Words that name something on the screen ("on the first video, like Skydive but free and open source": a link's
            # own title) are about the screen: taken as a request, not left to the decision model (Jev said 0.17, 2026-12-17).
            try:
                said_words = {w for w in re.findall(r"[a-z0-9']{4,}", plain.lower())} - {"that", "this", "with", "like", "have", "just", "okay", "there", "then", "what", "your"}
                on_screen = [e for e in screen.read(self.window()) if e.get("name") and len(said_words & set(re.findall(r"[a-z0-9']{4,}", e["name"].lower()))) >= 3]
                if on_screen:
                    sounds_like_one = True; print(f"   (it names something on screen: {on_screen[0]['name'][:50]!r})")
            except Exception:
                pass
        if self.unsure and not sounds_like_one and jev.config() and not self.args.dry_run:
            # JEV mode: a decision model says, in a fraction of a second, whether words heard without the wake word were for Bubbl.
            # Only asked when the words do NOT already sound like a command: Jev scores short follow-ups low ("Scroll down
            # further." 0.19, "Escape the zoom." 0.14 in tests/decision_bench.py), so asking first threw real requests away.
            p_for_me = jev.for_me(plain, " | ".join(getattr(self, "turn", (None, []))[1][-3:]) if getattr(self, "turn", None) else "")
            if p_for_me is not None and p_for_me < 0.35:
                ff.mark_heard(command, "ignored"); print(f"   (not for me, says Jev: {p_for_me:.2f})")
                zoomer.bubble("", "listening", ttl=15)
                return
        if self.unsure and not (p_for_me is not None and p_for_me >= 0.65) and not (ff.COMMANDISH.match(plain) or ff._ASK.match(command) or ff.voice_commandish(command) or re.search(r"\b(?:free ?fall|bubbl|bubble)\b", plain, re.I) or time.monotonic() < getattr(self, "asked_until", 0)):
            ff.mark_heard(command, "ignored")
            print(f"   (not for me: {len(plain.split())} words)"); ff.log_note(f"left alone (did not sound like a request, {len(plain.split())} words)")
            zoomer.bubble("", "listening", ttl=15)             # talk in the room, not a request: no model is asked, nothing is spent
            return
        if ff.FRAGMENT.match(plain):
            self.say(f"I only caught \u201c{plain}\u201d. Say it again?", "heard")      # half a sentence: asked here, not sent to a model to ask the same
            return
        if elements and jev.config() and brain._CLICK.match(re.sub(r"^(?:please |can you |could you )+", "", plain.strip().rstrip(".!?"), flags=re.I)):
            # JEV mode: "click the blue export thing" did not match a control by name, so the decision model picks one from
            # the list on screen. Only a confident pick is acted on; otherwise the main model takes it, as before.
            el, conf = jev.pick_control(plain, elements)
            if el is not None and conf >= jev.sure():
                print(f"   (Jev picked {el.get('name', '')[:50]!r}, {conf:.2f} sure)")
                if self.args.dry_run:
                    return
                self.run_plan([{"do": "click", "id": el["id"], "risky": bool(brain.RISKY.search(el.get("name", "")))}], elements)
                return
            print(f"   (Jev was not sure enough ({conf:.2f}): asking the main model)")
        if not getattr(self, "_careful", False) and len(plain.split()) >= 9:
            self._careful = True                               # a long request carries enough words for a model to follow as heard: skip the second, slower listen
        if not getattr(self, "_careful", False):
            # Nothing local fits, so this is headed for a model. Words matter now: listen to it once more with the larger
            # speech model first. If that hears something different, start over with what it heard (it may even be local).
            fine = self.better(getattr(self, "raw_heard", None))
            if fine:
                import voice
                fine = (voice.strip_wake(fine, name=True)[0] or fine).strip()
                if fine and ff.normalize(fine).lower() != plain.lower():
                    print(f"   (heard more carefully: {fine[:100]!r})")
                    self._careful = True
                    try:
                        return self.handle((ff.UNSURE if self.unsure else "") + fine, keep_app=keep_app)
                    finally:
                        self._careful = False
        if not building and not keep_app and helpkind.consider(self, command, plain, ff.load_settings):
            return                                             # it could mean more than one kind of help: asked, or done their usual way
        # Everything below is a job for a model: it looks, acts, and looks again until it is done.
        def observe():
            """The screen for the next step. A page still loading after a click reads as nearly empty: wait for it (up to 3 s)
            rather than telling the model there is nothing there ("I can't see any controls" right after opening a video)."""
            w = self.window() or hwnd; els = screen.read(w, rich=True) if w else []; waited = 0.0          # no window open: nothing to read
            while w and len(els) < 8 and waited < 3.0 and screen.is_browser(w):
                time.sleep(0.5); waited += 0.5; w = self.window() or hwnd; els = screen.read(w, rich=True)
            return els
        lane = [None, time.monotonic(), ""]                 # the model in use, when the wait began, what the bubble was last told
        def progress(n):
            usual = ff.usual_seconds(lane[0]) if lane[0] else None
            lane[2] = (f"Thinking: {plain[:90]}" if n == 1 else f"Step {n}: {plain[:90]}") + (f"  (usually about {usual:.0f} s)" if usual and n == 1 else "")
            zoomer.bubble(lane[2], "thinking", ttl=240); lane[2] = zoomer.last_text
        done = threading.Event()
        def countdown():
            # Every few seconds, while the bubble still shows the wait (or a step that has been up a while): how long is left.
            while not done.wait(4.0) and time.monotonic() - lane[1] < 600:
                if self.yielded or zoomer.presence < 1:
                    continue
                stale_step = zoomer.last_kind == "step" and time.monotonic() - zoomer.last_at > 4.0
                if zoomer.last_text == lane[2] or stale_step:
                    tail = ff.eta_words(ff.usual_seconds(lane[0]) if lane[0] else None, time.monotonic() - lane[1])
                    zoomer.bubble(f"Thinking: {plain[:80]}" + (f"  ({tail})" if tail else ""), "thinking", ttl=240); lane[2] = zoomer.last_text
        threading.Thread(target=countdown, daemon=True).start()
        self._wait = (lane, done)
        plugged = ff.other_brain(args=self.args)
        other = plugged[0] if plugged else None
        said = None
        has_main = bool(other or ff.load_settings().get("claude_key") or os.environ.get("ANTHROPIC_API_KEY") or shutil.which("claude"))
        tb = turbo.lane()
        if tb and tb[0] != "claude" and ((turbo.suits_screen(command) and not building) or not has_main):
            # Turbo: a short, plain request goes to the very fast model first. If it cannot do it, the main model takes over.
            t_url, t_model, t_key, t_svc = tb
            lane[0] = t_model; progress(1)
            print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms, turbo: {t_svc} {t_model})")
            brain.used = {"in": 0, "out": 0, "model": t_model}
            try:
                said = brain.run_openai(command, observe, self.execute, t_url, t_model, t_key, header=self.header)
            except Exception as e:
                print(f"   (turbo did not manage: {str(e)[:140]})")
                said = None if not self.acted else "I lost the connection to the turbo model partway through."
            if said is None and not self.acted and not has_main:
                said = brain.run_loop(command, observe, self.execute, lambda prompt: brain.ask_openai(prompt, t_url, t_model, t_key), self.header, progress=progress)
            ff.add_usage(brain.used)
            if said is None and not self.acted:
                print("   (turbo handed it to the main model)")
                lane[0], lane[1] = None, time.monotonic()
        if said is not None or self.acted:
            pass
        elif other:
            # Any OpenAI-compatible model plugged in as the brain (see README, "Plug in any AI"), with any provider's key.
            _, model, key = plugged
            quick_model = ff.load_settings().get("brain_fast_model")
            if quick_model and not building and len(command.split()) <= 14 and not re.search(r"\b(?:and then|after that|draft|write|reply|summar|diagram|explain|every|each|all of)\b", command, re.I):
                model = quick_model; print(f"   (fast lane: {model})")      # a short, plain request: the cheap quick model they picked
            lane[0] = model or "plugged-in"; progress(1)
            print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms, asking {model or 'the plugged-in model'})")
            brain.used = {"in": 0, "out": 0, "model": model or "plugged-in"}
            try:
                said = brain.run_openai(command, observe, self.execute, other, model, key, header=self.header)      # tools, like Claude: one call does a whole step
            except aimodels.Gone as e:
                said = str(e)                                  # no such model any more, and which one next is theirs to choose: say so, ask nobody else
            except Exception as e:
                print(f"   ({str(e)[:160]})")
                said = None if not self.acted else "I lost the connection to the model partway through."
            if said is None and not self.acted:
                said = brain.run_loop(command, observe, self.execute, lambda prompt: brain.ask_openai(prompt, other, model, key), self.header, progress=progress)
            spent = ff.add_usage(brain.used)
            if spent and (spent.get("in") or spent.get("out")):
                print(f"   ({spent['in']:,} tokens in, {spent['out']:,} out)")
        else:
            print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms)")
            # Fast lane: a short, plain request goes to the small quick model; a long or many-part one to the model you chose.
            words = len(command.split())
            quick_one = not building and ff.load_settings().get("fast_lane", True) and not self.args.model_given and words <= 14 and not re.search(r"\b(?:and then|after that|draft|write|reply|summar|diagram|explain|every|each|all of)\b", command, re.I)
            model = brain.FAST_MODEL if quick_one else self.args.model or brain.DEFAULT_MODEL; asked = model; reason = ""
            model = aimodels.usable(model)                     # its stand-in, when it was found not to work earlier today
            if quick_one:
                print(f"   (fast lane: {model})")
            else:
                print(f"   (asking {model})")
            brain.used = {"in": 0, "out": 0, "model": model}
            lane[0] = model; progress(1)
            try:
                said = brain.run_api(command, observe, self.execute, model=asked, header=self.header)
                spent = ff.add_usage(brain.used)
                if spent:
                    print(f"   ({spent['in']:,} tokens in, {spent['out']:,} out, about {ff.money(spent['cost'])})")
            except Exception as e:
                ff.add_usage(brain.used)  # no credentials, bad key, network: fall back unless we are mid-task
                print(f"   (Claude API unavailable: {type(e).__name__}: {str(e)[:90]}; using the claude command-line tool, which is slower)")
                if self.acted:
                    done.set()
                    self.say("I lost the connection partway through.", "sad")
                    return
                reason = aimodels.why(e, asked)
                if type(e).__name__ not in ("APIConnectionError", "APITimeoutError"):      # with no internet the command could not answer either: no three-minute wait to find out
                    lane[0], lane[1] = "claude-cli", time.monotonic()
                    said = brain.run_loop(command, observe, self.execute, lambda prompt: brain.ask_cli(prompt, self.args.model), self.header, progress=progress)
        done.set()
        if said is not None and lane[0] and not self.yielded:
            ff.note_seconds(lane[0], time.monotonic() - lane[1])
        if self.yielded:
            return
        if said is None:
            self.say((not plugged and reason) or "I couldn't work that one out.", "sad")
        elif not said.strip():
            ff.mark_heard(command, "ignored")
            print("   (the model judged that was not a request: left alone)")
            zoomer.bubble("", "listening", ttl=15)       # it was not for Bubbl after all: say nothing, do nothing
        else:
            told = aimodels.notice(take=True)                  # another model than the chosen one answered: said once, after the answer
            tail = helpkind.take_after(self)                   # the same pick three times running: would they like that every time?
            self.say(" ".join(x for x in (said, told, tail) if x), "happy" if self.acted and said != "Stopped." else "heard")
            if tail: helpkind.offered(self)
            last = {} if tail else ff.load_usage().get("last", {}) if (ff.load_settings().get("show_usage") and not other and getattr(brain, "used", {}).get("in")) else None
            if last:       # shown under the answer, never spoken
                zoomer.bubble(f"{said}  ({last['in'] + last['out']:,} tokens, {ff.money(last['cost'])})", "happy" if self.acted else "heard", ttl=20)

    def run_plan(self, plan, elements):
        if not plan:
            self.say("I couldn't work that one out.", "sad")
            return
        for a in plan:
            if self.execute(a, elements).startswith(("cancelled", "failed")):
                if not self.yielded:
                    self.say("Stopped.")
                return
        if not any(a.get("do") == "say" for a in plan):
            zoomer.bubble("", "happy", ttl=15)
