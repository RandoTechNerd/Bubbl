"""Tap Ctrl twice to pause or unpause Bubbl, three times to mute or unmute (2026-12-20).

The hook only watches: it never swallows a key, never blocks one and never sends one, so no other app is interrupted.
A tap is a Ctrl press and release on its own: held under 0.25 s, with no other key and no mouse button in between.
Taps must follow each other within 0.4 s, and the count is read 0.4 s after the last one, so Ctrl+C, Ctrl+V,
Ctrl+click and a held Ctrl never count. The hook runs on its own thread with its own message loop and does almost
nothing per key, so typing elsewhere is not slowed down."""
import os
import json
import threading
import time

TAP_MAX = 0.25        # longest a tap is held
GAP_MAX = 0.40        # longest wait between one tap's release and the next press, and before the count is read

VK_LCONTROL, VK_RCONTROL, VK_CONTROL = 0xA2, 0xA3, 0x11

# The key that is tapped: twice to pause, three times to mute. "vk:0x7B" is any other key, pressed in Settings (2026-12-20).
TAP_KEYS = {"both": ((0xA2, 0xA3), "Either Ctrl"), "right": ((0xA3,), "Right Ctrl only"), "left": ((0xA2,), "Left Ctrl only"),
            "rshift": ((0xA1,), "Right Shift"), "ralt": ((0xA5,), "Right Alt"), "scroll": ((0x91,), "Scroll Lock"),
            "pause": ((0x13,), "Pause/Break")}
TAP_CHOICES = [(TAP_KEYS[k][1], k) for k in TAP_KEYS] + [("Off", "off")]
CHOICES = TAP_CHOICES                     # the old name
# The key held to talk, in push to talk. The same list is in freefall.py (PTT_KEYS).
PTT_KEYS = {"either": ((0xA2, 0xA3), "Ctrl"), "lctrl": ((0xA2,), "Left Ctrl"), "rctrl": ((0xA3,), "Right Ctrl"), "rshift": ((0xA1,), "Right Shift"),
            "ralt": ((0xA5,), "Right Alt"), "scroll": ((0x91,), "Scroll Lock"), "xbutton1": ((0x05,), "the mouse back button"),
            "xbutton2": ((0x06,), "the mouse forward button")}
# Keys that can't be the tap key: they type or do something on every press, so tapping them would get in the way.
REFUSED = {0x1B: "Escape closes things", 0x20: "Space types a space", 0x0D: "Enter sends and confirms", 0x09: "Tab moves between fields",
           0x08: "Backspace deletes", 0x5B: "the Windows key opens Start", 0x5C: "the Windows key opens Start"}


def refused(vk):
    """Why this key can't be the tap key, or "" if it can."""
    if vk in REFUSED: return REFUSED[vk]
    if 0x30 <= vk <= 0x39 or 0x60 <= vk <= 0x69: return "number keys type"
    if 0x41 <= vk <= 0x5A: return "letter keys type"
    if vk in (0x01, 0x02, 0x04): return "mouse buttons click"
    return ""


def tap_vks(choice):
    """The virtual keys a choice taps."""
    if isinstance(choice, str) and choice.startswith("vk:"):
        try: vk = int(choice[3:], 16)
        except ValueError: return ()
        return () if refused(vk) else (vk,)
    return TAP_KEYS.get(choice, ((),))[0] if choice != "off" else ()


def tap_label(choice, cfg=None):
    if isinstance(choice, str) and choice.startswith("vk:"):
        return (cfg or {}).get("ctrl_taps_name") or choice[3:]
    return dict((k, v[1]) for k, v in TAP_KEYS.items()).get(choice, "Off")


def ptt_key(cfg):
    """(the keys held to talk, their name), as in freefall.py."""
    k = (cfg or {}).get("ptt_key") or "either"
    if isinstance(k, str) and k.startswith("vk:"):
        try: return (int(k[3:], 16),), (cfg or {}).get("ptt_key_name") or k[3:]
        except ValueError: pass
    return PTT_KEYS.get(k, PTT_KEYS["either"])


def listen_mode(cfg):
    """"wake", "ptt" or "both" (Hey Bubbl, or hold the key and talk), as in freefall.py. "both" unless chosen."""
    m = (cfg or {}).get("mode")
    return m if m in ("wake", "ptt", "both") else "both"


def watched(cfg):
    """(the keys tapped, a note). One key can do both jobs in push to talk: held 0.3 s by itself it talks, tapped quickly it
    pauses or mutes, so nothing is taken away (2026-12-20: "I don't have the right CTRL")."""
    vks = tap_vks(cfg.get("ctrl_taps") or "both")
    if vks and listen_mode(cfg) in ("ptt", "both"):
        pv, pname = ptt_key(cfg)
        if set(pv) & set(vks):
            return vks, f"Hold {pname} to talk. Tap it twice to pause, three times to mute."
    return vks, ""


class Taps:
    """The counting, with no Windows in it, so the tests can feed it made-up key events.
    feed() takes each event; due() returns "pause" or "mute" once the count is settled, else None."""

    def __init__(self, keys=("both",)):
        self.keys = tuple(keys) if not isinstance(keys, str) else (tap_vks(keys) or TAP_KEYS["both"][0])
        self.down_key = None; self.down_at = 0.0; self.spoiled = False
        self.count = 0; self.last_up = 0.0

    def reset(self):
        self.down_key = None; self.spoiled = False; self.count = 0

    def key_down(self, vk, t, injected=False):
        if injected:                       # keys another program typed (Bubbl's own "press control S" included) never count
            if self.down_key is not None: self.spoiled = True
            return
        if vk in self.keys:
            if self.down_key is not None:  # held long enough to repeat, or the other Ctrl too: not a tap
                self.spoiled = True; return
            if self.count and t - self.last_up > GAP_MAX:
                self.count = 0
            self.down_key = vk; self.down_at = t; self.spoiled = False
        else:
            if vk in (VK_LCONTROL, VK_RCONTROL):   # the Ctrl that isn't watched: ignore it, but it spoils a tap in progress
                if self.down_key is not None: self.spoiled = True
                return
            self.reset()                   # any other key: Ctrl+C, or typing right after, cancels the whole thing

    def key_up(self, vk, t, injected=False):
        if self.down_key is None or vk != self.down_key:
            return
        ok = not self.spoiled and not injected and (t - self.down_at) <= TAP_MAX
        self.down_key = None; self.spoiled = False
        if ok:
            self.count += 1; self.last_up = t
        else:
            self.count = 0

    def mouse(self):
        """A mouse button went down while Ctrl was held (Ctrl+click), or between taps."""
        self.reset()

    def holding(self):
        return self.down_key is not None

    def deadline(self):
        return self.last_up + GAP_MAX if (self.count and self.down_key is None) else None

    def due(self, t):
        if not self.count or self.down_key is not None or t - self.last_up <= GAP_MAX:
            return None
        n = self.count; self.count = 0
        return {2: "pause", 3: "mute"}.get(n)


# ---- other apps that use Ctrl twice

def powertoys_find_my_mouse(check_running=True):
    """True when PowerToys is running with Find My Mouse on: it also uses a Ctrl double-tap (Left Ctrl by default)."""
    try:
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "PowerToys")
        with open(os.path.join(base, "settings.json"), encoding="utf-8") as f:
            if not (json.load(f).get("enabled") or {}).get("FindMyMouse", False):
                return False
    except Exception:
        return False
    return _running("PowerToys.exe") if check_running else True


def _running(name):
    return name.lower() in _processes()


JETBRAINS = ("idea64.exe", "idea.exe", "pycharm64.exe", "pycharm.exe", "webstorm64.exe", "clion64.exe", "rider64.exe", "goland64.exe",
             "phpstorm64.exe", "rubymine64.exe", "datagrip64.exe", "dataspell64.exe", "rustrover64.exe", "studio64.exe", "jetbrains-toolbox.exe")


def _processes():
    """The names of the programs running now, lower case ("pycharm64.exe" on Windows)."""
    try:
        import psutil
        return {(p.info.get("name") or "").lower() for p in psutil.process_iter(["name"])}
    except Exception:
        return set()


def conflicts(procs=None, exists=os.path.isdir):
    """Apps on this PC that also do something on Ctrl tapped twice, running or installed: their names.
    Bubbl's hook only watches, so both would react. Shown as a note in Settings; the choice is never changed for you."""
    procs = _processes() if procs is None else procs
    env = os.environ.get; found = []
    if "powertoys.exe" in procs and powertoys_find_my_mouse(check_running=False):
        found.append("PowerToys Find My Mouse")
    pf = [env("ProgramFiles", ""), env("ProgramFiles(x86)", ""), os.path.join(env("LOCALAPPDATA", ""), "Programs")]
    if any(p in procs for p in JETBRAINS) or any(exists(os.path.join(d, "JetBrains")) for d in pf if d) \
            or exists(os.path.join(env("LOCALAPPDATA", ""), "JetBrains", "Toolbox")):
        found.append("JetBrains IDEs (Run Anything)")
    if "listary.exe" in procs or any(exists(os.path.join(d, "Listary")) for d in pf if d):
        found.append("Listary")
    return found


def conflict_note(cfg, found):
    """One line for Settings when the tap key is a Ctrl and another app uses Ctrl twice too."""
    vks = tap_vks(cfg.get("ctrl_taps") or "both")
    if not found or not (set(vks) & {0xA2, 0xA3}):
        return ""
    only_pt = found == ["PowerToys Find My Mouse"]
    better = "Right Ctrl, Right Shift or Scroll Lock" if only_pt else "Right Shift or Scroll Lock"
    return f"{' and '.join(found)} also {'reacts' if len(found) == 1 else 'react'} to Ctrl twice. To keep them apart, pick {better}."


# ---- the hook

class Hook:
    """An observe-only keyboard watch on its own thread (the platform's: a low-level hook on Windows, a listen-only event
    tap on a Mac). on_action("pause" | "mute") is called from that thread. ok is False when the watch could not start."""

    def __init__(self, keys, on_action):
        self.taps = Taps(keys); self.keys = keys; self.on_action = on_action
        self.thread = None; self.ok = False; self._handle = {}

    def start(self):
        self.thread = threading.Thread(target=self._run, name="ctrl-taps", daemon=True); self.thread.start()

    def stop(self):
        stop = self._handle.get("stop")
        if stop:
            stop()

    def _run(self):
        from platforms import P
        taps = self.taps

        def on_key(down, vk, injected):
            (taps.key_down if down else taps.key_up)(vk, time.monotonic(), injected)

        def on_tick():
            if (taps.holding() or taps.count) and any(P.is_key_down(b) for b in (1, 2, 4, 5, 6)):
                taps.mouse()                                    # Ctrl+click, or a click between the taps
            act = taps.due(time.monotonic())
            if act:
                try: self.on_action(act)
                except Exception: pass

        def started(ok):
            self.ok = ok

        P.watch_keys(on_key, on_tick, lambda: taps.holding() or taps.deadline() is not None, started, self._handle)
