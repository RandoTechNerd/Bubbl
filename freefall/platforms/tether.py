"""Run a program for as long as another process lives: python tether.py PARENT_PID program args...

Windows ends a test's lens with a job object when the test ends. macOS has nothing like it, and a test can end with
os._exit (no atexit), so a tied program runs under this: it starts the program, looks every half second, and when the
parent is gone it ends the program (asks, then insists). When the program ends by itself, so does this.
"""
import os
import signal
import subprocess
import sys
import time


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main():
    parent, cmd = int(sys.argv[1]), sys.argv[2:]
    child = subprocess.Popen(cmd)
    signal.signal(signal.SIGTERM, lambda *a: (child.terminate(), sys.exit(0)))
    while child.poll() is None:
        if not alive(parent):
            child.terminate()
            try:
                child.wait(3)
            except subprocess.TimeoutExpired:
                child.kill()
            break
        time.sleep(0.5)
    sys.exit(child.returncode or 0)


if __name__ == "__main__":
    main()
