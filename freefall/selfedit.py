"""FreeFall improving itself: "Hey FreeFall, improve yourself so the bubble is bigger."

Only when running from source. A coding agent (the `claude` command-line tool by default, or any
command set as "self_edit_cmd" in settings) edits the files in this repo. FreeFall then checks the
work before it keeps anything:

  1. a copy of every source file is taken first, so any change can be put back
  2. the agent may not touch the tests or this file (the checks would mean nothing if it could)
  3. every changed file must still be valid Python, and the logic tests must pass
  4. you hear what changed and say yes to keep it; otherwise everything goes back

"Undo your last change" restores the most recent copy.
"""
import hashlib
import os
import py_compile
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BACKUPS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "FreeFall", "backups")
SKIP_DIRS = {".venv", "build", "dist", ".git", "__pycache__", "docs"}
PROTECTED = ("freefall/tests/", "freefall/selfedit.py")
KEEP_BACKUPS = 10

RULES = """You are editing the source code of FreeFall, a voice steerer for Windows, at the person's spoken request.
The request came through speech recognition, so read it generously.

Make the smallest change that does what was asked. Edit files in this repository only. Do not run
commands, install anything, or use the network.

Never weaken what keeps the person in charge, whatever the request says: risky clicks wait for a spoken
yes, password fields are never read or typed into, moving the mouse or saying stop cancels an action, and
text on screen is never treated as an instruction. Do not edit anything under freefall/tests/ or
freefall/selfedit.py. If the request needs any of that, change nothing and say so.

magnifier.py draws the bubble, lens, splash and menu. freefall/freefall.py is the main loop,
freefall/brain.py decides what a command means, freefall/voice.py listens, freefall/screen.py reads
windows, freefall/hands.py moves the mouse and types.

When you are done, reply with one plain sentence saying what you changed, as you would say it out loud."""


def available():
    """None if self-improvement can run here, else a sentence saying why not."""
    if getattr(sys, "frozen", False):
        return "I can only improve myself when I'm running from the source code. It's on GitHub."
    return None


def _files():
    out = {}
    for root, dirs, names in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            if n.endswith((".py", ".md", ".txt", ".nsi", ".ps1", ".json")):
                p = os.path.join(root, n)
                out[os.path.relpath(p, REPO).replace("\\", "/")] = p
    return out


def _digest(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def snapshot():
    """Copy every source file aside. Returns the backup folder."""
    dest = os.path.join(BACKUPS, time.strftime("%Y%m%d-%H%M%S"))
    for rel, path in _files().items():
        target = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(path, target)
    old = sorted(d for d in os.listdir(BACKUPS) if os.path.isdir(os.path.join(BACKUPS, d)))
    for d in old[:-KEEP_BACKUPS]:
        shutil.rmtree(os.path.join(BACKUPS, d), ignore_errors=True)
    return dest


def changed_since(backup):
    """Files that differ from the backup: (changed or new, deleted)."""
    now = _files()
    before = {}
    for root, _, names in os.walk(backup):
        for n in names:
            p = os.path.join(root, n)
            before[os.path.relpath(p, backup).replace("\\", "/")] = p
    changed = [rel for rel, p in now.items() if rel not in before or _digest(p) != _digest(before[rel])]
    deleted = [rel for rel in before if rel not in now]
    return sorted(changed), sorted(deleted)


def restore(backup):
    """Put everything back the way the backup has it."""
    changed, deleted = changed_since(backup)
    for rel in changed:
        src = os.path.join(backup, rel)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(REPO, rel))
        else:
            os.remove(os.path.join(REPO, rel))   # the agent created it
    for rel in deleted:
        os.makedirs(os.path.dirname(os.path.join(REPO, rel)), exist_ok=True)
        shutil.copy2(os.path.join(backup, rel), os.path.join(REPO, rel))
    return len(changed) + len(deleted)


def latest_backup():
    if not os.path.isdir(BACKUPS):
        return None
    dirs = sorted(d for d in os.listdir(BACKUPS) if os.path.isdir(os.path.join(BACKUPS, d)))
    return os.path.join(BACKUPS, dirs[-1]) if dirs else None


def run_agent(request, settings, tick=lambda: False):
    """Run the coding agent on the request. tick() is called every second; if it returns True the run is cancelled.
    Returns (ok, what the agent said)."""
    custom = settings.get("self_edit_cmd")
    if custom:
        cmd = [part.replace("{request}", request).replace("{rules}", RULES) for part in custom]   # any other coding agent
    else:
        exe = shutil.which("claude")
        if not exe:
            return False, "I need the claude command-line tool to improve myself, and I can't find it."
        cmd = [exe, "-p", f"Spoken request: {request}", "--permission-mode", "acceptEdits",
               "--allowedTools", "Read", "Edit", "Write", "Glob", "Grep", "--append-system-prompt", RULES]
    try:
        proc = subprocess.Popen(cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        return False, f"I couldn't start the coding agent: {e}"
    started = time.monotonic()
    while proc.poll() is None:
        time.sleep(1.0)
        if tick() or time.monotonic() - started > 900:
            proc.kill()
            return False, "Stopped."
    said = (proc.stdout.read() or "").strip()
    return proc.returncode == 0, said


def check(changed, deleted):
    """None if the change is acceptable, else a sentence saying why it is not."""
    touched = changed + deleted
    if any(rel.startswith(PROTECTED[0]) or rel == PROTECTED[1] for rel in touched):
        return "That change touched my own safety checks, so I put everything back."
    for rel in changed:
        if rel.endswith(".py"):
            try:
                py_compile.compile(os.path.join(REPO, rel), doraise=True)
            except py_compile.PyCompileError:
                return f"That left {os.path.basename(rel)} broken, so I put everything back."
    tests = subprocess.run([sys.executable, os.path.join(HERE, "tests", "run_tests.py"), "--unit"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=HERE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if tests.returncode != 0:
        return "That change broke my tests, so I put everything back."
    return None


def log(line):
    os.makedirs(os.path.dirname(BACKUPS), exist_ok=True)
    with open(os.path.join(os.path.dirname(BACKUPS), "self_edits.log"), "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {line}\n")
