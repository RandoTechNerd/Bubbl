"""Bluetooth by voice: "what bluetooth devices do I have", "connect my earbuds", "disconnect the speaker", "pair new headphones".

The platform talks to the Bluetooth hardware (platforms: Windows' bthprops.cpl, the Mac's IOBluetooth); what a spoken name
means, the waiting and the words are here.
  * devices(): the paired (remembered) devices, with whether each is connected and what kind it is (headphones, speaker,
    keyboard, mouse, phone...), from the device's class.
  * connect(name) / disconnect(name): Windows switches the device's audio services on or off; a Mac opens or closes the
    connection. Either then connects or drops the device, which takes a few seconds. Pairing is never undone. The system
    may refuse; then Bubbl opens Bluetooth settings and says what to click, so it never just fails.
  * pair(): the system's own "add a device" page (the device has to be put in pairing mode by hand; that is the device's
    own button and cannot be done from the computer).
"""
import re
import time

from platforms import P

MAJOR = {0x01: "computer", 0x02: "phone", 0x03: "network", 0x04: "audio", 0x05: "input", 0x06: "imaging", 0x07: "wearable", 0x08: "toy", 0x09: "health"}


def kind_of(cod):
    major = (cod >> 8) & 0x1F; minor = (cod >> 2) & 0x3F
    if major == 0x04:
        return {0x01: "headset", 0x02: "hands-free", 0x05: "speaker", 0x06: "headphones", 0x07: "speaker", 0x08: "car audio"}.get(minor, "audio")
    if major == 0x05:
        return "keyboard" if minor & 0x10 else "mouse" if minor & 0x20 else "input"
    return MAJOR.get(major, "device")


def devices():
    """[{"name", "connected", "kind", "address", "_dev"}] of the paired devices. [] when there is no Bluetooth."""
    try:
        found = P.bluetooth_devices()
    except Exception:
        return []
    for d in found:
        d["kind"] = kind_of(d.pop("cod", 0) or 0)
    return found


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
    """Connected (on) or not. (worked, error code)."""
    return P.bluetooth_switch(dev, on)


def connect(name, wait=12.0):
    """(ok, words). Connects a paired device by its audio services, then checks it really did."""
    dev = find(name)
    if dev is None:
        return False, "I can't find that one among your paired devices. Say pair new headphones to add it."
    if dev["connected"]:
        return True, f"{dev['name']} is already connected."
    if dev["kind"] not in ("audio", "headset", "hands-free", "speaker", "headphones", "car audio"):
        return False, f"{dev['name']} isn't an audio device, so {P.os_label} connects it by itself when it is on and nearby."
    ok, err = _switch(dev, False)                      # off and on again: that is what makes Windows reach out to it now
    time.sleep(0.8)
    ok, err = _switch(dev, True)
    if not ok:
        return False, f"{P.os_label} wouldn't let me switch {dev['name']} on (error {err})."
    end = time.monotonic() + wait
    while time.monotonic() < end:
        now = find(dev["name"])
        if now and now["connected"]:
            return True, f"{dev['name']} is connected."
        time.sleep(1.0)
    return False, f"I asked {P.os_label} to connect {dev['name']}, but it hasn't connected. Is it switched on and out of its case?"


def disconnect(name):
    dev = find(name)
    if dev is None:
        return False, "I can't find that one among your paired devices."
    if not dev["connected"]:
        return True, f"{dev['name']} isn't connected."
    ok, err = _switch(dev, False)
    if not ok:
        return False, f"{P.os_label} wouldn't let me disconnect {dev['name']} (error {err})."
    return True, f"{dev['name']} is disconnected. Say connect {dev['name']} to bring it back."


def settings():
    P.open_settings("bluetooth")


def pair():
    """The system's own add-a-device page, straight to Bluetooth."""
    P.open_settings("bluetooth-pair")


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
