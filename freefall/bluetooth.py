"""Bluetooth by voice: "what bluetooth devices do I have", "connect my earbuds", "disconnect the speaker", "pair new headphones".

Windows' own Bluetooth API (bthprops.cpl) through ctypes, so nothing extra is installed:
  * devices(): the paired (remembered) devices, with whether each is connected and what kind it is (headphones, speaker,
    keyboard, mouse, phone...), from the device's class.
  * connect(name) / disconnect(name): for audio devices, switch the device's audio services (A2DP sink, Hands-Free,
    Headset) on or off with BluetoothSetServiceState. Windows then connects or drops the device, which takes a few
    seconds. Pairing is never undone. Windows may refuse that switch on some PCs; then Bubbl opens Bluetooth settings
    and says what to click, so it never just fails.
  * pair(): Windows' "Add a device" window (the device has to be put in pairing mode by hand; that is the device's own
    button and cannot be done from the PC).
"""
import ctypes
import os
import re
import time
from ctypes import wintypes

_AUDIO = ("0000110b-0000-1000-8000-00805f9b34fb",   # A2DP audio sink (music)
          "0000111e-0000-1000-8000-00805f9b34fb",   # Hands-Free (calls, the microphone)
          "00001108-0000-1000-8000-00805f9b34fb")   # Headset
MAJOR = {0x01: "computer", 0x02: "phone", 0x03: "network", 0x04: "audio", 0x05: "input", 0x06: "imaging", 0x07: "wearable", 0x08: "toy", 0x09: "health"}


class _ST(ctypes.Structure):
    _fields_ = [(n, wintypes.WORD) for n in ("y", "mo", "dw", "d", "h", "mi", "s", "ms")]


class _INFO(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("Address", ctypes.c_ulonglong), ("ulClassofDevice", wintypes.ULONG), ("fConnected", wintypes.BOOL),
                ("fRemembered", wintypes.BOOL), ("fAuthenticated", wintypes.BOOL), ("stLastSeen", _ST), ("stLastUsed", _ST), ("szName", wintypes.WCHAR * 248)]


class _SEARCH(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("fReturnAuthenticated", wintypes.BOOL), ("fReturnRemembered", wintypes.BOOL), ("fReturnUnknown", wintypes.BOOL),
                ("fReturnConnected", wintypes.BOOL), ("fIssueInquiry", wintypes.BOOL), ("cTimeoutMultiplier", ctypes.c_ubyte), ("hRadio", wintypes.HANDLE)]


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, s):
        h = s.replace("-", ""); g = cls(int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16))
        for i in range(8):
            g.Data4[i] = int(h[16 + i * 2:18 + i * 2], 16)
        return g


def _api():
    bt = ctypes.WinDLL("bthprops.cpl")
    bt.BluetoothFindFirstDevice.restype = wintypes.HANDLE
    bt.BluetoothFindFirstDevice.argtypes = [ctypes.POINTER(_SEARCH), ctypes.POINTER(_INFO)]
    bt.BluetoothFindNextDevice.argtypes = [wintypes.HANDLE, ctypes.POINTER(_INFO)]
    bt.BluetoothFindDeviceClose.argtypes = [wintypes.HANDLE]
    bt.BluetoothSetServiceState.argtypes = [wintypes.HANDLE, ctypes.POINTER(_INFO), ctypes.POINTER(_GUID), wintypes.DWORD]
    bt.BluetoothSetServiceState.restype = wintypes.DWORD
    return bt


def kind_of(cod):
    major = (cod >> 8) & 0x1F; minor = (cod >> 2) & 0x3F
    if major == 0x04:
        return {0x01: "headset", 0x02: "hands-free", 0x05: "speaker", 0x06: "headphones", 0x07: "speaker", 0x08: "car audio"}.get(minor, "audio")
    if major == 0x05:
        return "keyboard" if minor & 0x10 else "mouse" if minor & 0x20 else "input"
    return MAJOR.get(major, "device")


def devices():
    """[{"name", "connected", "kind", "address", "_info"}] of the paired devices. [] when there is no Bluetooth."""
    try:
        bt = _api()
    except OSError:
        return []
    sp = _SEARCH(ctypes.sizeof(_SEARCH), True, True, False, True, False, 0, None)
    info = _INFO(); info.dwSize = ctypes.sizeof(_INFO)
    h = bt.BluetoothFindFirstDevice(ctypes.byref(sp), ctypes.byref(info))
    out = []
    if not h:
        return out
    try:
        while True:
            if info.fRemembered or info.fAuthenticated:
                keep = _INFO(); ctypes.memmove(ctypes.byref(keep), ctypes.byref(info), ctypes.sizeof(_INFO))
                out.append({"name": info.szName or "Unnamed device", "connected": bool(info.fConnected), "kind": kind_of(info.ulClassofDevice),
                            "address": f"{info.Address:012X}", "_info": keep})
            info = _INFO(); info.dwSize = ctypes.sizeof(_INFO)
            if not bt.BluetoothFindNextDevice(h, ctypes.byref(info)):
                break
    finally:
        bt.BluetoothFindDeviceClose(h)
    return out


_WORDS = {"earbuds": ("buds", "pods", "earbud", "airpods", "galaxy buds", "pixel buds"), "headphones": ("headphone", "headset", "cans", "wh-", "wf-", "bose", "sony", "beats", "jabra"),
          "speaker": ("speaker", "soundbar", "jbl", "boom", "echo", "sonos"), "mouse": ("mouse", "mx"), "keyboard": ("keyboard", "keys")}


def find(name, devs=None):
    """The paired device a spoken name means: by name, or by kind ("my earbuds", "the speaker", "my headphones")."""
    devs = devices() if devs is None else devs
    if not devs:
        return None
    want = re.sub(r"^(?:my|the|our|those|these)\s+", "", (name or "").lower().strip(" .!?"))
    want = re.sub(r"\s+(?:please|now)$", "", want)
    if not want:
        return None
    for d in devs:
        if want == d["name"].lower() or want in d["name"].lower():
            return d
    import difflib
    best = max(devs, key=lambda d: difflib.SequenceMatcher(None, want, d["name"].lower()).ratio())
    if difflib.SequenceMatcher(None, want, best["name"].lower()).ratio() >= 0.6:
        return best
    for group, hints in _WORDS.items():
        if want.rstrip("s") in (group.rstrip("s"), *[h.rstrip("s") for h in hints[:1]]) or want in hints:
            hit = [d for d in devs if any(h in d["name"].lower() for h in hints) or (group == "headphones" and d["kind"] in ("headphones", "headset", "hands-free"))
                   or (group == "earbuds" and d["kind"] in ("headphones", "headset", "hands-free")) or (group == "speaker" and d["kind"] == "speaker")
                   or (group in ("mouse", "keyboard") and d["kind"] == group)]
            if hit:
                return sorted(hit, key=lambda d: d["connected"])[0]     # the one not yet connected, when asked to connect
    return None


def _switch(dev, on):
    """Audio services on (connect) or off (disconnect). (worked, error code)."""
    bt = _api(); errs = []
    for g in _AUDIO:
        guid = _GUID.of(g)
        r = bt.BluetoothSetServiceState(None, ctypes.byref(dev["_info"]), ctypes.byref(guid), 1 if on else 0)
        if r not in (0, 87, 1168):          # 87: that service is not on this device; 1168: already in that state
            errs.append(r)
    return (not errs), (errs[0] if errs else 0)


def connect(name, wait=12.0):
    """(ok, words). Connects a paired device by its audio services, then checks it really did."""
    dev = find(name)
    if dev is None:
        return False, "I can't find that one among your paired devices. Say pair new headphones to add it."
    if dev["connected"]:
        return True, f"{dev['name']} is already connected."
    if dev["kind"] not in ("audio", "headset", "hands-free", "speaker", "headphones", "car audio"):
        return False, f"{dev['name']} isn't an audio device, so Windows connects it by itself when it is on and nearby."
    ok, err = _switch(dev, False)                      # off and on again: that is what makes Windows reach out to it now
    time.sleep(0.8)
    ok, err = _switch(dev, True)
    if not ok:
        return False, f"Windows wouldn't let me switch {dev['name']} on (error {err})."
    end = time.monotonic() + wait
    while time.monotonic() < end:
        now = find(dev["name"])
        if now and now["connected"]:
            return True, f"{dev['name']} is connected."
        time.sleep(1.0)
    return False, f"I asked Windows to connect {dev['name']}, but it hasn't connected. Is it switched on and out of its case?"


def disconnect(name):
    dev = find(name)
    if dev is None:
        return False, "I can't find that one among your paired devices."
    if not dev["connected"]:
        return True, f"{dev['name']} isn't connected."
    ok, err = _switch(dev, False)
    if not ok:
        return False, f"Windows wouldn't let me disconnect {dev['name']} (error {err})."
    return True, f"{dev['name']} is disconnected. Say connect {dev['name']} to bring it back."


def settings():
    os.startfile("ms-settings:bluetooth")


def pair():
    """Windows' Add a device window, straight to Bluetooth."""
    try:
        os.startfile("ms-settings-connectabledevices:devicediscovery")
    except OSError:
        os.startfile("ms-settings:bluetooth")


def describe(devs=None):
    devs = devices() if devs is None else devs
    if not devs:
        return "No paired Bluetooth devices, or Bluetooth is off."
    on = [d for d in devs if d["connected"]]; off = [d for d in devs if not d["connected"]]
    parts = []
    if on:
        parts.append("Connected: " + ", ".join(f"{d['name']} ({d['kind']})" for d in on) + ".")
    if off:
        parts.append("Paired but not connected: " + ", ".join(f"{d['name']} ({d['kind']})" for d in off) + ".")
    return " ".join(parts)


# ---- the voice commands
_BT = r"(?:blue ?tooth|bt)"
LIST = re.compile(rf"^(?:what|which|list|show(?: me)?)(?: are)?(?: my| the)? {_BT}(?: devices| things| stuff)?(?: (?:do i have|are (?:there|connected|paired)|is connected))?$"
                  rf"|^(?:what(?:'s| is)|is anything) connected(?: (?:by|over|with|to) {_BT})?$|^{_BT} devices$", re.I)
CONNECT = re.compile(rf"^(?:(?:can you|please)\s+)*(?:connect|reconnect|hook up|link)(?: to)? (?P<what>[^.!?]+?)(?: (?:by|over|with|via|on) {_BT})?(?:[.!?].*)?$", re.I)
DISCONNECT = re.compile(rf"^(?:(?:can you|please)\s+)*(?:disconnect|unhook|unlink|drop)(?: from)? (?P<what>[^.!?]+?)(?: (?:from|on|over) {_BT})?(?:[.!?].*)?$", re.I)
PAIR = re.compile(rf"^(?:(?:can you|please|help me)\s+)*(?:pair|add|set up)(?: (?:a|my|some|new|the))*(?: new)? (?P<what>[^.!?]+?)(?: (?:by|over|with|via|on) {_BT})?(?:[.!?].*)?$", re.I)
OPEN = re.compile(rf"^(?:open|show)(?: me)?(?: the)? {_BT}(?: settings| page)?$|^{_BT} settings$", re.I)
_DEVICEISH = re.compile(rf"\b(?:{_BT}|ear ?buds?|ear ?pods|air ?pods|buds|headphones?|headset|speakers?|soundbar|mouse|keyboard|controller|watch|car)\b", re.I)


def is_device_talk(what, devs=None):
    """Is the thing in "connect X" a Bluetooth device (not "connect to the VPN", "connect the dots")?"""
    if _DEVICEISH.search(what or ""):
        return True
    return find(what, devs) is not None
