"""The PC's own settings that Bubbl can change: read them, and fail loudly if a test run changed any.

    python tests\\system_state.py save FILE       write the settings as they are now
    python tests\\system_state.py check FILE      compare with FILE; exit code 1 (and a loud list) if anything changed
    python tests\\system_state.py show            print them

Covers: screen brightness, speaker volume and mute, microphone mute, the default speaker and microphone, Wi-Fi and
Bluetooth (and any other radio Windows lists), Night light and Do not disturb. Tests must stub the calls that change
these (tests/dryrun_leaks.py proves practice mode cannot); this is the net under that.
"""
import json, os, subprocess, sys
if sys.platform == "win32": import winreg
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)


def _reg(path, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            v = winreg.QueryValueEx(k, name)[0]
            return v.hex() if isinstance(v, bytes) else v
    except OSError:
        return None


def read():
    if sys.platform != "win32":
        return {"covered": f"nothing yet on {sys.platform}: this net reads Windows' own settings only (the Mac port's phase 1)"}
    import comtypes
    comtypes.CoInitialize()
    import sysctl, freefall
    out = {}
    for name, fn in (("brightness", lambda: freefall.brightness()), ("volume", lambda: list(sysctl.volume())), ("mic muted", sysctl.mic_muted),
                     ("default speaker", lambda: next((n for _, n, d in sysctl.devices(0) if d), None)),
                     ("default microphone", lambda: next((n for _, n, d in sysctl.devices(1) if d), None)), ("radios", sysctl.radios)):
        try:
            out[name] = fn()
        except Exception as e:
            out[name] = f"(could not read: {type(e).__name__})"
    # Night light: Windows keeps its on/off in this blob (byte 18 is 0x15 while it is on). Do not disturb: the toast switch.
    nl = _reg(r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current\default$windows.data.bluelightreduction.bluelightreductionstate\windows.data.bluelightreduction.bluelightreductionstate", "Data")
    out["night light"] = ("on" if isinstance(nl, str) and len(nl) > 38 and nl[36:38] == "15" else "off") if nl else "(not set)"
    out["do not disturb"] = {0: "on", 1: "off"}.get(_reg(r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_TOASTS_ENABLED"), "off")
    try:      # the person's own Bubbl (its real settings, whatever APPDATA a test uses): a test must never pause or mute it
        real = json.load(open(os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Bubbl", "settings.json"), encoding="utf-8"))
        out["their Bubbl paused"], out["their Bubbl muted"] = bool(real.get("paused")), bool(real.get("muted"))
        out["their Bubbl listening mode"] = real.get("mode") or "wake"        # push to talk set by no one (2026-12-20)
        out["their Bubbl AI mode"] = bool(real.get("ai", True))
    except (OSError, ValueError):
        pass
    return out


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    now = read()
    if cmd == "save":
        json.dump(now, open(sys.argv[2], "w", encoding="utf-8"), indent=1); print("saved:", json.dumps(now))
    elif cmd == "check":
        was = json.load(open(sys.argv[2], encoding="utf-8"))
        changed = {k: (was.get(k), now.get(k)) for k in set(was) | set(now) if was.get(k) != now.get(k)}
        if changed:
            print("!" * 70)
            print("!!! THE TEST RUN CHANGED THE PC'S OWN SETTINGS:")
            for k, (a, b) in sorted(changed.items()): print(f"!!!   {k}: {a} -> {b}")
            print("!" * 70); sys.exit(1)
        print("system settings unchanged:", json.dumps(now))
    else:
        print(json.dumps(now, indent=1))


if __name__ == "__main__":
    main()
