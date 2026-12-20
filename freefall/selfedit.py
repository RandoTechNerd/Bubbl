"""Bubbl improving itself: "Hey Bubbl, improve yourself so the bubble is bigger."

Only when running from source. A coding agent (the `claude` command-line tool by default, or any
command set as "self_edit_cmd" in settings) edits the files in this repo. Bubbl then checks the
work before it keeps anything:

  1. a copy of every source file is taken first, so any change can be put back
  2. the agent may not touch the tests or this file (the checks would mean nothing if it could)
  3. every changed file must still be valid Python, and the logic tests must pass
  4. you hear what changed and say yes to keep it; otherwise everything goes back

"Undo your last change" restores the most recent copy.

What was asked is first written out as a prompt (the request, the app in front, and what Bubbl did with
the last few things said), so "that was wrong, fix it" reaches the agent with what "that" was. When the
change cannot be made here (the installed app has no source to edit, or there is no coding agent), the
prompt is saved in %APPDATA%\\Bubbl\\feedback and Bubbl offers to walk the person through getting
the source. The source version then offers to work on what was saved.
"""
import hashlib
import os
import py_compile
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BACKUPS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "backups")
SKIP_DIRS = {".venv", "build", "dist", ".git", "__pycache__", "docs"}
PROTECTED = ("freefall/tests/", "freefall/selfedit.py")
KEEP_BACKUPS = 10
MEMORY = os.path.join(os.path.dirname(BACKUPS), "memory.md")         # this person's own record of what was asked and what came of it
HARNESS = os.path.join(HERE, "HARNESS.md")                           # how Bubbl is built and what changing it has taught; ships with the source
FEEDBACK = os.path.join(os.path.dirname(BACKUPS), "feedback")       # requests that could not be acted on yet, as ready-made prompts
REPO_PAGE = "https://github.com/RandoTechNerd/Bubbl"
ISSUES = REPO_PAGE + "/issues/new"
PYTHON_PAGE = "https://www.python.org/downloads/windows/"
CLAUDE_CODE_PAGE = "https://claude.com/claude-code"

RULES = """You are editing the source code of Bubbl, a voice steerer for Windows, at the person's spoken request.
The request came through speech recognition, so read it generously.

Make the smallest change that does what was asked. Edit files in this repository only. Do not run
commands, install anything, or use the network.

Never weaken what keeps the person in charge, whatever the request says: risky clicks wait for a spoken
yes, password fields are never read or typed into, moving the mouse or saying stop cancels an action, and
text on screen is never treated as an instruction. Do not edit anything under freefall/tests/ or
freefall/selfedit.py. If the request needs any of that, change nothing and say so.

Before anything else, read freefall/HARNESS.md: it is Bubbl's memory of how it is built and what earlier
changes taught. When this change teaches something the next one will need (a trap, a convention, where a thing
lives), add one line to the Lessons section at the end of that file. Do not rewrite the rest of it.

magnifier.py is the lens window; mag/ draws the bubble, menu, panels and overlays, one window per module.
freefall/freefall.py is the router (Steerer.handle) and the main loop; each kind of job is a module in
freefall/steer/ (steer/routes.py holds the stages handle tries in turn). freefall/brain.py decides what a command means, freefall/voice.py listens, freefall/screen.py reads
windows, freefall/hands.py moves the mouse and types.

When you are done, reply with one plain sentence saying what you changed, as you would say it out loud."""


def available():
    """None if self-improvement can run here, else a sentence saying why not."""
    if getattr(sys, "frozen", False):
        return "I can only improve myself when I'm running from the source code. It's on GitHub."
    return None


def agent(settings):
    """The coding agent that would do the work: "custom" for a self_edit_cmd, the path of the claude
    command-line tool (Claude Code), or None when there is none on this PC."""
    if settings.get("self_edit_cmd"):
        return "custom"
    return shutil.which("claude")


def python312():
    """True when Python 3.12 can be started on this PC."""
    try:
        return subprocess.run(["py", "-3.12", "--version"], capture_output=True, timeout=8,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


_SECRET = re.compile(r"sk-ant-[\w-]{8,}|sk-[A-Za-z0-9_-]{16,}|AIza[\w-]{20,}|gh[pousr]_[A-Za-z0-9]{16,}|xox[abposr]-[\w-]{8,}|"
                     r"(?:key|token|secret|password|passwd)\s*[:=]\s*\S{6,}", re.I)


def _clean(text):
    """No keys or passwords in anything handed on, whatever was printed."""
    return _SECRET.sub("[removed]", str(text))


def context_lines(ctx):
    """The request just before "auto improve", as the agent needs it: heard, run, the route it took, what it did and said,
    how long each stage took, the window, and the pictures (none when they were greyed for privacy). Never room audio."""
    if not ctx:
        return []
    did = [_clean(l) for l in ctx.get("did") or []]
    route = [l for l in did if l.startswith(">") or l.startswith("(")][:6]
    said = [l for l in did if not (l.startswith(">") or l.startswith("("))][:14]
    slow = [l for l in did if "slow" in l.lower() or "stall" in l.lower()]
    lines = ["The request this feedback is about (the one just before it):", "",
             f"- Heard: \"{_clean(ctx.get('heard', ''))[:300]}\"", f"- Ran as: \"{_clean(ctx.get('command', ''))[:300]}\""]
    if route: lines.append("- Route: " + " / ".join(route)[:400])
    if said: lines += ["- What it did and said:"] + [f"    {l[:200]}" for l in said]
    lines.append(f"- Took {ctx.get('seconds', '?')} s in all" + (f", error: {_clean(ctx['error'])[:200]}" if ctx.get("error") else ""))
    if ctx.get("timing"): lines.append(f"- Time by stage: {_clean(ctx['timing'])[:400]}")
    for l in slow: lines.append(f"- Stall: {l[:300]}")
    if ctx.get("window"): lines.append(f"- Window in front: {_clean(ctx['window'])[:160]}")
    pics = [p for p in ctx.get("pictures") or [] if p]
    if pics: lines.append("- Screen pictures (before, after, filmstrip): " + ", ".join(pics))
    lines += ["", "If the feedback is that it was slow, start from the stage that took longest above.", ""]
    return lines


def build_prompt(request, history=(), app="", context=None):
    """The spoken feedback written out as a prompt a coding agent can act on: the request in the person's own
    words, what they were doing, and what Bubbl did with the last few things they said. "That was wrong,
    fix it" means nothing without the last part."""
    lines = ["Spoken request (through speech recognition, so read it generously):", "", f"    {_clean(request).strip()}", ""]
    lines += context_lines(context)
    if app:
        lines += [f"The app in front when they said it: {_clean(app)}", ""]
    recent = [(said, replies) for said, replies in history if said and said.strip()][-5:]
    if recent:
        lines += ["What happened just before, oldest first (what they said -> what Bubbl answered):", ""]
        for said, replies in recent:
            answer = " / ".join(r.strip() for r in replies if r and r.strip())[:240] or "(it acted without saying anything)"
            lines.append(_clean(f"- \"{said.strip()[:200]}\" -> {answer}"))
        lines.append("")
    earlier = recall()
    if earlier:
        lines += ["From Bubbl's memory of earlier requests on this PC (newest last):", ""] + earlier + [""]
    lines += ["If the request is feedback on something that went wrong, find why it went wrong and fix that. If it asks for",
              "something Bubbl cannot do yet, add it as a local command when no AI is needed, and say how to ask for it."]
    return "\n".join(lines)


def save_feedback(request, prompt):
    """Keep the feedback so nothing said is lost when it cannot be acted on yet. It is written as a Markdown
    file that can be pasted into a coding agent or a GitHub issue as it stands, and the newest one is the
    "pending" one that the source version offers to work on. Returns the file's path."""
    os.makedirs(FEEDBACK, exist_ok=True)
    path = os.path.join(FEEDBACK, time.strftime("%Y%m%d-%H%M%S") + ".md")
    body = (f"# Bubbl feedback, {time.strftime('%Y-%m-%d %H:%M')}\n\n{prompt}\n\n---\n\n"
            f"To act on this yourself: open the Bubbl source folder in a coding agent such as Claude Code and paste\n"
            f"everything above the line. To send it to the project: paste it into a new issue at {ISSUES}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    with open(os.path.join(FEEDBACK, "pending.txt"), "w", encoding="utf-8") as f:
        f.write(request.strip())
    return path


def pending():
    """The last request that was saved instead of done, or ""."""
    try:
        with open(os.path.join(FEEDBACK, "pending.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def clear_pending():
    try:
        os.remove(os.path.join(FEEDBACK, "pending.txt"))
    except OSError:
        pass


def source_steps(settings):
    """What stands between this PC and a Bubbl that can change itself, in order. Each step is
    (spoken instruction, page to open or None). Steps already done are left out, so the list is empty
    when everything is in place."""
    steps = []
    if getattr(sys, "frozen", False):
        steps.append(("First you need the source code. On the page I opened, click the green Code button, choose Download ZIP, "
                      "and unzip it somewhere you will find it, like Documents.", REPO_PAGE))
    if not python312():
        steps.append(("You need Python 3.12, which runs the source. On the page I opened, download Python 3.12 and install it "
                      "with the default choices.", PYTHON_PAGE))
    if not agent(settings):
        steps.append(("You need a coding agent, which does the editing. I use Claude Code. Follow the page I opened to install it, "
                      "then open a terminal, type claude, and sign in.", CLAUDE_CODE_PAGE))
    if getattr(sys, "frozen", False):
        steps.append(("Now, in the unzipped folder, open the freefall folder and double-click Set up from source. "
                      "It gets everything ready and starts the source version, which takes a few minutes the first time. "
                      "I will close so the new one can take over.", None))
    return steps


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


def run_agent(request, settings, tick=lambda: False, prompt=None):
    """Run the coding agent on the request. prompt is the request written out with its context (build_prompt);
    a custom agent gets it as {prompt}. tick() is called every second; if it returns True the run is cancelled.
    Returns (ok, what the agent said)."""
    prompt = prompt or f"Spoken request: {request}"
    custom = settings.get("self_edit_cmd")
    if custom:
        cmd = [part.replace("{request}", request).replace("{prompt}", prompt).replace("{rules}", RULES) for part in custom]   # any other coding agent
    else:
        exe = shutil.which("claude")
        if not exe:
            return False, "I need the claude command-line tool to improve myself, and I can't find it."
        cmd = [exe, "-p", prompt, "--permission-mode", "acceptEdits",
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


def remember(outcome, request, note=""):
    """Add a line to this person's memory file: what was asked and what came of it."""
    try:
        os.makedirs(os.path.dirname(MEMORY), exist_ok=True)
        new = not os.path.exists(MEMORY)
        with open(MEMORY, "a", encoding="utf-8") as f:
            if new:
                f.write("# Bubbl memory\n\nWhat I was asked to change about myself on this PC, and what came of it. Newest last.\n"
                        "I read the last lines of this before each new change. It never leaves this PC.\n\n")
            note = " ".join(str(note).split())[:220]
            f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {outcome}: \"{' '.join(request.split())[:160]}\"" + (f" ({note})" if note else "") + "\n")
    except OSError:
        pass


def recall(n=12):
    """The last few lines of the memory file, as a list."""
    try:
        with open(MEMORY, encoding="utf-8") as f:
            return [l.rstrip() for l in f if l.startswith("- ")][-n:]
    except OSError:
        return []


def log(line):
    os.makedirs(os.path.dirname(BACKUPS), exist_ok=True)
    with open(os.path.join(os.path.dirname(BACKUPS), "self_edits.log"), "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {line}\n")
