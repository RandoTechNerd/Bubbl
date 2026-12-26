"""What macOS has to allow before Bubbl can work, whether it has, and how to ask.

macOS gives these to an app, not to a script: Bubbl run from source gets them through the app it was started from
(Terminal, iTerm, the Claude app...), which is the name System Settings lists. responsible_app() finds that name, so
Bubbl can say which switch to turn on.
"""
import json
import os
import subprocess
import sys

PANES = {
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
    "input": "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent",
    "microphone": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
}
WHAT = {
    "microphone": ("Microphone", "to hear you"),
    "accessibility": ("Accessibility", "to read windows, click, type and move windows"),
    "screen": ("Screen Recording", "to see window names and take pictures of the screen"),
    "input": ("Input Monitoring", "for the Ctrl taps (pause, mute) and push to talk"),
}


def responsible_app():
    """The app macOS asks about for this process: the nearest one up the line of parents that is an app."""
    if getattr(sys, "frozen", False):
        from mag.base import BUBBL_STAGE
        return "Bubbl" + BUBBL_STAGE                # the app itself, by the name System Settings lists
    try:
        import psutil
        from AppKit import NSRunningApplication
        p = psutil.Process(os.getpid())
        while p is not None:
            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(p.pid)
            if app is not None and app.bundleIdentifier():
                return str(app.localizedName())
            p = p.parent()
    except Exception:
        pass
    return "the app you started Bubbl from"


def _mic():
    try:
        import AVFoundation as AV
        status = AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeAudio)
        return {3: True, 1: False, 2: False}.get(int(status))           # 0: not asked yet (None: macOS asks when it is first used)
    except Exception:
        return None


def status():
    """{key: True (allowed), False (not allowed), None (not asked yet)}."""
    import ApplicationServices as AX
    import Quartz as Q
    return {"microphone": _mic(), "accessibility": bool(AX.AXIsProcessTrusted()),
            "screen": bool(Q.CGPreflightScreenCaptureAccess()), "input": bool(Q.CGPreflightListenEventAccess())}


def fresh():
    """status(), asked by a newly started copy: macOS answers a running program from memory for some of these."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    cmd = [sys.executable, "--permissions"] if getattr(sys, "frozen", False) else \
          [sys.executable, "-c", f"import sys, json; sys.path.insert(0, {here!r}); from platforms.mac import permissions as p; print(json.dumps(p.status()))"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return json.loads(r.stdout.strip().splitlines()[-1])


def app_path():
    """Bubbl.app, when this is it; None run from source."""
    p = sys.executable
    return p[:p.index(".app/") + 4] if getattr(sys, "frozen", False) and ".app/" in p else None


def reopen():
    """Open Bubbl.app again once every part of this copy has gone (half a minute at most). A test copy stays a test copy."""
    app = app_path()
    if not app:
        return False
    keep = [x for k in ("APPDATA", "BUBBL_DATA", "FREEFALL_PORT", "FREEFALL_INSTANCE") if os.environ.get(k) for x in ("--env", f"{k}={os.environ[k]}")]
    wait = 'exe="$1"; shift; n=0; while [ $n -lt 60 ] && ps -axo command= | grep -v grep | grep -qF -- "$exe"; do n=$((n+1)); sleep 0.5; done; exec /usr/bin/open "$@"'
    # the exe is handed over without its last letter, so that this shell's own command line is not taken for Bubbl still running
    wait = wait.replace('"$exe"', '"${exe}l"')
    subprocess.Popen(["/bin/sh", "-c", wait, "sh", sys.executable[:-1], *keep, app], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def request(key):
    """Ask macOS for one (it shows its own prompt the first time, and lists the app in System Settings), then open the
    page in System Settings where it is switched on."""
    _asked_now = key == "microphone" and _mic() is None
    try:
        if key == "accessibility":
            import ApplicationServices as AX
            AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True})
        elif key == "screen":
            import Quartz as Q
            Q.CGRequestScreenCaptureAccess()
        elif key == "input":
            import Quartz as Q
            Q.CGRequestListenEventAccess()
        elif key == "microphone":
            import AVFoundation as AV
            AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(AV.AVMediaTypeAudio, lambda ok: None)
    except Exception:
        pass
    if key == "microphone" and _asked_now:
        return                                       # macOS's own question is on the screen, and Bubbl is not in the list until it is answered
    if key in PANES:
        subprocess.Popen(["open", PANES[key]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
