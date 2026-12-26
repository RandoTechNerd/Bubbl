"""macOS: speaker volume and mute, the microphone's level, which speaker or microphone is used, and Wi-Fi.
Volume goes through AppleScript's own `set volume` (it needs no permission); the devices through Core Audio; Wi-Fi through
`networksetup`. Apple gives programs no way to switch Bluetooth itself, so radios() leaves it out and the caller opens
its settings page instead. The same names as platforms/win/sysctl.py.
"""
import ctypes
import ctypes.util
import os
import re
import subprocess

RENDER, CAPTURE = 0, 1
_OFF = os.environ.get("BUBBL_TEST_SYSTEM_OFF") == "1"      # live tests: the Mac's own settings are never changed
_mic_was = [75]                                            # the microphone level to go back to when it is unmuted


def _osa(script):
    r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True, timeout=8)
    if r.returncode:
        raise OSError(r.stderr.strip()[:160])
    return r.stdout.strip()


def _settings():
    got = dict(re.findall(r"([a-z ]+):(\w[\w ]*)", _osa("get volume settings").replace(", ", "\n")))
    return {k.strip(): v.strip() for k, v in got.items()}


def volume():
    """(level 0-100, muted). A screen or an HDMI speaker with no volume of its own raises OSError."""
    s = _settings()
    if not s.get("output volume", "").isdigit():
        raise OSError("this speaker has no volume the Mac can change")
    return int(s["output volume"]), s.get("output muted") == "true"


def set_volume(level):
    """Set the volume, 0 to 100. The level it ended at."""
    level = max(0, min(100, int(level)))
    volume()                                               # says so when this speaker has none
    if _OFF: print(f"   (test: volume {level} not set)"); return level
    _osa(f"set volume output volume {level}")
    return volume()[0]


def mic_muted():
    v = _settings().get("input volume", "")
    if not v.isdigit():
        raise OSError("this microphone has no level the Mac can change")
    return int(v) == 0


def set_mic_mute(on):
    v = int(_settings().get("input volume", "0") or 0)
    if _OFF: print(f"   (test: mic mute {on} not set)"); return bool(on)
    if on and v: _mic_was[0] = v
    _osa(f"set volume input volume {0 if on else _mic_was[0]}")
    return mic_muted()


# ---------------------------------------------------------------- devices (Core Audio)
_ca = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreAudio"))
_cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
_cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
_cf.CFRelease.argtypes = [ctypes.c_void_p]


class _Addr(ctypes.Structure):
    _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("el", ctypes.c_uint32)]


def _four(s):
    return int.from_bytes(s.encode(), "big")


def _addr(sel, scope="glob"):
    return _Addr(_four(sel), _four(scope), 0)


def _get(obj, addr, kind, count=1):
    buf = (kind * count)(); size = ctypes.c_uint32(ctypes.sizeof(buf))
    err = _ca.AudioObjectGetPropertyData(ctypes.c_uint32(obj), ctypes.byref(addr), 0, None, ctypes.byref(size), buf)
    if err:
        raise OSError(f"Core Audio {err}")
    return list(buf)[:size.value // ctypes.sizeof(kind)]


def _size(obj, addr):
    size = ctypes.c_uint32(0)
    return 0 if _ca.AudioObjectGetPropertyDataSize(ctypes.c_uint32(obj), ctypes.byref(addr), 0, None, ctypes.byref(size)) else size.value


def _name(dev):
    ref = _get(dev, _addr("lnam"), ctypes.c_void_p)[0]
    if not ref:
        return ""
    buf = ctypes.create_string_buffer(512)
    ok = _cf.CFStringGetCString(ref, buf, 512, 0x08000100); _cf.CFRelease(ref)
    return buf.value.decode("utf-8", "replace") if ok else ""


def _default(flow):
    return _addr("dOut" if flow == RENDER else "dIn ")


def devices(flow=RENDER):
    """[(id, name, is_default)] of the speakers (or microphones)."""
    every = _addr("dev#"); ids = _get(1, every, ctypes.c_uint32, _size(1, every) // 4); now = _get(1, _default(flow), ctypes.c_uint32)[0]
    return [(d, _name(d), d == now) for d in ids if _size(d, _addr("stm#", "outp" if flow == RENDER else "inpt"))]


def set_default(device_id):
    """Make this speaker (or microphone) the one the Mac uses."""
    if _OFF: print("   (test: default device not changed)"); return True
    v = ctypes.c_uint32(int(device_id)); ok = False
    for flow, scope in ((RENDER, "outp"), (CAPTURE, "inpt")):
        if _size(int(device_id), _addr("stm#", scope)):
            a = _default(flow)
            ok = _ca.AudioObjectSetPropertyData(ctypes.c_uint32(1), ctypes.byref(a), 0, None, 4, ctypes.byref(v)) == 0 or ok
            if flow == RENDER: break                       # a headset is both: asked for as a speaker, its microphone stays as it was
    return ok


def best_device(said, flow=RENDER):
    """The device whose name fits what was said: "headphones", "the Samsung monitor", "speakers"."""
    words = [w for w in re.findall(r"[a-z0-9]+", said.lower()) if w not in ("my", "the", "a", "to", "audio", "sound", "output", "device")]
    alias = {"headphones": ("headphone", "headset", "buds", "airpods", "earbuds"), "headphone": ("headphone", "headset", "buds", "airpods"),
             "earbuds": ("buds", "headphone", "airpods"), "speakers": ("speaker",), "speaker": ("speaker",),
             "monitor": ("monitor", "display", "hdmi", "displayport"), "tv": ("tv", "hdmi")}
    best = None
    for did, name, _ in devices(flow):
        n = name.lower(); score = sum(1 for w in words if w in n or any(a in n for a in alias.get(w, ())))
        if score and (best is None or score > best[0]):
            best = (score, did, name)
    return (best[1], best[2]) if best else (None, None)


# ---------------------------------------------------------------- Wi-Fi
def _wifi_port():
    out = subprocess.run(["/usr/sbin/networksetup", "-listallhardwareports"], capture_output=True, text=True, timeout=8).stdout
    m = re.search(r"Hardware Port: Wi-Fi\s+Device: (\w+)", out)
    return m.group(1) if m else None


def radios():
    """{"WiFi": "On" or "Off"}: Bluetooth is not here (see the note above)."""
    port = _wifi_port()
    if not port:
        return {}
    out = subprocess.run(["/usr/sbin/networksetup", "-getairportpower", port], capture_output=True, text=True, timeout=8).stdout
    return {"WiFi": "On" if out.strip().endswith("On") else "Off"}


def set_radio(kind, on):
    if kind != "WiFi":
        raise OSError(f"macOS lets no program switch {kind}")
    if _OFF: print(f"   (test: {kind} {on} not set)"); return "test"
    r = subprocess.run(["/usr/sbin/networksetup", "-setairportpower", _wifi_port() or "en0", "on" if on else "off"], capture_output=True, text=True, timeout=15)
    return (r.stdout + r.stderr).strip()


# ---------------------------------------------------------------- the screen's brightness
def _display():
    """macOS's own DisplayServices, and the first screen it can dim (a MacBook's, an iMac's, an Apple display). A monitor from
    another maker has only its own buttons: (library, None) then."""
    import ctypes
    import Quartz
    lib = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
    lib.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
    lib.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
    _, ids, n = Quartz.CGGetActiveDisplayList(16, None, None)
    for d in sorted(ids[:n], key=lambda d: not Quartz.CGDisplayIsBuiltin(d)):
        v = ctypes.c_float(-1)
        if lib.DisplayServicesGetBrightness(d, ctypes.byref(v)) == 0 and 0 <= v.value <= 1:
            return lib, d, v.value
    return lib, None, None


def brightness():
    try:
        v = _display()[2]
        return None if v is None else round(v * 100)
    except Exception:
        return None


def set_brightness(level):
    try:
        lib, d, _ = _display()
        return d is not None and lib.DisplayServicesSetBrightness(d, max(0.0, min(1.0, level / 100.0))) == 0
    except Exception:
        return False
