"""Bluetooth on macOS: the paired devices, and connecting or disconnecting one.

macOS ends any process that touches IOBluetooth without declaring Bluetooth use in its app bundle's Info.plist
(NSBluetoothAlwaysUsageDescription): the privacy check aborts it (2026-12-20: Bubbl run from source died with SIGABRT
on the first device list). So:
- devices() asks `system_profiler SPBluetoothDataType`, Apple's own tool, which may read them.
- switch() runs IOBluetooth's openConnection / closeConnection in a child process. Opening a connection also brings up a
  headset's audio. Run from source, the child is refused (Bubbl then opens Bluetooth settings and says what to click);
  in a Bubbl.app that declares Bluetooth use, macOS asks once and then it works. Pairing is never undone.
"""
import json
import subprocess
import sys

# system_profiler's minor type -> a Bluetooth class of device (major << 8 | minor << 2), which bluetooth.kind_of reads
_COD = {"headset": 0x0404, "hands-free": 0x0408, "headphones": 0x0418, "speaker": 0x0414, "loudspeaker": 0x0414,
        "car audio": 0x0420, "portable audio": 0x041C, "hifi audio": 0x0428, "audio": 0x0400,
        "keyboard": 0x0540, "mouse": 0x0580, "trackpad": 0x0580, "gamepad": 0x0508, "joystick": 0x0504,
        "phone": 0x020C, "smartphone": 0x020C, "computer": 0x0104, "laptop": 0x010C, "watch": 0x0704}


def devices():
    try:
        out = subprocess.run(["system_profiler", "SPBluetoothDataType", "-json"], capture_output=True, text=True, timeout=20).stdout
        data = (json.loads(out).get("SPBluetoothDataType") or [{}])[0]
    except Exception:
        return []
    found = []
    for key, connected in (("device_connected", True), ("device_not_connected", False)):
        for item in data.get(key) or []:
            for name, info in item.items():
                kind = str(info.get("device_minorType") or "").lower()
                found.append({"name": name or "Unnamed device", "connected": connected, "cod": _COD.get(kind, 0),
                              "address": str(info.get("device_address") or "").upper(), "_dev": None})
    return found


_SWITCH = """
import sys
from IOBluetooth import IOBluetoothDevice
d = IOBluetoothDevice.deviceWithAddressString_(sys.argv[1])
if d is None:
    sys.exit(3)
r = d.openConnection() if sys.argv[2] == "on" else d.closeConnection()
sys.exit(0 if int(r or 0) == 0 else 4)
"""


def switch(dev, on):
    """(worked, error code). The code is the child's: 3 no such device, 4 refused by the device, negative a signal (the
    privacy check's abort is -6)."""
    address = (dev.get("address") or "").replace(":", "-")
    if not address:
        return False, -1
    try:
        r = subprocess.run([sys.executable, *(["--bluetooth"] if getattr(sys, "frozen", False) else ["-c", _SWITCH]), address, "on" if on else "off"], capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return False, -2
    return r.returncode == 0, r.returncode
