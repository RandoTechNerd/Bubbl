"""os.startfile for a Mac, where Python has none: the same call opens a file, a folder, a web address or an app, with
macOS's `open`. Bubbl calls os.startfile in about twenty places (open the screenshot folder, the saved diagram, Notepad
to type into...), so the Mac gives it one rather than each place learning about Macs.

Windows names with a Mac match are mapped (Notepad is TextEdit). Windows-only addresses (shell:, ms-settings:,
search-ms:, windowsdefender:) raise OSError, as they would on a Windows that could not open them, and each caller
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
WINDOWS_ONLY = re.compile(r"^(?:shell|ms-[\w-]+|search-ms|windowsdefender|microsoft-edge):", re.I)


def startfile(target, operation=None, *args, **kwargs):
    t = os.fspath(target).strip()
    alias = ALIASES.get(t.lower())
    if alias:
        cmd = ["open", "-a", alias]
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
