"""Where Bubbl keeps its things: %APPDATA%\\Bubbl.

Bubbl was called FreeFall until 2026-12-17. The first time Bubbl starts, everything in %APPDATA%\\FreeFall (settings,
the saved key, sticky notes, clips, voices, backups) is copied across. The old folder is left as it was, so an older
FreeFall that is still installed keeps working with its own copy.
"""
import os
import shutil

ROOT = os.environ.get("APPDATA") or os.path.expanduser("~")
DIR = os.path.join(ROOT, "Bubbl")
OLD = os.path.join(ROOT, "FreeFall")


def migrate():
    """Copy the FreeFall folder to Bubbl once. Safe to call from several processes at the same time."""
    if os.path.isdir(DIR) or not os.path.isdir(OLD):
        return False
    tmp = DIR + ".moving-%d" % os.getpid()
    try:
        shutil.copytree(OLD, tmp, ignore=shutil.ignore_patterns("*.tmp", "log.txt"))
        os.rename(tmp, DIR)                     # whole or not at all: another process may have finished first
        return True
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        return False


migrate()
