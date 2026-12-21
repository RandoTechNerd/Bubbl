"""What macOS has to allow before Bubbl can work, whether it has, and how to ask.

macOS gives these to an app, not to a script: Bubbl run from source gets them through the app it was started from
(Terminal, iTerm, the Claude app...), which is the name System Settings lists. responsible_app() finds that name, so
Bubbl can say which switch to turn on.
"""
import os
import subprocess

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


def request(key):
    """Ask macOS for one (it shows its own prompt the first time, and lists the app in System Settings), then open the
    page in System Settings where it is switched on."""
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
    if key in PANES:
        subprocess.Popen(["open", PANES[key]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
