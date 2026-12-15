"""FreeFall: talk to your PC, watch it work.

Say "Hey FreeFall, click Save". FreeFall reads the active window's controls, picks the target,
has OK Zoomer glide a lens onto it with an outline and a caption, then clicks.

    python freefall.py                 always listening, wake phrase "Hey FreeFall" / "OK FreeFall"
    python freefall.py --ptt           hold Right Ctrl to talk (no wake phrase)
    python freefall.py --text          type commands instead of speaking
    python freefall.py --once "click save" --window "Notepad"
"""
import argparse
import json
import math
import os
import random
import re
import sys
import time

import brain
import hands
import screen
import zoomer

# Written by the bubble menu (double-click the bubble). Shared with OK Zoomer.
SETTINGS_FILE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "FreeFall", "settings.json")
OUR_SETTINGS = re.compile(r"^(?:open |show |go to )?(?:the )?(?:free ?fall|bubble) (?:settings|menu)$|^settings$", re.I)
OUR_FAQ = re.compile(r"^(?:open |show )?(?:the )?(?:free ?fall )?(?:faq|faqs|f a q|help)$|^what can (?:you|i) (?:do|say)$", re.I)
OUR_CLOSE = re.compile(r"^close (?:the |that )?(?:menu|bubble|settings|faq|help)$", re.I)

# Said when you grab the mouse mid-task and FreeFall backs off.
YIELD_LINES = ["Do your thang.", "All yours, captain.", "You drive, I'll float.", "Hands off. Got it.", "Your mouse, your rules.",
               "Take the wheel.", "Backing off the bubble way.", "I'll just float over here.", "Tag, you're it.", "Carry on, I'm only a bubble."]


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


DWELL = 0.85  # seconds the lens sits on a target before the click, so you can say "stop" or move the mouse


class Steerer:
    def __init__(self, args, listener=None, mouth=None):
        self.args, self.listener, self.mouth = args, listener, mouth
        self.acted = False
        self.yielded = False

    # ---- talking back
    def say(self, text, mood="heard"):
        print(f"   {text}")
        zoomer.bubble(text, mood, ttl=6)
        if self.mouth and not self.args.quiet and load_settings().get("speak", True):
            self.mouth.say(text)

    def stopped(self):
        return bool(self.listener and self.listener.stop.is_set())

    def user_busy(self):
        """True when the person is moving the mouse or holding a button right now."""
        import ctypes
        if ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000 or ctypes.windll.user32.GetAsyncKeyState(0x02) & 0x8000:
            return True
        x0, y0 = hands.cursor()
        time.sleep(0.05)
        x1, y1 = hands.cursor()
        return math.hypot(x1 - x0, y1 - y0) > 6

    def give_way(self):
        """The person took the mouse: let go, float home, say something friendly."""
        zoomer.release()
        self.yielded = True
        self.say(random.choice(YIELD_LINES), "yield")
        return "cancelled: the person took the mouse"

    def confirm(self, what):
        if self.args.yes:
            return True
        zoomer.bubble(f"{what}?  Say yes to confirm", "working", ttl=30)
        if self.listener:
            self.say(f"{what}. Say yes to confirm.")
            from voice import YES
            answer = self.listener.next(timeout=8) or ""
            print(f"   heard: {answer!r}")
            return bool(YES.match(answer))
        try:
            return input(f"   {what}. Confirm? [y/N] ").strip().lower().startswith("y")
        except EOFError:
            return False  # nobody there to ask: the safe answer is no

    # ---- the window we act on
    def window(self):
        if self.args.window:
            return screen.find_window(self.args.window)
        return screen.foreground_window(behind=self.listener is None)

    # ---- one action
    def execute(self, action, elements):
        do = action["do"]
        if self.stopped():
            return "cancelled by voice"
        if do == "say":
            self.say(str(action.get("text", ""))[:200])
            return "ok"
        if do == "click":
            el = next((e for e in elements if e["id"] == action["id"]), None)
            if el is None:
                return "failed: no control with that id"
            l, t, r, b = el["rect"]
            cx, cy = (l + r) // 2, (t + b) // 2
            name = el["name"] or el["role"]
            if self.user_busy():
                return self.give_way()
            print(f"   -> click {el['role']} \"{name}\"")
            zoomer.focus(rect=el["rect"], label=f"Clicking {name}", hold=DWELL + 12)
            hands.glide_to(cx, cy)
            end = time.monotonic() + DWELL
            while time.monotonic() < end:
                time.sleep(0.03)
                if self.stopped():
                    zoomer.release()
                    return "cancelled by voice"
                mx, my = hands.cursor()
                if math.hypot(mx - cx, my - cy) > 14:
                    return self.give_way()
            if (action.get("risky") or brain.RISKY.search(name)) and not self.confirm(f"About to click {name}"):
                zoomer.release()
                return "cancelled: not confirmed"
            if not self.args.dry_run:
                hands.click()
            self.acted = True
            zoomer.focus(rect=el["rect"], label=f"Clicked {name}", hold=0.6, color="#C4B5FD", ripple=True)
            time.sleep(0.45)
            return "clicked"
        hwnd = self.window()
        if hwnd and self.listener is None:
            screen.activate(hwnd)  # typed mode: keys must go to the target, not our terminal
            time.sleep(0.15)
        mx, my = hands.cursor()
        if do == "type":
            text = str(action["text"])
            print(f"   -> type {text!r}")
            zoomer.focus(x=mx, y=my, label=f"Typing: {text}", hold=1.2 + len(text) * 0.01)
            if not self.args.dry_run:
                hands.type_text(text)
            self.acted = True
            return "typed"
        if do == "key":
            combo = str(action["combo"])
            print(f"   -> press {combo}")
            if action.get("risky") and not self.confirm(f"About to press {combo}"):
                return "cancelled: not confirmed"
            zoomer.focus(x=mx, y=my, label=f"Pressing {combo}", hold=0.9)
            if not self.args.dry_run and not hands.press(combo):
                return "failed: unknown key"
            self.acted = True
            return "pressed"
        if do == "scroll":
            print(f"   -> scroll {action['notches']}")
            if not self.args.dry_run:
                hands.scroll(action["notches"])
            self.acted = True
            return "scrolled"
        return "unknown action"

    # ---- one command
    def handle(self, command):
        t0 = time.perf_counter()
        plain = command.strip().rstrip(".!?").strip()
        self.yielded = False
        for pattern, act in ((OUR_SETTINGS, lambda: zoomer.panel("settings")), (OUR_FAQ, lambda: zoomer.panel("faq")), (OUR_CLOSE, zoomer.panel_close)):
            if pattern.match(plain):
                print(f"\n> {command}")
                act()
                return
        if not self.args.model_given:
            self.args.model = load_settings().get("model", brain.DEFAULT_MODEL)   # picked up per command
        hwnd = self.window()
        if not hwnd:
            self.say("I can't find that window.")
            return
        print(f"\n> {command}    [{screen.window_title(hwnd)[:60]}]")
        zoomer.bubble(command, "heard", ttl=30)
        elements = screen.read(hwnd)
        t_read = time.perf_counter() - t0
        self.acted = False
        actions = brain.quick(command, elements)
        if actions is not None:
            print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms, matched locally)")
            for a in actions:
                result = self.execute(a, elements)
                if result.startswith(("cancelled", "failed")):
                    if not self.yielded:
                        self.say("Stopped." if result.startswith("cancelled") else "That didn't work.", "heard" if result.startswith("cancelled") else "sad")
                    break
            else:
                zoomer.bubble("", "happy", ttl=15)   # a little green hop: done
            return
        if re.match(r"^(?:open |show )?(?:the )?settings$", plain, re.I):
            zoomer.panel("settings")   # nothing called Settings on screen, so they mean ours
            return
        if self.args.no_llm:
            self.say("I couldn't match that to anything on screen.", "sad")
            return
        other = self.args.brain_url or load_settings().get("brain_url")
        if other:
            # Any OpenAI-compatible model plugged in as the brain (see README, "Plug in another AI").
            cfg = load_settings()
            model = self.args.brain_model or cfg.get("brain_model", "")
            key = os.environ.get(self.args.brain_key_env or cfg.get("brain_key_env", "OPENAI_API_KEY"), "")
            print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms, asking {model or 'the plugged-in model'})")
            zoomer.bubble(f"Thinking: {command}", "working", ttl=120)
            self.run_plan(brain.plan_openai(command, elements, other, model, key), elements)
            return
        print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms, asking {self.args.model})")
        zoomer.bubble(f"Thinking: {command}", "working", ttl=120)
        try:
            said = brain.run_api(command, lambda: screen.read(self.window() or hwnd), self.execute, model=self.args.model)
            if not self.yielded:
                self.say(said, "happy" if self.acted else "heard")
            return
        except Exception as e:  # no credentials, bad key, network: fall back unless we are mid-task
            print(f"   (Claude API unavailable: {type(e).__name__}: {str(e)[:120]})")
            if self.acted:
                self.say("I lost the connection partway through.")
                return
        self.run_plan(brain.plan_cli(command, elements, model=self.args.model), elements)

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


def main():
    ap = argparse.ArgumentParser(description="FreeFall voice steerer for Windows (uses OK Zoomer as its display).")
    ap.add_argument("--text", action="store_true", help="type commands instead of speaking")
    ap.add_argument("--once", metavar="CMD", help="run one command and exit")
    ap.add_argument("--ptt", action="store_true", help="push to talk: hold Right Ctrl, no wake phrase")
    ap.add_argument("--window", metavar="TITLE", help="always act on the window whose title contains this")
    ap.add_argument("--model", default=None,
                    help="Claude model for commands the local matcher can't handle "
                         "(claude-opus-5-5, claude-fable-5-2, or claude-haiku-5-5 for speed)")
    ap.add_argument("--brain-url", help="plug in another AI: base URL of any OpenAI-compatible server, "
                                        "e.g. http://localhost:11434/v1 for Ollama")
    ap.add_argument("--brain-model", help="model name to ask for on that server")
    ap.add_argument("--brain-key-env", help="name of the environment variable holding its API key (default OPENAI_API_KEY)")
    ap.add_argument("--whisper", default="base.en", help="local speech model size (tiny.en, base.en, small.en)")
    ap.add_argument("--no-llm", action="store_true", help="local matching only, never call Claude")
    ap.add_argument("--dry-run", action="store_true", help="zoom and outline but don't click or type")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation on risky clicks (testing only)")
    ap.add_argument("--quiet", action="store_true", help="don't speak replies")
    args = ap.parse_args()
    saved = load_settings()   # choices made in OK Zoomer > Settings > FreeFall; flags on the command line win
    args.model_given = args.model is not None
    args.model = args.model or saved.get("model", brain.DEFAULT_MODEL)
    args.ptt = args.ptt or saved.get("mode") == "ptt"

    if not zoomer.ensure_running():
        print("OK Zoomer isn't answering on its AI Follow port. Close the old OK Zoomer Live.exe (tray icon > Exit)\n"
              "so this version can start, and check Settings > Controls > AI Follow is ticked.")
    if args.once:
        Steerer(args).handle(args.once)
        time.sleep(1.4)   # let the pointer bubble drift home before the bubble goes
        zoomer.bubble_hide()
        return
    zoomer.splash("FreeFall")
    if args.text:
        s = Steerer(args)
        print("FreeFall (typed mode). Commands act on the window behind this one. Blank line quits.")
        while True:
            zoomer.bubble("", "idle", ttl=600)
            cmd = input("\nfreefall> ").strip()
            if not cmd:
                zoomer.bubble_hide()
                return
            s.handle(cmd)

    import ctypes
    import winsound
    import voice
    ctypes.windll.kernel32.CreateMutexW(None, False, "FreeFall.Steerer.Running")
    if ctypes.windll.kernel32.GetLastError() == 183:   # already running: one listener is plenty
        zoomer.bubble("Already here.", "heard", ttl=4)
        return
    print(f"Loading the speech model ({args.whisper})...")
    listener = voice.Listener(voice.Whisper(args.whisper), ptt_vk=0xA3 if args.ptt else None)
    listener.start()
    s = Steerer(args, listener, voice.Mouth(listener))
    print('Listening. Hold Right Ctrl and speak.' if args.ptt else 'Listening. Say "Hey FreeFall, click Save".')
    print('Say "stop" while it is working to cancel, or just move the mouse. Ctrl+C quits.')
    missed = 0
    while True:
        missed = 0 if zoomer.bubble("", "listening", ttl=15) else missed + 1   # idle: just the small clear bubble
        if missed >= 2:
            return   # OK Zoomer was closed (tray icon > Exit), so FreeFall goes too
        heard = listener.next(timeout=8)   # the timeout doubles as the bubble's heartbeat
        if heard is None:
            continue
        cmd, woke = (heard, True) if args.ptt else voice.strip_wake(heard)
        if not woke:
            continue
        if not cmd:
            winsound.Beep(880, 70)
            zoomer.bubble("Listening...", "heard", ttl=8)
            cmd = listener.next(timeout=6) or ""
        cmd = cmd.strip()
        if not cmd or voice.STOP.match(cmd):
            zoomer.release()
            continue
        if cmd.lower().rstrip(".!") in ("quit freefall", "exit freefall", "goodbye"):
            s.say("Bye.")
            zoomer.bubble_hide()
            return
        listener.stop.clear()
        listener.busy.set()
        try:
            s.handle(cmd)
        finally:
            listener.busy.clear()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        zoomer.release()
        zoomer.bubble_hide()
        sys.exit(0)
