"""Steerer: "improve yourself". Handing a wish to the coding agent, walking someone to the source, and undoing a change."""
import os
import re
import time
import hands
import screen
import selfedit
import zoomer
import freefall as ff


class ImproveMixin:
    """Steerer: "improve yourself". Handing a wish to the coding agent, walking someone to the source, and undoing a change."""

    def improve(self, request, saved=False, context=None):
        """Change Bubbl's own source at the person's request, check it, and keep it only on a yes.
        The request goes to the coding agent as a prompt with what led up to it. Where the change cannot
        be made (no source here, or no coding agent), the prompt is saved and the way there is offered."""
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
        if why_not or not selfedit.agent(cfg):
            if self.args.dry_run:
                self.say("I can't change myself here, so I would save that and offer to walk you through the source.", "heard")
                return
            path = selfedit.save_feedback(request, prompt)
            selfedit.log(f"SAVED {request!r}: {path}")
            selfedit.remember("saved for later", request, "no source here" if why_not else "no coding agent")
            print(f"   saved as a prompt: {path}")
            if auto:
                self.say("Saved your feedback.", "happy")
                return
            try:
                hands._clip_set(13, prompt)                      # CF_UNICODETEXT: ready to paste into a coding agent or an issue
            except Exception:
                pass
            lack = "this is the installed app, which has no source code to edit" if why_not else "there is no coding agent on this PC"
            if self.confirm(f"I wrote that down as a prompt and copied it, but I can't change myself yet: {lack}. Want me to walk you through setting that up"):
                self.source_walk(told=True)
            else:
                self.say("Okay. It's saved, and it's on your clipboard if you want to paste it into a GitHub issue. Say: get the source, any time.")
            return
        print(f"   self-improvement: {request}")
        backup = selfedit.snapshot()
        zoomer.bubble(f"Working on it: {request}" if auto else f"Working on myself: {request}", "working", ttl=120)
        beat = [time.monotonic()]
        def tick():
            if time.monotonic() - beat[0] > 20:
                beat[0] = time.monotonic(); zoomer.bubble(f"Working on myself: {request}", "working", ttl=120)
            return self.stopped()
        ok, said = selfedit.run_agent(request, cfg, tick, prompt)
        changed, deleted = selfedit.changed_since(backup)
        if not ok or not (changed or deleted):
            selfedit.restore(backup)
            selfedit.remember("nothing changed", request, said)
            self.say(said[:160] if said else "I couldn't make that change.", "sad" if not ok else "heard")
            return
        zoomer.bubble("Checking my work...", "working", ttl=120)
        problem = selfedit.check(changed, deleted)
        if problem:
            selfedit.restore(backup)
            selfedit.log(f"REJECTED {request!r}: {problem} files={changed + deleted}")
            selfedit.remember("put back, failed my checks", request, f"{problem} Files: {ff.files_of(changed + deleted)}")
            self.say(problem, "sad")
            return
        files = ", ".join(os.path.basename(f) for f in (changed + deleted)[:3])
        print(f"   changed: {changed + deleted}\n   agent: {said[:300]}")
        if not self.confirm(f"{said[:110] or 'Done'} ({files}). Keep it"):
            selfedit.restore(backup)
            selfedit.remember("put back, the person said no", request, f"{said} Files: {ff.files_of(changed + deleted)}")
            self.say("Okay, I put it back.")
            return
        selfedit.log(f"KEPT {request!r}: {said[:200]} files={changed + deleted} backup={backup}")
        selfedit.remember("kept", request, f"{said} Files: {ff.files_of(changed + deleted)}")
        if request == selfedit.pending():
            selfedit.clear_pending()
        self.say("Kept. Restarting so it takes effect.", "happy")
        self.restart = True

    def source_walk(self, told=False):
        """Walk the person through what this PC still needs before Bubbl can change itself: the source,
        Python, a coding agent. One step at a time, each page opened for them, waiting for "next"."""
        steps = selfedit.source_steps(ff.load_settings())
        if not steps:
            self.say("You're all set: this is the source version and a coding agent is connected. Just say: improve yourself so that, and what you want.", "happy")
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
        backup = selfedit.latest_backup()
        if selfedit.available() or not backup:
            self.say("There's nothing of mine to undo.", "heard")
            return
        n = selfedit.restore(backup)
        selfedit.log(f"UNDO restored {n} file(s) from {backup}")
        if n:
            selfedit.remember("undone", "undo your last change", f"{n} file(s) put back")
        self.say("Put back. Restarting." if n else "Nothing had changed since then.", "happy" if n else "heard")
        self.restart = bool(n)
