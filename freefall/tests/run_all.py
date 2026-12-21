"""The whole regression in one go, with no live part: the unit tests, every *_check.py, every phrase file through
route_check.py, and the practice-mode leak check. It runs on a test port with its own settings folder, never the
person's own Bubbl, and it reads the PC's own settings (brightness, sound, radios...) before and after: if anything
changed, it says so loudly and fails, even when a test failed or crashed.

Run: python tests\\run_all.py [OUTDIR]
"""
import os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="bubbl_all_")
os.makedirs(os.path.join(OUT, "appdata", "Bubbl"), exist_ok=True)
env = dict(os.environ, APPDATA=os.path.join(OUT, "appdata"), FREEFALL_PORT="47914", PYTHONIOENCODING="utf-8")
if sys.platform != "win32": env.setdefault("BUBBL_PLATFORM", "fake")     # the pretend computer (platforms/fake.py) off Windows
SKIP_CHECKS = {"route_check", "voice_loop_check", "replay_check", "size_matrix", "actions_live", "dryrun_leaks"}   # live ones, or run below
SKIP_TEXT = ("page_sample", "images_checks_notes", "speech_model",
             "common_requests.txt")        # the website demo's list (BubblSite); the app's own copy is common_requests_app.txt


def run(args, timeout=600):
    try:
        p = subprocess.run([sys.executable, "-u", *args], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, "TIMED OUT"


FIXTURE = {"setup_done": True, "welcomed": True, "gmail_account": "sam.tester@example.com",          # made up: example.com only
           "mail_recipients": ["jamie.rivera@example.com", "pat.lee@example.com"]}
env["GEMINI_API_KEY"] = "stub-not-a-real-key"        # "can you make pictures" sees a key; nothing here ever calls Google (the leak check traps it)


def leftover_test_copies():
    """Any lens, Bubbl or Test Pad still running from this repo (the test copy), not the person's own Bubbl: closed, and
    named. A second bubble left on their screen is a failure (2026-12-18: "two are open??")."""
    me = os.path.normcase(os.path.dirname(ROOT))
    if sys.platform != "win32":
        # Off Windows the person's own Bubbl also runs from this repo (2026-12-21: this closed the real Bubbl on a Mac).
        # Theirs holds its one-copy lock in their real Bubbl folder; a test copy's is in the test's folder, or it has none.
        import psutil
        theirs = os.path.join(os.path.expanduser("~/Library/Application Support") if sys.platform == "darwin"
                              else os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "Bubbl")
        out = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True, errors="replace").stdout
        left = []
        for line in out.splitlines():
            pid, _, cmdline = line.strip().partition(" ")
            if pid.isdigit() and me in cmdline and int(pid) != os.getpid() and "run_all.py" not in cmdline and \
                    any(n in cmdline for n in ("magnifier.py", "freefall.py", "test_pad.py")):
                try:
                    if any(f.path.startswith(theirs + os.sep) for f in psutil.Process(int(pid)).open_files()):
                        continue                                  # the person's own Bubbl or lens: never closed
                except (psutil.Error, OSError):
                    pass
                left.append(f"{pid} {cmdline.strip()[-70:]}")
                subprocess.run(["kill", pid], capture_output=True)
        return left
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'magnifier\\.py|freefall\\.py|test_pad\\.py' } | "
          "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    left = []
    for line in out.splitlines():
        pid, _, cmdline = line.partition("|")
        if pid.strip().isdigit() and me in os.path.normcase(cmdline) and int(pid) != os.getpid() and "run_all.py" not in cmdline:
            left.append(f"{pid.strip()} {cmdline.strip()[-70:]}")
            subprocess.run(["taskkill", "/T", "/F", "/PID", pid.strip()], capture_output=True)
    return left


def main():
    import json
    json.dump(FIXTURE, open(os.path.join(OUT, "appdata", "Bubbl", "settings.json"), "w", encoding="utf-8"))
    # The BREPcode catalogue ("make me a phone stand"), built once now, outside practice mode, from the local BREPcode
    # source if there is one (a local node read, nothing else). Otherwise whether the checks had it depended on an earlier
    # step happening to build it, and practice mode then flagged the build as a leak.
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, '.'); import brepbubble; print(len(brepbubble.catalog()), 'BREPcode designs')"],
                   cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    state = os.path.join(OUT, "system_before.json")
    subprocess.run([sys.executable, os.path.join(HERE, "system_state.py"), "save", state], cwd=ROOT, capture_output=True)
    failed = []
    try:
        code, out = run([os.path.join(HERE, "run_tests.py"), "--unit"]); print("unit:", out.splitlines()[-1] if out else "?"); code and failed.append("unit")
        for f in sorted(os.listdir(HERE)):
            n, ext = os.path.splitext(f)
            if ext == ".py" and n.endswith("_check") and n not in SKIP_CHECKS:
                code, out = run([os.path.join(HERE, f), "--quick"]); print(f"{n}: {out.splitlines()[-1] if out else '?'}"); code and failed.append(n)
        for f in sorted(os.listdir(HERE)):
            if f.endswith(".txt") and not any(s in f or s == f for s in SKIP_TEXT):
                code, out = run([os.path.join(HERE, "route_check.py"), os.path.join(HERE, f)], timeout=400)
                lines = [l for l in out.splitlines() if "passed" in l or l.strip().startswith("FAIL")]
                if lines: print(f"{f[:-4]}: {' '.join(l.strip() for l in lines[-5:])}")
        code, out = run([os.path.join(HERE, "dryrun_leaks.py")], timeout=3000); print("dryrun_leaks:", out.splitlines()[-1] if out else "?"); code and failed.append("dryrun_leaks")
        if code: print("\n".join(l for l in out.splitlines() if l.startswith("LEAK")))
    finally:
        r = subprocess.run([sys.executable, os.path.join(HERE, "system_state.py"), "check", state], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r.stdout.strip())
        if r.returncode: failed.append("SYSTEM SETTINGS CHANGED")
        left = leftover_test_copies()
        if left:
            print("!!! test copies still running after the run (closed now):", "; ".join(left)); failed.append("TEST COPY LEFT RUNNING")
    print("\nfailed:", ", ".join(failed) if failed else "nothing")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
