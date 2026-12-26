"""The PC's own settings Bubbl reads and changes directly: speaker volume and mute, the microphone's mute, which speaker or
headset plays the sound, and the Wi-Fi and Bluetooth radios. Radios and anything risky are only changed after a yes, by
the caller.

The Windows version (Core Audio through comtypes, radios through PowerShell) is platforms/win/sysctl.py, the Mac one
(AppleScript volume, Core Audio, networksetup) platforms/mac/sysctl.py. On any other platform each of these says it is not there yet.
"""
from platforms import P

RENDER, CAPTURE = 0, 1

if P.name == "win":
    from platforms.win.sysctl import (_vol, best_device, devices, mic_muted, radios, set_default,  # noqa: F401
                                      set_mic_mute, set_radio, volume)
elif P.name == "mac":
    from platforms.mac.sysctl import (best_device, devices, mic_muted, radios, set_default,  # noqa: F401
                                      set_mic_mute, set_radio, set_volume, volume)
else:
    def _missing(name):
        def f(*a, **k):
            raise NotImplementedError(f"sysctl.{name} is not available on this platform ({P.name}) yet")
        f.__name__ = name
        return f

    _vol, best_device, devices, mic_muted, radios, set_default, set_mic_mute, set_radio, volume = (
        _missing(n) for n in ("_vol", "best_device", "devices", "mic_muted", "radios", "set_default", "set_mic_mute", "set_radio", "volume"))
