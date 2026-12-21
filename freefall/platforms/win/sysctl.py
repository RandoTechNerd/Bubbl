"""Windows: the PC's own settings Bubbl reads and changes directly: speaker volume and mute, the microphone's mute, which
speaker or headset plays the sound, and the Wi-Fi and Bluetooth radios. Windows' audio interfaces (Core Audio, through
comtypes) and its radio interface (through PowerShell). Radios and anything risky are only changed after a yes, by the
caller. (Moved here from freefall/sysctl.py, which now hands these on.)
"""
import ctypes
import re
import subprocess
from ctypes import HRESULT, POINTER, c_float, c_uint, c_void_p
from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPWSTR

import comtypes
from comtypes import COMMETHOD, GUID, IUnknown


class IAudioEndpointVolume(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint))),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], c_uint), (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], c_uint), (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint), (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint), (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "SetMute", (["in"], BOOL), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL))),
    ]


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("val", c_void_p), ("pad", c_void_p)]


class IPropertyStore(IUnknown):
    _iid_ = GUID("{886d8eeb-8cf2-4446-8d02-cdba1dbdcf99}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(DWORD))),
        COMMETHOD([], HRESULT, "GetAt", (["in"], DWORD), (["out"], POINTER(PROPERTYKEY))),
        COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(PROPERTYKEY)), (["out"], POINTER(PROPVARIANT))),
    ]


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID)), (["in"], DWORD), (["in"], c_void_p), (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD), (["out"], POINTER(POINTER(IPropertyStore)))),
        COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(LPWSTR))),
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD))),
    ]


class IMMDeviceCollection(IUnknown):
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint))),
        COMMETHOD([], HRESULT, "Item", (["in"], c_uint), (["out"], POINTER(POINTER(IMMDevice)))),
    ]


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], DWORD), (["in"], DWORD), (["out"], POINTER(POINTER(IMMDeviceCollection)))),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], DWORD), (["in"], DWORD), (["out"], POINTER(POINTER(IMMDevice)))),
    ]


class IPolicyConfig(IUnknown):                    # not in the SDK, stable since Windows 7: sets the default speaker or microphone
    _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
    _methods_ = [COMMETHOD([], HRESULT, f"Unused{i}") for i in range(10)] + [
        COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], LPCWSTR), (["in"], DWORD)),
    ]


CLSID_Enumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
CLSID_PolicyConfig = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
RENDER, CAPTURE = 0, 1
FRIENDLY = PROPERTYKEY(GUID("{a45c254e-df1c-4efd-8020-67d146a850e0}"), 14)


def _enum():
    comtypes.CoInitialize()
    return comtypes.CoCreateInstance(CLSID_Enumerator, IMMDeviceEnumerator, comtypes.CLSCTX_ALL)


def _vol(flow=RENDER):
    dev = _enum().GetDefaultAudioEndpoint(flow, 1)                          # 1 = eMultimedia
    p = dev.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
    return ctypes.cast(p, POINTER(IAudioEndpointVolume))


def volume():
    """(level 0-100, muted)."""
    v = _vol(); return round(v.GetMasterVolumeLevelScalar() * 100), bool(v.GetMute())


def mic_muted():
    return bool(_vol(CAPTURE).GetMute())


_OFF = __import__("os").environ.get("BUBBL_TEST_SYSTEM_OFF") == "1"      # live tests: the PC's own settings are never changed


def set_mic_mute(on):
    if _OFF: print(f"   (test: mic mute {on} not set)"); return bool(on)
    _vol(CAPTURE).SetMute(bool(on), None); return mic_muted()


def _name(dev):
    try:
        store = dev.OpenPropertyStore(0)
        pv = store.GetValue(ctypes.byref(FRIENDLY))
        return ctypes.wstring_at(pv.val) if pv.vt == 31 and pv.val else ""
    except Exception:
        return ""


def devices(flow=RENDER):
    """[(id, name, is_default)] of the active speakers (or microphones)."""
    e = _enum(); default = e.GetDefaultAudioEndpoint(flow, 1).GetId()
    col = e.EnumAudioEndpoints(flow, 1); out = []                          # 1 = DEVICE_STATE_ACTIVE
    for i in range(col.GetCount()):
        d = col.Item(i); did = d.GetId(); out.append((did, _name(d), did == default))
    return out


def set_default(device_id):
    """Make this speaker (or microphone) the one Windows uses, for every role."""
    if _OFF: print("   (test: default device not changed)"); return True
    pc = comtypes.CoCreateInstance(CLSID_PolicyConfig, IPolicyConfig, comtypes.CLSCTX_ALL)
    for role in (0, 1, 2):
        pc.SetDefaultEndpoint(device_id, role)
    return True


def best_device(said, flow=RENDER):
    """The device whose name fits what was said: "headphones", "the Samsung monitor", "speakers"."""
    words = [w for w in re.findall(r"[a-z0-9]+", said.lower()) if w not in ("my", "the", "a", "to", "audio", "sound", "output", "device")]
    alias = {"headphones": ("headphone", "headset", "buds", "airpods", "earbuds"), "headphone": ("headphone", "headset", "buds"), "earbuds": ("buds", "headphone"),
             "speakers": ("speaker",), "speaker": ("speaker",), "monitor": ("monitor", "display", "hdmi", "displayport"), "tv": ("tv", "hdmi")}
    best = None
    for did, name, dflt in devices(flow):
        n = name.lower(); score = 0
        for w in words:
            if w in n or any(a in n for a in alias.get(w, ())):
                score += 1
        if score and (best is None or score > best[0]):
            best = (score, did, name)
    return (best[1], best[2]) if best else (None, None)


# ---------------------------------------------------------------- radios (Wi-Fi, Bluetooth), through Windows.Devices.Radios
_RADIO_PS = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$m = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $t) { $task = $m.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
[Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
"""


def radios():
    """{"WiFi": "On", "Bluetooth": "Off", ...} as Windows reports them now. Reads only."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _RADIO_PS + "$radios | % { \"$($_.Kind)=$($_.State)\" }"],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)
        return dict(l.strip().split("=", 1) for l in r.stdout.splitlines() if "=" in l)
    except Exception:
        return {}


def set_radio(kind, on):
    """Turn the Wi-Fi or Bluetooth radio on or off. The caller has asked first."""
    if _OFF: print(f"   (test: {kind} not turned {'on' if on else 'off'})"); return "test"
    state = "On" if on else "Off"
    script = _RADIO_PS + f"$r = $radios | ? {{ $_.Kind -eq '{kind}' }} | Select-Object -First 1; if ($r) {{ Await ($r.SetStateAsync('{state}')) ([Windows.Devices.Radios.RadioAccessStatus]) }} else {{ 'none' }}"
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=25, creationflags=0x08000000)
        return r.stdout.strip()
    except Exception as e:
        return f"failed: {e}"
