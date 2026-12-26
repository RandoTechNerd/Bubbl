"""os.startfile for a Mac, where Python has none: the same call opens a file, a folder, a web address or an app, with
macOS's `open`. Bubbl calls os.startfile in about twenty places (open the screenshot folder, the saved diagram, Notepad
to type into...), so the Mac gives it one rather than each place learning about Macs.

Windows names with a Mac match are mapped (Notepad is TextEdit), and so are the settings pages and the Recycle Bin.
Other Windows-only addresses (shell:, search-ms:) raise OSError, as they would on a Windows that could not open them, and each caller
already says it could not.
"""
import os
import re
import subprocess

ALIASES = {                     # a Windows program name -> the Mac app that does that job
    "notepad": "TextEdit", "notepad.exe": "TextEdit", "wordpad": "TextEdit", "write.exe": "TextEdit",
    "calc": "Calculator", "calc.exe": "Calculator", "explorer": "Finder", "explorer.exe": "Finder",
    "mspaint": "Preview", "mspaint.exe": "Preview", "cmd": "Terminal", "cmd.exe": "Terminal", "powershell": "Terminal",
    "control": "System Settings", "taskmgr": "Activity Monitor", "taskmgr.exe": "Activity Monitor",
    "snippingtool": "Screenshot", "snippingtool.exe": "Screenshot",
}
_PANE = "x-apple.systempreferences:"
SETTINGS = {                    # a Windows settings page -> the System Settings page that does that job
    "ms-settings:bluetooth": "com.apple.BluetoothSettings", "ms-settings:network-wifi": "com.apple.wifi-settings-extension",
    "ms-settings:nightlight": "com.apple.Displays-Settings.extension", "ms-settings:display": "com.apple.Displays-Settings.extension",
    "ms-settings:notifications": "com.apple.Notifications-Settings.extension", "ms-settings:colors": "com.apple.Appearance-Settings.extension",
    "ms-settings:sound": "com.apple.Sound-Settings.extension", "ms-settings:windowsupdate": "com.apple.Software-Update-Settings.extension",
    "ms-settings:network-vpn": "com.apple.NetworkExtensionSettingsUI.NESettingsUIExtension", "ms-settings:batterysaver": "com.apple.Battery-Settings.extension",
    "ms-settings:storagesense": "com.apple.settings.Storage", "ms-settings:printers": "com.apple.Print-Scan-Settings.extension",
    "ms-settings:network-airplanemode": "com.apple.wifi-settings-extension", "ms-settings:network-mobilehotspot": "com.apple.Sharing-Settings.extension",
    "ms-settings:defaultapps": "com.apple.Desktop-Settings.extension", "ms-settings:easeofaccess": "com.apple.Accessibility-Settings.extension",
    "ms-settings:dateandtime": "com.apple.Date-Time-Settings.extension", "ms-settings:personalization-background": "com.apple.Wallpaper-Settings.extension",
    "windowsdefender://threat": "com.apple.settings.PrivacySecurity.extension",
}
FOLDERS = {"shell:recyclebinfolder": "~/.Trash", "shell:downloads": "~/Downloads"}
WINDOWS_ONLY = re.compile(r"^(?:shell|ms-[\w-]+|search-ms|windowsdefender|microsoft-edge):", re.I)


def startfile(target, operation=None, *args, **kwargs):
    t = os.fspath(target).strip()
    alias = ALIASES.get(t.lower())
    if alias:
        cmd = ["open", "-a", alias]
    elif t.lower() in SETTINGS:
        cmd = ["open", _PANE + SETTINGS[t.lower()]]
    elif t.lower() in FOLDERS:
        cmd = ["open", os.path.expanduser(FOLDERS[t.lower()])]
    elif t.lower().startswith("ms-settings:"):
        cmd = ["open", "-a", "System Settings"]                # a page this Mac has no match for: Settings itself
    elif WINDOWS_ONLY.match(t):
        raise FileNotFoundError(f"{t!r} is a Windows address")
    elif os.path.exists(t) or re.match(r"^[a-z][a-z0-9+.-]*:", t, re.I):
        cmd = ["open", t]                                      # a file, a folder, an .app, or https:, mailto:, x-apple...
    else:
        cmd = ["open", "-a", t]                                # an app's name: "Google Chrome", "Calculator"
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=15)
    if r.returncode:
        raise FileNotFoundError(f"open {t!r}: {r.stderr.decode(errors='replace').strip()[:200]}")


def apps():
    """Every app in the Applications folders: {name: path to the .app}. Like Windows' All apps list."""
    out = {}
    roots = ["/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities",
             os.path.expanduser("~/Applications")]
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for f in names:
            if f.endswith(".app") and not f.startswith("."):
                out.setdefault(f[:-4], os.path.join(root, f))
    return out


def install():
    if not hasattr(os, "startfile"):
        os.startfile = startfile
