"""Screen recordings on a Mac: macOS's own recorder, `screencapture -v`, in a process of its own.

The screen only (never the camera) and no sound. Found on macOS 26 (2026-12-21):
- Only SIGINT (what Ctrl+C sends) makes screencapture finish the movie. SIGTERM or a kill ends it with NO file at all, so
  it is stopped with SIGINT and nothing else.
- It runs in its own session: a dev-mode reload, a Ctrl+C in Bubbl's Terminal or a closed Terminal window would otherwise
  end it (and lose the movie). Bubbl keeps its process number in a file, so a reloaded Bubbl can still stop it.
- Bubbl's own pictures of the screen (screencapture -x, every request) work while it records, and a second recording
  would run alongside the first: Bubbl allows one at a time.
- It records the main screen (the one with the menu bar), with the pointer. A recording nobody stops must still end,
  saved, instead of filling the disk (about 2 MB a second at 1920x1080). screencapture's own limit (-V) cannot be used:
  with it, SIGINT is ignored, so the recording could only be ended by throwing it away. A small timer process of its own
  sends the SIGINT at the limit instead (checking first that the process is still the recorder).
- It needs Screen Recording for the app that runs Bubbl; without it the movie shows only the desktop picture.
"""
import os
import signal
import subprocess
import time


def start(path, most_seconds, log_path):
    """Start recording into path (a .mov). Returns a handle (a dict that can be saved as JSON), or raises RuntimeError."""
    cmd = ["screencapture", "-x", "-C", "-v", path]
    with open(log_path, "w") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    time.sleep(1.0)                                              # a refusal (no permission, a bad path) ends it at once
    if proc.poll() is not None:
        why = _read(log_path) or f"it stopped at once (code {proc.returncode})"
        raise RuntimeError(why)
    limit = (f"sleep {int(most_seconds)}; ps -p {proc.pid} -o comm= | grep -q screencapture && kill -INT {proc.pid}")
    timer = subprocess.Popen(["/bin/sh", "-c", limit], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    return {"kind": "mac", "pid": proc.pid, "timer": timer.pid, "path": path, "cmd": cmd}


def _ours(handle):
    """The process, if it is still this recording (a process number can be reused by something else)."""
    import psutil
    try:
        p = psutil.Process(int(handle.get("pid") or 0))
        if p.name() == "screencapture" and handle.get("path") in p.cmdline():
            return p
    except (psutil.Error, ValueError):
        pass
    return None


def alive(handle):
    return _ours(handle) is not None


def stop(handle, wait=30.0):
    """End the recording and let screencapture write the movie. True once the file is there."""
    p = _ours(handle)
    if p is not None:
        try:
            os.kill(p.pid, signal.SIGINT)                        # never SIGTERM: that throws the movie away
            p.wait(timeout=wait)
        except Exception:
            pass
    try:
        os.killpg(int(handle.get("timer") or 0), signal.SIGTERM)      # the limit's timer (its own process group)
    except (OSError, ValueError):
        pass
    path = handle.get("path") or ""
    end = time.time() + 5.0
    while time.time() < end and not (os.path.exists(path) and os.path.getsize(path) > 0):
        time.sleep(0.2)
    return os.path.exists(path) and os.path.getsize(path) > 0


def _read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read().strip()[:300]
    except OSError:
        return ""
