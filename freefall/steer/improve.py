"""Steerer: "improve yourself". Handing a wish to the coding agent, walking someone to the source, and undoing a change."""
import os
import re
import subprocess
import sys
import time
import hands
import screen
import aisetups
import selfedit
import zoomer
import freefall as ff


class ImproveMixin:
    """Steerer: "improve yourself". Handing a wish to the coding agent, walking someone to the source, and undoing a change."""

    def improve(self, request, saved=False, context=None, once=None):
        """Change Bubbl's own source at the person's request, check it, and keep it only on a yes.
        The request goes to whichever AI the person has (pick_setup) as a prompt with what led up to it. Where the change
        cannot be made (no source here, or no AI), the prompt is saved and the way there is offered. once: the setup named
        in this request ("improve yourself with Codex so ...")."""
        if not request:
            waiting = selfedit.pending()
            if saved or not waiting:
                self.say("There is no saved feedback waiting." if saved else "Tell me what to improve. For example: improve yourself so the bubble is bigger.")
                return
            if not self.confirm(f"You left me this: {waiting[:120]}. Work on it now"):
                return
            request = waiting
        hwnd = self.window()
        prompt = selfedit.build_prompt(request, list(self.history), screen.window_title(hwnd) if hwnd else "", context=context)
        auto = context is not None or saved == "auto"          # "Bubbl auto improve: ...": brief, and nothing asked when it can only be saved
        cfg = ff.load_settings()
        if self.args.dry_run and not getattr(self, "practice_selfedit", False):
            # Practice (tests, the request batteries): never a snapshot, never the coding agent (2026-12-20: a dry run reached it).
            print(f"   (practice: would work on: {request[:80]})")
            self.say(f"Working on it: {request}" if auto else "I'd work on that now.", "heard")
            return
        why_not = selfedit.available()
        which, seen, words = (None, {}, "") if why_not else self.pick_setup(cfg, once)
        if not which:
            if self.args.dry_run:
                self.say("I can't change myself here, so I would save that and offer to walk you through the source.", "heard")
                return
            self.save_request(request, prompt, why_not, words, auto)
            return
        if not self.may_spend(cfg, which, seen):
            selfedit.save_feedback(request, prompt)
            self.say("Okay, I left it. It's saved: say, work on my feedback, any time.")
            return
        if selfedit.held():
            if not self.confirm(f"An earlier change is still waiting: {selfedit.held().get('request', '')[:80]}. Drop it and start this one"):
                self.say("Okay. Say: check the change, to finish the earlier one.")
                return
        print(f"   self-improvement: {request}   (with {aisetups.name(which, seen)})")
        if which == "hand":
            self.hand_over(request, prompt)
            return
        shown = f"Working on it: {request}" if auto else f"Working on myself: {request}"
        zoomer.bubble(shown, "working", ttl=120)
        beat, doing = [time.monotonic()], [""]
        def tick():
            if time.monotonic() - beat[0] > 20:
                beat[0] = time.monotonic(); zoomer.bubble(shown + (f"  ({doing[0]})" if doing[0] else ""), "working", ttl=120)
            return self.stopped()
        def progress(text): doing[0] = text
        try:
            ok, said = selfedit.run_agent(request, cfg, tick, prompt, **({"which": which, "seen": seen.get(which), "progress": progress} if which in aisetups.SETUPS else {}))
            changed, deleted = selfedit.changes()
            if not ok or not (changed or deleted):
                selfedit.remember("nothing changed", request, said)
                if selfedit.trouble["why"]:
                    selfedit.save_feedback(request, prompt)
                    said += " Your request is saved. Say, work on my feedback, to try again, or pick another: say, change your coding tool."
                self.say(said if selfedit.trouble["why"] else said[:160] if said else "I couldn't make that change.", "sad" if not ok else "heard")
                return
            self.finish_change(request, said, changed, deleted)
        finally:
            if not selfedit.held():
                selfedit.close_workshop()

    def save_request(self, request, prompt, why_not, words, auto):
        """The change cannot be made now: keep the request as a prompt, and say what is missing."""
        path = selfedit.save_feedback(request, prompt)
        selfedit.log(f"SAVED {request!r}: {path}")
        selfedit.remember("saved for later", request, "no source here" if why_not else "no AI to do it")
        print(f"   saved as a prompt: {path}")
        if auto and not words:
            self.say("Saved your feedback.", "happy")
            return
        if words:                                                # there is a setup, and it can't be used now: say what is wrong with it
            self.say(words + " Your request is saved. Say, work on my feedback, to try again.", "heard")
            return
        try:
            hands._clip_set(hands.CF_TEXT, prompt)                      # ready to paste into a coding agent or an issue
        except Exception:
            pass
        lack = "this is the installed app, which has no source code to edit" if why_not else "I found no AI to do it with"
        if self.confirm(f"I wrote that down as a prompt and copied it, but I can't change myself yet: {lack}. Want me to walk you through setting that up"):
            self.source_walk(told=True)
        else:
            self.say("Okay. It's saved, and it's on your clipboard if you want to paste it into a GitHub issue. Say: get the source, any time.")

    # ---- which AI does it
    def pick_setup(self, cfg, once=None):
        """Which setup makes the change: the one named in this request, else the one the person picked, else what is found here.
        One coding tool that is ready is simply used. When there is a real choice they are asked, once, and it is remembered.
        Returns (id or None, what aisetups saw, what to say when a setup is there but can't be used)."""
        first = selfedit.agent(cfg)
        if once is None and first is not None and first not in aisetups.SETUPS:
            return first or None, {}, ""                         # a check standing in for the agent (True), or for none (False)
        pick = once or (cfg.get("improve_with") if cfg.get("improve_with") in aisetups.SETUPS else None) or ("custom" if cfg.get("self_edit_cmd") else None)
        if pick == "t3":
            return self._t3(cfg)
        if pick:
            zoomer.bubble(f"Checking {aisetups.name(pick)}", "working", ttl=30)
            seen = {pick: aisetups.look(pick, cfg)}; got = seen[pick]
            return (pick, seen, "") if got["state"] in ("ready", "unsure") else (None, seen, self._lacking(pick, got))
        zoomer.bubble("Looking at which AI you have", "working", ttl=30)
        seen = aisetups.look_all(cfg); opts = aisetups.choices(cfg, seen)
        out = [w for w in aisetups.TOOLS if seen[w]["state"] == "signed out"]
        if not opts:
            if seen["t3"]["state"] == "ready" and not out:
                return None, seen, "T3 Code runs Claude Code, Codex or OpenCode for you, and I can't find any of those here."
            return None, seen, self._lacking(out[0], seen[out[0]]) if out else seen["api"]["note"] + "." if seen["api"].get("note") else ""
        if len(opts) == 1:
            return opts[0], seen, ""
        got = self.ask_setup(opts, seen)
        if got == "t3":
            return self._t3(cfg)
        if got in opts or got == "hand":
            ff.save_settings({"improve_with": got})
            return got, seen, ""
        if got:
            return None, seen, self._lacking(got, seen.get(got) or aisetups.look(got, cfg))
        return None, seen, "I need to know which one to use. Say, for example: improve yourself with " + aisetups.name(opts[0], seen) + "."

    def _t3(self, cfg):
        """T3 Code has no agent of its own: it starts Claude Code, Codex or OpenCode, with their sign-ins. Go to the same one directly."""
        zoomer.bubble("Checking what T3 Code uses", "working", ttl=30)
        seen = aisetups.look_all(cfg, aisetups.T3_RUNS)
        opts = [w for w in aisetups.T3_RUNS if seen[w]["state"] == "ready"] or [w for w in aisetups.T3_RUNS if seen[w]["state"] == "unsure"]
        if not opts:
            return None, seen, "T3 Code runs Claude Code, Codex or OpenCode for you, and none of them is signed in here."
        got = opts[0] if len(opts) == 1 else self.ask_setup(opts, seen, "T3 Code runs")
        if got not in opts:
            return None, seen, "I need to know which one to use. Say, for example: improve yourself with " + aisetups.name(opts[0], seen) + "."
        ff.save_settings({"improve_with": got})
        self.say(f"T3 Code runs {aisetups.name(got)} for you, so I'll go straight to that. Same sign-in.", "heard")
        return got, seen, ""

    def _lacking(self, which, got):
        name = aisetups.name(which); how = aisetups.SETUPS[which]["signin"]
        if got["state"] == "signed out":
            return f"{name[:1].upper() + name[1:]} isn't signed in." + (f" To fix it, {how}." if how else "") if which != "api" else f"I can't use your AI key: {got['note']}."
        if got.get("note") and which == "api":
            return got["note"] + "."
        return {"api": "I don't have an AI key. You can paste one in my settings, under AI and API keys.", "local": "I can't find a model running on this computer. Start Ollama or LM Studio first.",
                "custom": "There is no command of your own in my settings."}.get(which, f"I can't find {name} on this computer.")

    def ask_setup(self, opts, seen, lead="I can improve myself with"):
        """Ask which one, by voice or by typing. Returns an id, or None when no clear answer came."""
        names = [aisetups.name(w, seen) for w in opts]
        q = f"{lead} {', '.join(names[:-1])} or {names[-1]}. Which should I use" if len(names) > 1 else f"{lead} {names[0]}. Use that"
        for go in (0, 1):
            if self.listener:
                got = self.ask(q + "?" if not go else "Which one? " + ", ".join(names) + ".", wait=20.0)
                got = ff.voice_words(got)
            else:
                try:
                    got = input(f"   {q}? ")
                except EOFError:
                    return None
            if self.stopped() or re.match(r"^(?:stop|cancel|never ?mind|not now|none|no)\b", got.strip(), re.I):
                return None
            hit = aisetups.named(got)
            if hit: return hit
            m = re.match(r"^\W*(?:the )?(?:number )?(first|second|third|fourth|one|two|three|four|[1-4])(?: one)?\W*$", got, re.I)
            if m:
                n = {"first": 0, "one": 0, "1": 0, "second": 1, "two": 1, "2": 1, "third": 2, "three": 2, "3": 2}.get(m.group(1).lower(), 3)
                if n < len(opts): return opts[n]
            if len(opts) == 1 and re.match(r"^\W*(?:yes|yeah|yep|sure|ok(?:ay)?)\b", got, re.I): return opts[0]
        return None

    def may_spend(self, cfg, which, seen):
        """Before the person's key is spent: ask, unless they let AI work without asking about cost. Then only say it in passing."""
        got = seen.get(which) or {}
        if which not in aisetups.SETUPS or got.get("pays") != "key":
            return True
        import selfagent
        if which == "api":
            _, dollars, tokens = selfagent.limits(cfg, which)
            words = f"This uses {aisetups.name(which, seen)}, and " + (f"I stop at about {selfagent.money(dollars)}" if selfagent.price_of(got.get("note") if cfg.get("brain_url") else cfg.get("model") or "claude")
                                                                      else f"I stop at about {tokens / 1e6:.1f} million tokens. I don't know what they cost there")
        else:
            words = f"{aisetups.name(which)} is signed in with a key, so this costs money on that account"
        if cfg.get("ai_spend", "free") == "ask":
            ok = self.confirm(words)
            self.approval = None                                 # a yes to the cost is not a yes to keep what comes of it
            return ok
        print(f"   (spending freely: {words})"); zoomer.tag(words, ttl=10)
        return True

    def improve_setup(self, plain):
        """What the person says about the setups themselves: use this one, which one do you use, change it; and a change that waits.
        True when it was one of those."""
        got = aisetups.wanted(plain)
        if not got:
            return self.waiting_change(plain)
        what, which, rest = got; cfg = ff.load_settings()
        print(f"\n> {plain}   (improve with: {which or what})")
        if self.args.dry_run and not getattr(self, "practice_selfedit", False):
            self.say(f"I'd use {aisetups.name(which)} for that." if which else "I'd tell you which AI I use for that.", "heard")
            return True
        if rest:
            self.improve(rest, once=which)
            return True
        if selfedit.available():
            self.say("I can only improve myself when I'm running from the source code. Say: get the source, and I'll walk you through it.", "heard")
            return True
        if what == "use":
            if which == "t3":
                w, seen, words = self._t3(cfg)
                if not w: self.say(words, "heard")
                return True
            zoomer.bubble(f"Checking {aisetups.name(which)}", "working", ttl=30)
            look = aisetups.look(which, cfg)
            if look["state"] in ("missing", "signed out"):
                self.say(self._lacking(which, look), "sad")
                return True
            ff.save_settings({"improve_with": which})
            self.say({"hand": "Okay. I'll get the request and a copy of my source ready, and you run your tool on it.",
                      "api": f"Okay, I'll improve myself with {aisetups.name(which, {which: look})}. That costs money on it each time."}.get(which)
                     or f"Okay, I'll improve myself with {aisetups.name(which, {which: look})}.", "happy")
            return True
        zoomer.bubble("Looking at which AI you have", "working", ttl=30)
        seen = aisetups.look_all(cfg)
        ready = [w for w in aisetups.TOOLS + ("local", "api") if seen[w]["state"] == "ready" or (seen[w]["state"] == "unsure" and w in aisetups.TOOLS)]
        if what == "change":
            if not ready:
                self.say("I can't find any AI to use yet. Claude Code, Codex, a model in Ollama, or an AI key in my settings would do.", "heard")
                return True
            pick = self.ask_setup(ready, seen)
            if pick in ready or pick == "hand":
                ff.save_settings({"improve_with": pick}); self.say(f"Okay, I'll improve myself with {aisetups.name(pick, seen)}.", "happy")
            elif pick == "t3":
                w, _, words = self._t3(cfg)
                if not w: self.say(words, "heard")
            else:
                self.say(self._lacking(pick, seen.get(pick) or {"state": "missing"}) if pick else "Okay, I left it as it was.", "heard")
            return True
        self.say(self.setup_words(cfg, seen, ready), "heard")
        return True

    def setup_words(self, cfg, seen, ready):
        """Which AI makes changes to Bubbl here, said out loud."""
        mine = cfg.get("improve_with") if cfg.get("improve_with") in aisetups.SETUPS else "custom" if cfg.get("self_edit_cmd") else None
        opts = [mine] if mine else aisetups.choices(cfg, seen)
        others = [aisetups.name(w, seen) for w in ready if w not in opts]
        if not opts:
            return "Nothing yet. I can improve myself with Claude Code, Codex, OpenCode, a model on this computer, or an AI key in my settings."
        if len(opts) > 1:
            return f"You haven't picked yet. I can see {', '.join(aisetups.name(w, seen) for w in opts)}. I'll ask when it matters."
        bad = seen.get(mine) if mine else None
        out = f"I improve myself with {aisetups.name(opts[0], seen)}" + (", which you picked." if mine else ", which I found here.")
        if bad and bad["state"] in ("missing", "signed out"):
            out += " Right now I can't use it: " + self._lacking(mine, bad)
        return out + (f" I can also use {' or '.join(others[:2])}." if others else "")

    # ---- the end of a change: checks, a yes, and putting it in place
    def finish_change(self, request, said, changed, deleted, yes=False):
        """Check what was made, say what changed, and keep it only on a yes. yes: they have just said "keep the change"."""
        zoomer.bubble("Checking my work...", "working", ttl=240)
        problem = selfedit.check(changed, deleted, tick=self.stopped)
        files = ff.files_of(changed + deleted)
        if problem:
            selfedit.log(f"REJECTED {request!r}: {problem} files={changed + deleted}")
            selfedit.remember("put back, failed my checks", request, f"{problem} Files: {files}")
            selfedit.close_workshop()
            self.say(problem, "sad")
            return
        said = self.spoken(said); short = ", ".join(os.path.basename(f) for f in (changed + deleted)[:3]) + (f" and {len(changed + deleted) - 3} more" if len(changed + deleted) > 3 else "")
        print(f"   changed: {changed + deleted}\n   agent: {said[:300]}")
        # Only a yes to this question keeps it: not the yes to something else a moment ago, and not a "send" in the request.
        self.approval = None; self.said_send = False
        if not yes and not self.confirm(f"{said[:110] or 'Done'} ({short}). Keep it"):
            if getattr(self, "timed_out", False):
                selfedit.hold(state="asked", request=request, said=said)
                self.say("I'll hold on to that change. Say keep the change, or drop the change, when you're back.")
                return
            selfedit.remember("put back, the person said no", request, f"{said} Files: {files}")
            selfedit.close_workshop()
            self.say("Okay, I put it back.")
            return
        backup, why = selfedit.apply(changed, deleted)
        if not backup:
            selfedit.log(f"NOT KEPT {request!r}: {why}"); selfedit.close_workshop()
            self.say(why, "sad")
            return
        selfedit.log(f"KEPT {request!r}: {said[:200]} files={changed + deleted} backup={backup}")
        selfedit.remember("kept", request, f"{said} Files: {files}")
        if request == selfedit.pending():
            selfedit.clear_pending()
        selfedit.close_workshop()
        self.say("Kept. Restarting so it takes effect.", "happy")
        self.restart = True

    @staticmethod
    def spoken(said):
        """An agent's closing words as one line to say out loud: no Markdown, the first sentence or two."""
        text = re.sub(r"```.*?```", " ", str(said or ""), flags=re.S)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text); text = re.sub(r"[*_`#>|]+", "", text)
        rows = [" ".join(l.split()).lstrip("- ") for l in text.splitlines() if l.strip()]
        text = rows[0] if rows else ""
        if len(text) > 160:
            text = text[:160].rsplit(" ", 1)[0].rstrip(",;:") + "..."
        return text.rstrip(".")

    def hand_over(self, request, prompt):
        """For a tool only the person can run (an app with no command, or one Bubbl does not know): get the folder and the words ready."""
        try:
            folder, words = selfedit.hand_over(request, prompt)
        except OSError as e:
            self.say(f"I couldn't make a copy of my source to work in: {e.strerror or type(e).__name__}.", "sad")
            return
        print(f"   ready in {folder}")
        try:
            hands._clip_set(hands.CF_TEXT, words)
            copied = True
        except Exception:
            copied = False
        try:
            if hasattr(os, "startfile"): os.startfile(folder)
            elif sys.platform == "darwin": subprocess.Popen(["open", folder])
        except Exception:
            pass
        self.say("I made a copy of my source for your tool. " + ("Open your tool on that folder and paste what I copied. " if copied else f"Open your tool on that folder and tell it to do {selfedit.REQUEST}. ")
                 + "When it's done, say: check the change.", "happy")

    def waiting_change(self, plain):
        """ "Check the change", "keep the change", "drop the change", when there is one waiting. False when it was not that."""
        what = next((w for w, rx in (("check", aisetups.CHECK), ("keep", aisetups.KEEP), ("drop", aisetups.DROP)) if rx.match(plain.strip(" .!?"))), None)
        if not what or self.args.dry_run or selfedit.available():
            return False
        job = selfedit.held()
        if not job:
            return False
        print(f"\n> {plain}   (the change that waits: {what})")
        if what == "drop":
            selfedit.remember("put back, the person said no", job.get("request", ""), job.get("said", "")); selfedit.close_workshop()
            self.say("Okay, I dropped it.")
            return True
        changed, deleted = selfedit.changes()
        if not (changed or deleted):
            self.say("Nothing has changed in that folder yet. Say check the change when your tool is done, or drop the change.", "heard")
            return True
        # "Keep the change" is a yes only to one that was already read out to them.
        self.finish_change(job.get("request", ""), job.get("said") or f"Your tool changed {len(changed + deleted)} file{'s' if len(changed + deleted) != 1 else ''}",
                           changed, deleted, yes=what == "keep" and job.get("state") == "asked")
        return True

    def source_walk(self, told=False):
        """Walk the person through what this PC still needs before Bubbl can change itself: the source,
        Python, a coding agent. One step at a time, each page opened for them, waiting for "next"."""
        steps = selfedit.source_steps(ff.load_settings())
        if not steps:
            self.say("You're all set: this is the source version and an AI is connected. Just say: improve yourself so that, and what you want.", "happy")
            return
        if self.args.dry_run or not self.listener:               # nobody to say "next" to: all of it at once
            for _, page in steps:
                if page and not self.args.dry_run:
                    self.open_page(page)
            self.say(" ".join(text for text, _ in steps), "heard")
            return
        if not told:
            self.say(f"There {'is one step' if len(steps) == 1 else f'are {len(steps)} steps'}. Say next when each one is done, or stop to leave it for later.", "working")
            time.sleep(4.0)
        for n, (text, page) in enumerate(steps):
            if page:
                self.open_page(page); time.sleep(1.2)
            last = n == len(steps) - 1
            give_up = time.monotonic() + 900                     # downloads and installers take a while
            answer = self.ask(text, wait=120.0)
            while True:
                word = ff.normalize(ff.voice_words(answer)).lower()            # everything the room says arrives here: only a plain answer counts
                if self.stopped() or re.match(r"^(?:stop|cancel|later|not now|never ?mind|quit)$", word):
                    self.say("Okay. Say: get the source, whenever you want to carry on." + (" Your feedback is saved." if selfedit.pending() else ""))
                    return
                if re.match(r"^(?:okay |ok |yes |and )?(?:next|next step|done|i'?m done|that'?s done|it'?s done|ready|finished|continue|go on|got it)$", word):
                    break
                if re.match(r"^(?:again|repeat|repeat that|say (?:that|it) again|what was that)$", word):
                    answer = self.ask(text, wait=120.0)
                    continue
                if time.monotonic() > give_up:
                    self.say("I'll leave it there. Say: get the source, to pick it up again.")
                    return
                answer = self.ask(None, wait=120.0)              # keep waiting, quietly
            if last:
                waiting = selfedit.pending()
                self.say("That's everything." + (" When the source version starts, say: work on my feedback." if waiting else
                                                  " When the source version starts, say: improve yourself so that, and what you want."), "happy")

    def undo_improvement(self):
        if selfedit.available() or not selfedit.latest_backup():
            self.say("There's nothing of mine to undo.", "heard")
            return
        n, why = selfedit.undo()
        if why:
            selfedit.log(f"UNDO refused: {why}"); self.say(why, "sad")
            return
        selfedit.log(f"UNDO restored {n} file(s)")
        selfedit.remember("undone", "undo your last change", f"{n} file(s) put back")
        self.say("Put back. Restarting." if n else "Nothing had changed since then.", "happy" if n else "heard")
        self.restart = bool(n)
